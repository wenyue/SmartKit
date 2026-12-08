"""Golden contracts for harness-native setup-project-agent rendering."""
from __future__ import annotations

import json
import hashlib
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path, PurePosixPath
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
sys.path.insert(0, str(REPO_ROOT / 'skills/maintain-project-config/scripts'))
sys.path.insert(0, str(REPO_ROOT / 'skills' / 'setup-project-agents' / 'scripts'))

try:
    import tomllib
except ModuleNotFoundError:
    from project_state._vendor import tomli as tomllib

from project_state.catalog import load_catalog
from project_config.catalog import load_project_config
from project_config import ownership as ownership_module  # noqa: E402
from project_state.models import AssetSpec, Catalog, Harness
from project_config.models import ChangeKind, OperatingSystem, ProjectConfig
from project_config.planner import build_plan  # noqa: E402
from project_state.ownership import OwnershipError
from project_config.ownership import _actual_tree_digest, reconcile_ownership
from project_config.project import inspect_project  # noqa: E402
from agents_setup.renderer import (  # noqa: E402
    RenderError,
    _copy_asset,
    _safe_leaves,
    render_desired_state,
)
from agents_setup.validation import validate_rendered_state  # noqa: E402


class SetupRendererTest(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = load_catalog(REPO_ROOT)

    def test_project_setting_updates_owned_leaf_and_preserves_unrelated_fields(self):
        from project_config.transaction import apply_plan
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            (target / '.agents').mkdir()
            config_path = target / '.agents/config.json'
            config_path.write_text(json.dumps({'settings': [{'path': '.codex/config.toml', 'key': 'model', 'value': 'model-a'}]}))
            (target / '.codex').mkdir()
            (target / '.codex/config.toml').write_text('custom_choice = "keep"\n')
            generated = self.generated_tree(target)
            for model in ('model-a', 'model-b'):
                document = json.loads(config_path.read_text())
                document['settings'] = [{'path': '.codex/config.toml', 'key': 'model', 'value': model}]
                config_path.write_text(json.dumps(document))
                rendered = render_desired_state(REPO_ROOT, target, self.catalog,
                                               load_project_config(config_path, catalog=self.catalog), generated)
                apply_plan(target, build_plan(target, rendered.files, rendered.fields, delete_paths=rendered.delete_paths))
                native = tomllib.loads((target / '.codex/config.toml').read_text())
                self.assertEqual(native['model'], model)
                self.assertEqual(native['custom_choice'], 'keep')

    def config(self) -> ProjectConfig:
        return ProjectConfig(
            (),
            (),
        )

    def generated_tree(self, root: Path) -> Path:
        generated = root / 'generated'
        rule = generated / '.agents/rules/constraints.md'
        rule.parent.mkdir(parents=True, exist_ok=True)
        rule.write_text(
            '# generated tooling rule\n\n',
            encoding='utf-8',
        )
        skill = generated / '.agents/skills/change-set-verification/SKILL.md'
        skill.parent.mkdir(parents=True, exist_ok=True)
        skill.write_text('# generated verification skill\n', encoding='utf-8')
        return generated

    def render(self, target: Path, generated: Path):
        return render_desired_state(
            REPO_ROOT,
            target,
            self.catalog,
            self.config(),
            generated,
        )

    def mcp_config(self, target: Path, servers: list[dict]) -> ProjectConfig:
        path = target / '.agents/config.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        document = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        document['mcp'] = servers
        path.write_text(
            json.dumps(document),
            encoding='utf-8',
        )
        return load_project_config(path, catalog=self.catalog)

    def project_agent_config(self, target: Path) -> ProjectConfig:
        source = target / '.agents/agents/l10n.md'
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text('# L10n\n\nUse the project localization workflow.\n', encoding='utf-8')
        path = target / '.agents/config.json'
        path.write_text(json.dumps({
            'agents': [{
                'id': 'l10n',
                'source': '.agents/agents/l10n.md',
                'description': 'Project-local agent: l10n',
                'harnesses': {
                    'codex': {
                        'model': 'gpt-5.6-terra',
                        'model_reasoning_effort': 'medium',
                        'sandbox_mode': 'workspace-write',
                    },
                    'cursor': {'model': 'gpt-5.6-terra', 'readonly': False},
                    'copilot': {
                        'model': 'gpt-5.6-terra',
                        'disable_model_invocation': False,
                    },
                },
            }],
        }), encoding='utf-8')
        return load_project_config(path, catalog=self.catalog)

    def render_with_config(
        self,
        target: Path,
        generated: Path,
        config: ProjectConfig,
        operating_system: OperatingSystem | None = None,
    ):
        return render_desired_state(
            REPO_ROOT,
            target,
            self.catalog,
            config,
            generated,
            operating_system=operating_system,
        )

    def test_project_mcp_renders_three_native_adapters_and_ownership_lock(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config = self.mcp_config(target, [
                {
                    'id': 'sentry',
                    'url': 'https://mcp.sentry.dev/mcp',
                },
                {
                    'id': 'inspector',
                    'command': 'cache/inspector.exe',
                    'args': ['--port', '8181', '--flag', '--flag'],
                    'cwd': 'cache',
                    'env': ['INSPECTOR_TOKEN'],
                    'readiness': {
                        'harnesses': ['codex'],
                        'operatingSystems': ['windows'],
                        'checks': [],
                    },
                    'overrides': [
                        {
                            'when': {'operatingSystems': ['windows']},
                            'set': {
                                'command': '${workspaceFolder}/cache/inspector.exe',
                            },
                        },
                        {
                            'when': {'harnesses': ['codex']},
                            'set': {'command': 'cache/inspector.exe'},
                        },
                    ],
                },
            ])

            generated = self.generated_tree(root)
            rendered = self.render_with_config(
                target, generated, config, OperatingSystem.WINDOWS
            )
            codex = tomllib.loads(rendered.files_by_path['.codex/config.toml'].decode())
            cursor = json.loads(rendered.files_by_path['.cursor/mcp.json'])
            copilot = json.loads(rendered.files_by_path['.mcp.json'])
            lock = json.loads(rendered.files_by_path['.agents/smartkit.lock.json'])

            self.assertEqual(
                codex['mcp_servers']['sentry'],
                {'url': 'https://mcp.sentry.dev/mcp'},
            )
            self.assertEqual(
                cursor['mcpServers']['inspector']['command'],
                '${workspaceFolder}/cache/inspector.exe',
            )
            self.assertEqual(
                cursor['mcpServers']['inspector']['env'],
                {'INSPECTOR_TOKEN': '${env:INSPECTOR_TOKEN}'},
            )
            self.assertEqual(cursor['mcpServers']['inspector']['cwd'], 'cache')
            self.assertEqual(
                cursor['mcpServers']['inspector']['args'],
                ['--port', '8181', '--flag', '--flag'],
            )
            self.assertEqual(
                codex['mcp_servers']['inspector']['env_vars'],
                ['INSPECTOR_TOKEN'],
            )
            self.assertEqual(codex['mcp_servers']['inspector']['cwd'], 'cache')
            self.assertEqual(
                codex['mcp_servers']['inspector']['command'],
                'cache/inspector.exe',
            )
            self.assertNotIn('type', codex['mcp_servers']['inspector'])
            self.assertNotIn('.vscode/mcp.json', rendered.files_by_path)
            self.assertEqual(copilot['mcpServers']['inspector']['type'], 'stdio')
            self.assertEqual(copilot['mcpServers']['inspector']['tools'], ['*'])
            self.assertEqual(copilot['mcpServers']['sentry']['tools'], ['*'])
            self.assertEqual(
                copilot['mcpServers']['inspector']['env'],
                {'INSPECTOR_TOKEN': '${INSPECTOR_TOKEN}'},
            )
            self.assertEqual(
                copilot['mcpServers']['inspector']['command'],
                str(target) + '/cache/inspector.exe',
            )
            linux_rendered = self.render_with_config(
                target, generated, config, OperatingSystem.LINUX
            )
            linux_cursor = json.loads(linux_rendered.files_by_path['.cursor/mcp.json'])
            self.assertEqual(
                linux_cursor['mcpServers']['inspector']['command'],
                'cache/inspector.exe',
            )
            mcp_assets = [asset for asset in lock['assets'] if asset['role'] == 'project-mcp']
            for path, prefix in (
                ('.codex/config.toml', 'mcp_servers'),
                ('.cursor/mcp.json', 'mcpServers'),
                ('.mcp.json', 'mcpServers'),
            ):
                self.assertTrue(any(
                    asset['path'] == path and asset['key'].startswith(f'{prefix}.sentry.')
                    for asset in mcp_assets
                ))
                self.assertTrue(any(
                    asset['path'] == path and asset['key'].startswith(f'{prefix}.inspector.')
                    for asset in mcp_assets
                ))

    def test_copilot_portable_paths_resolve_workspace_variables(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config = self.mcp_config(target, [{
                'id': 'local', 'harnesses': ['copilot'],
                'command': '${workspaceFolder}${pathSeparator}server',
                'args': ['${workspaceFolderBasename}', '${workspaceRootFolderName}', '${cwd}'],
                'cwd': '${workspaceRoot}/cache',
            }])
            rendered = self.render_with_config(target, self.generated_tree(root), config)
            entry = json.loads(rendered.files_by_path['.mcp.json'])['mcpServers']['local']
            self.assertEqual(entry['command'], str(target / 'server'))
            self.assertEqual(entry['args'], ['target', 'target', str(target)])
            self.assertEqual(entry['cwd'], str(target) + '/cache')

    def test_full_setup_migrates_only_recorded_legacy_copilot_fields(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config = self.mcp_config(target, [{
                'id': 'local', 'harnesses': ['copilot'],
                'command': 'python', 'env': ['TOKEN'],
            }])
            legacy = target / '.vscode/mcp.json'
            legacy.parent.mkdir()
            entry = {'type': 'stdio', 'command': 'python', 'args': [],
                     'env': {'TOKEN': '${env:TOKEN}'}}
            legacy.write_text(json.dumps({'servers': {
                'local': entry, 'user-owned': {'type': 'http', 'url': 'https://keep.invalid/mcp'},
            }, 'inputs': []}), encoding='utf-8')
            lock = {'sources': [], 'assets': [{
                'kind': 'field', 'role': 'project-mcp', 'path': '.vscode/mcp.json',
                'key': key, 'digest': ownership_module._value_digest(value),
            } for key, value in _safe_leaves(entry, 'servers.local')], 'project_sync': 1}
            (target / '.agents/smartkit.lock.json').write_text(json.dumps(lock), encoding='utf-8')
            generated = self.generated_tree(root)
            rendered = self.render_with_config(target, generated, config)
            self.assertEqual(json.loads(rendered.files_by_path['.vscode/mcp.json']), {
                'servers': {'user-owned': {'type': 'http', 'url': 'https://keep.invalid/mcp'}},
                'inputs': [],
            })
            self.assertEqual(json.loads(rendered.files_by_path['.mcp.json'])['mcpServers']['local'], {
                'type': 'stdio', 'command': 'python', 'args': [],
                'env': {'TOKEN': '${TOKEN}'}, 'tools': ['*'],
            })
            self.materialize(target, rendered.files)
            converged = self.render_with_config(target, generated, config)
            plan = build_plan(target, converged.files, converged.fields,
                              delete_paths=converged.delete_paths)
            self.assertTrue(all(change.kind is ChangeKind.UNCHANGED for change in plan.changes))

    def test_project_mcp_adopts_equal_entry_but_rejects_unmanaged_conflict(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            cursor = target / '.cursor/mcp.json'
            cursor.parent.mkdir(parents=True)
            cursor.write_text(json.dumps({
                'mcpServers': {
                    'sentry': {'url': 'https://mcp.sentry.dev/mcp'},
                    'user-owned': {'type': 'http', 'url': 'https://example.invalid/mcp'},
                }
            }), encoding='utf-8')
            config = self.mcp_config(target, [{
                'id': 'sentry',
                'url': 'https://mcp.sentry.dev/mcp', 'harnesses': ['cursor'],
            }])

            rendered = self.render_with_config(target, self.generated_tree(root), config)
            desired = json.loads(rendered.files_by_path['.cursor/mcp.json'])
            self.assertIn('user-owned', desired['mcpServers'])

            self.materialize(target, rendered.files)
            converged = self.render_with_config(
                target, self.generated_tree(root), config
            )
            self.assertEqual(
                converged.files_by_path['.cursor/mcp.json'],
                rendered.files_by_path['.cursor/mcp.json'],
            )

            (target / '.agents/smartkit.lock.json').unlink()
            cursor.write_text(json.dumps({
                'mcpServers': {
                    'sentry': {'type': 'http', 'url': 'https://other.invalid/mcp'},
                }
            }), encoding='utf-8')
            with self.assertRaisesRegex(RenderError, 'conflicts with user configuration'):
                self.render_with_config(target, self.generated_tree(root), config)

    def test_removed_project_mcp_deletes_only_lock_owned_entries(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            cursor = target / '.cursor/mcp.json'
            cursor.parent.mkdir(parents=True)
            cursor.write_text(json.dumps({'mcpServers': {
                'keep': {'type': 'http', 'url': 'https://keep.invalid/mcp'},
            }}), encoding='utf-8')
            owned = self.mcp_config(target, [{
                'id': 'retired', 'url': 'https://retired.invalid/mcp',
                'harnesses': ['cursor'],
            }])
            first = self.render_with_config(target, self.generated_tree(root), owned)
            self.materialize(target, first.files)

            rendered = self.render(target, self.generated_tree(root))
            desired = json.loads(rendered.files_by_path['.cursor/mcp.json'])

            self.assertEqual(set(desired['mcpServers']), {'keep'})

    def test_owned_stdio_mcp_can_move_harnesses_without_touching_user_entries(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            cursor = target / '.cursor/mcp.json'
            cursor.parent.mkdir(parents=True)
            cursor.write_text(json.dumps({'mcpServers': {
                'user-owned': {
                    'type': 'stdio', 'command': 'keep-me', 'args': [],
                },
            }}), encoding='utf-8')
            old = self.mcp_config(target, [{
                'id': 'inspector', 'harnesses': ['cursor'], 'command': 'old-inspector',
            }])
            self.materialize(
                target,
                self.render_with_config(target, self.generated_tree(root), old).files,
            )
            config = self.mcp_config(target, [{
                'id': 'inspector',
                'harnesses': ['codex'], 'command': 'new-inspector',
            }])

            rendered = self.render_with_config(target, self.generated_tree(root), config)
            desired_cursor = json.loads(rendered.files_by_path['.cursor/mcp.json'])
            desired_codex = tomllib.loads(
                rendered.files_by_path['.codex/config.toml'].decode()
            )

            self.assertEqual(set(desired_cursor['mcpServers']), {'user-owned'})
            self.assertEqual(
                desired_codex['mcp_servers']['inspector'],
                {'command': 'new-inspector', 'args': []},
            )

    def test_owned_mcp_entry_can_update_on_the_same_harness(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            old = self.mcp_config(target, [{
                'id': 'sentry',
                'url': 'https://old.invalid/mcp',
                'harnesses': ['cursor'],
            }])
            self.materialize(
                target,
                self.render_with_config(target, self.generated_tree(root), old).files,
            )
            new = self.mcp_config(target, [{
                'id': 'sentry',
                'url': 'https://new.invalid/mcp',
                'harnesses': ['cursor'],
            }])

            rendered = self.render_with_config(target, self.generated_tree(root), new)

            desired = json.loads(rendered.files_by_path['.cursor/mcp.json'])
            self.assertEqual(
                desired['mcpServers']['sentry']['url'],
                'https://new.invalid/mcp',
            )

    def test_first_adoption_of_mcp_preserves_extra_user_entry_fields(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            cursor = target / '.cursor/mcp.json'
            cursor.parent.mkdir(parents=True)
            cursor.write_text(json.dumps({'mcpServers': {
                'sentry': {
                    'type': 'http',
                    'url': 'https://mcp.sentry.dev/mcp',
                    'user-note': 'keep',
                },
            }}), encoding='utf-8')
            config = self.mcp_config(target, [{
                'id': 'sentry',
                'url': 'https://mcp.sentry.dev/mcp',
                'harnesses': ['cursor'],
            }])

            rendered = self.render_with_config(target, self.generated_tree(root), config)

            desired = json.loads(rendered.files_by_path['.cursor/mcp.json'])
            self.assertEqual(
                desired['mcpServers']['sentry'],
                {
                    'type': 'http',
                    'url': 'https://mcp.sentry.dev/mcp',
                    'user-note': 'keep',
                },
            )

    def test_project_snapshot_excludes_plugin_owned_hooks(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            rendered = self.render(root / 'target', self.generated_tree(root))

            self.assertNotIn('.codex/hooks.json', rendered.files_by_path)
            self.assertNotIn('.cursor/hooks.json', rendered.files_by_path)
            self.assertNotIn(
                '.github/hooks/project-agent-tool-check.json', rendered.files_by_path
            )
            self.assertNotIn(
                ('.codex/config.toml', 'features.hooks'), rendered.fields_by_key
            )
            self.assertNotIn(
                ('.github/copilot/settings.json', 'disableAllHooks'), rendered.fields_by_key
            )
            self.assertNotIn(
                '.agents/skills/refactor-code/SKILL.md', rendered.files_by_path
            )
            self.assertNotIn(
                '.agents/skills/setup-project-agents/SKILL.md', rendered.files_by_path
            )

            self.assertFalse(any(path.startswith('.cursor/rules/') for path in rendered.files_by_path))
            self.assertFalse(any(path.startswith('.github/instructions/') for path in rendered.files_by_path))
            validate_rendered_state(rendered)

    def test_rendered_project_config_includes_schema_and_round_trips(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            rendered = self.render(target, self.generated_tree(root))
            self.materialize(target, rendered.files)

            loaded = load_project_config(target / '.agents/config.json', catalog=self.catalog)

            rendered_config = json.loads(
                rendered.files_by_path['.agents/config.json'].decode()
            )
            self.assertEqual(
                rendered_config['$schema'],
                'https://raw.githubusercontent.com/wenyue/SmartKit/master/'
                'setup-assets/catalog/project-config.schema.json',
            )
            self.assertEqual(
                {
                    key
                    for path, key in rendered.fields_by_key
                    if path == '.agents/config.json'
                },
                {'$schema'},
            )

    def test_owned_template_field_can_update_at_the_same_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            generated = self.generated_tree(root)
            first = self.render(target, generated)
            self.materialize(target, first.files)
            source = root / 'source'
            shutil.copytree(REPO_ROOT / 'setup-assets', source / 'setup-assets')
            template = source / 'setup-assets/templates/harness-config/agents.config.json'
            document = json.loads(template.read_text(encoding='utf-8'))
            document['$schema'] = 'https://example.invalid/project-config.schema.json'
            template.write_text(json.dumps(document), encoding='utf-8')

            rendered = render_desired_state(
                source,
                target,
                self.catalog,
                self.config(),
                generated,
            )

            updated = json.loads(rendered.files_by_path['.agents/config.json'])
            self.assertEqual(
                updated['$schema'],
                'https://example.invalid/project-config.schema.json',
            )

    def test_project_defaults_have_no_external_skill(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / 'target'

            project = inspect_project(target, catalog=self.catalog)

            self.assertEqual(
                project.config.external_sources,
                (),
            )

    def test_setup_snapshots_project_external_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config_path = target / '.agents/config.json'
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                json.dumps(
                    {
                        'skills': [{
                            'source': 'example/local-check',
                            'ref': 'main',
                            'include': ['skills/local-check'],
                        }],
                    }
                ),
                encoding='utf-8',
            )
            project = inspect_project(target, catalog=self.catalog)
            self.assertEqual(
                [item.name for item in project.config.external_skills],
                ['local-check'],
            )
            external_root = root / 'external'
            for name in ('local-check',):
                skill = external_root / name / 'SKILL.md'
                skill.parent.mkdir(parents=True)
                skill.write_text(
                    f'---\nname: {name}\ndescription: Use for tests.\n---\n',
                    encoding='utf-8',
                )
            (external_root / 'sources.json').write_text(
                json.dumps({'sources': [{
                    'id': 'example/local-check',
                    'url': 'https://github.com/example/local-check',
                    'requested_ref': 'main',
                    'resolved_ref': 'main',
                    'ref_kind': 'branch',
                    'commit': 'a' * 40,
                    'license': {'spdx': 'MIT', 'path': 'LICENSE', 'sha256': 'b' * 64},
                    'skills': [{
                        'id': 'example/local-check',
                        'path': 'skills/local-check',
                        'files': {
                            'SKILL.md': hashlib.sha256(
                                (external_root / 'local-check/SKILL.md').read_bytes()
                            ).hexdigest(),
                        },
                    }],
                }]}) + '\n', encoding='utf-8'
            )

            rendered = render_desired_state(
                REPO_ROOT,
                target,
                self.catalog,
                project.config,
                self.generated_tree(root),
                external_root,
            )
            rendered_config = json.loads(
                rendered.files_by_path['.agents/config.json']
            )

            self.assertEqual(
                rendered_config['skills'],
                [{
                    'source': 'example/local-check',
                    'ref': 'main',
                    'include': ['skills/local-check'],
                }],
            )
            self.assertIn(
                '.agents/skills/local-check/SKILL.md',
                rendered.files_by_path,
            )
            self.assertIn(
                PurePosixPath('.agents/skills/local-check'),
                rendered.replace_roots,
            )

    def test_removed_external_source_is_deleted_not_rediscovered_as_project_owned(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            project_owned = target / '.agents/skills/project-owned'
            project_owned.mkdir(parents=True)
            (project_owned / 'SKILL.md').write_text(
                '---\nname: project-owned\ndescription: Keep.\n---\n',
                encoding='utf-8',
            )
            external_root = root / 'external'
            external = external_root / 'retired-external'
            external.mkdir(parents=True)
            (external / 'SKILL.md').write_text(
                '---\nname: retired-external\ndescription: Retired.\n---\n', encoding='utf-8'
            )
            (external_root / 'sources.json').write_text(json.dumps({
                'sources': [{
                    'id': 'example/repository', 'url': 'https://github.com/example/repository',
                    'requested_ref': None, 'resolved_ref': 'main', 'ref_kind': 'branch',
                    'commit': 'a' * 40,
                    'license': {'spdx': 'MIT', 'path': 'LICENSE', 'sha256': 'b' * 64},
                    'skills': [{
                        'id': 'example/retired-external',
                        'path': 'skills/retired-external',
                        'files': {
                            'SKILL.md': hashlib.sha256(
                                (external / 'SKILL.md').read_bytes()
                            ).hexdigest(),
                        },
                    }],
                }],
            }), encoding='utf-8')
            config_path = target / '.agents/config.json'
            config_path.write_text(json.dumps({
                'skills': [{
                    'source': 'example/repository',
                    'include': ['skills/retired-external'],
                }],
            }), encoding='utf-8')
            first_config = load_project_config(config_path, catalog=self.catalog)
            first = render_desired_state(
                REPO_ROOT, target, self.catalog, first_config,
                self.generated_tree(root), external_root,
            )
            self.materialize(target, first.files)

            rendered = self.render(target, self.generated_tree(root))

            self.assertIn(
                PurePosixPath('.agents/skills/retired-external'),
                rendered.delete_paths,
            )
            self.assertIn(
                PurePosixPath('.agents/skills/project-owned/SKILL.md'),
                rendered.preserved_paths,
            )
            self.assertNotIn(
                PurePosixPath('.agents/skills/retired-external/SKILL.md'),
                rendered.preserved_paths,
            )

    def test_modified_installed_external_skill_tree_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            external_root = root / 'external'
            skill = external_root / 'local-check/SKILL.md'
            skill.parent.mkdir(parents=True)
            skill.write_text(
                '---\nname: local-check\ndescription: Use for tests.\n---\n',
                encoding='utf-8',
            )
            (external_root / 'sources.json').write_text(json.dumps({
                'sources': [{
                    'id': 'example/local-check',
                    'url': 'https://github.com/example/local-check',
                    'requested_ref': None,
                    'resolved_ref': 'main',
                    'ref_kind': 'branch',
                    'commit': 'a' * 40,
                    'license': {'spdx': 'MIT', 'path': 'LICENSE', 'sha256': 'b' * 64},
                    'skills': [{
                        'id': 'example/local-check',
                        'path': 'skills/local-check',
                        'files': {'SKILL.md': hashlib.sha256(skill.read_bytes()).hexdigest()},
                    }],
                }],
            }), encoding='utf-8')
            config_path = target / '.agents/config.json'
            config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(json.dumps({
                'skills': [{
                    'source': 'example/local-check',
                    'include': ['skills/local-check'],
                }],
            }), encoding='utf-8')
            config = load_project_config(config_path, catalog=self.catalog)
            first = render_desired_state(
                REPO_ROOT, target, self.catalog, config,
                self.generated_tree(root), external_root,
            )
            self.materialize(target, first.files)
            installed = target / '.agents/skills/local-check/SKILL.md'
            installed.write_text(installed.read_text() + '\nlocal drift\n', encoding='utf-8')

            with self.assertRaisesRegex(RenderError, 'modified outside setup'):
                render_desired_state(
                    REPO_ROOT, target, self.catalog, config,
                    self.generated_tree(root), external_root,
                )

    def test_project_edits_preserve_contract_fingerprint_without_content_digests(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            generated = self.generated_tree(root)
            first = self.render(target, generated)
            self.materialize(target, first.files)
            paths = (
                '.agents/rules/constraints.md',
                '.agents/skills/change-set-verification/SKILL.md',
            )
            for relative in paths:
                (target / relative).write_bytes(b'project edit\n')
            empty = root / 'empty-generated'
            empty.mkdir()
            second = self.render(target, empty)
            first_lock = json.loads(first.files_by_path['.agents/smartkit.lock.json'])
            second_lock = json.loads(second.files_by_path['.agents/smartkit.lock.json'])
            self.assertEqual(first_lock, second_lock)
            self.assertEqual(len(second_lock['contracts']), 2)
            self.assertTrue(set(paths).isdisjoint(
                item['path'] for item in second_lock['assets']
            ))
            for relative in paths:
                self.assertIn(PurePosixPath(relative), second.preserved_paths)
                self.assertNotIn(PurePosixPath(relative), second.delete_paths)
                self.assertEqual((target / relative).read_bytes(), b'project edit\n')

    def test_blueprint_rule_rename_retires_previous_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            first = self.render(target, self.generated_tree(root))
            self.materialize(target, first.files)
            old = PurePosixPath('.agents/rules/constraints.md')
            new = PurePosixPath('.agents/rules/05-project-tools.md')
            assets = tuple(
                replace(asset, target=new)
                if asset.target == old else asset
                for asset in self.catalog.assets
            )
            renamed_catalog = replace(self.catalog, assets=assets)
            generated = self.generated_tree(root)
            old_generated = generated / old.as_posix()
            new_generated = generated / new.as_posix()
            new_generated.parent.mkdir(parents=True, exist_ok=True)
            old_generated.rename(new_generated)

            rendered = render_desired_state(
                REPO_ROOT, target, renamed_catalog, ProjectConfig(
                    tuple(asset.id for asset in assets if asset.kind == 'rule' and not asset.control_plane),
                    tuple(asset.id for asset in assets if asset.kind == 'skill' and not asset.control_plane),
                ), generated,
            )

            self.assertIn(old, rendered.delete_paths)
            self.assertIn(new.as_posix(), rendered.files_by_path)
            self.assertNotIn(old, rendered.preserved_paths)

    def test_unsafe_structured_template_field_is_rejected(self):
        with self.assertRaisesRegex(RenderError, 'unsafe template field'):
            tuple(_safe_leaves({'unsafe/key': 'control-plane/path'}))

    def test_full_render_and_local_sync_preserve_existing_toml_comments(self):
        from project_config.project_sync import synchronize_project

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            codex = target / '.codex/config.toml'
            codex.parent.mkdir(parents=True)
            original = (
                b'# Maintainer-owned project settings\r\n'
                b'# Apply @.agents/local/example.md when debugging this project.\r\n'
                b'project_doc_max_bytes = 45_000  # bytes\r\n'
                b'note = """first line\r\n[looks.like.a.table] # literal\r\nlast line"""\r\n'
                b'[[plugins]] # optional extension\r\nname = "sample"\r\n'
                b'[features] # local choices\r\nweb_search = false\r\n'
            )
            codex.write_bytes(original)
            template = root / 'defaults.toml'
            template.write_text('model = "model-a"\n[features]\nshow_tips = true\n')
            catalog = replace(self.catalog, assets=tuple(
                replace(asset, source=template) if asset.target == PurePosixPath('.codex/config.toml')
                else asset for asset in self.catalog.assets
            ))
            config_path = target / '.agents/config.json'
            config_path.parent.mkdir()
            setting = {'path': '.codex/config.toml', 'key': 'history_limit', 'value': 100}
            config_path.write_text(json.dumps({'settings': [setting]}))
            config = load_project_config(config_path, catalog=catalog)
            rendered = render_desired_state(REPO_ROOT, target, catalog, config, self.generated_tree(root))
            validate_rendered_state(rendered)
            preview = rendered.files_by_path['.codex/config.toml']
            self.assertEqual(codex.read_bytes(), original)
            for line in original.splitlines(keepends=True):
                self.assertIn(line, preview)
            parsed = tomllib.loads(preview.decode())
            self.assertEqual(parsed['features'], {'web_search': False, 'show_tips': True})
            self.assertEqual(parsed['model'], 'model-a')
            self.materialize(target, rendered.files)
            codex.write_bytes(preview.replace(b'history_limit = 100', b'history_limit = 100 # entries'))
            setting['value'] = 200
            config_path.write_text(json.dumps({'settings': [setting]}))
            before = codex.read_bytes()
            self.assertEqual(synchronize_project(REPO_ROOT, target, check_only=True).check, 'drift')
            self.assertEqual(codex.read_bytes(), before)
            synchronize_project(REPO_ROOT, target, check_only=False)
            self.assertEqual(codex.read_bytes(), before.replace(b'history_limit = 100', b'history_limit = 200'))
            self.assertEqual(synchronize_project(REPO_ROOT, target, check_only=True).check, 'clean')

    def test_toml_render_checks_types_and_preserves_noop_bytes(self):
        from project_config.structured import dump_document
        from project_state.structured import parse_document

        before = b'count  =  0x2A\nvalues = [2020-12-12, true, nan]\n'
        desired = parse_document(before, 'toml')
        self.assertEqual(dump_document(desired, 'toml', before), before)
        desired['values'] = [{'$toml_type': 'date', 'value': '2020-12-12'}, 1, 'updated']
        after = dump_document(desired, 'toml', before)
        self.assertEqual(parse_document(after, 'toml'), desired)
        self.assertIn(b'count  =  0x2A\n', after)
        self.assertIn(b', 1, "updated"', after)

    def test_inline_table_change_preserves_annotated_sibling(self):
        from project_config.structured import dump_document
        from project_state.structured import parse_document

        original = b'profile = { mode = "a", hints = [\n  "x", # local explanation\n], removed = 3 }\n'
        desired = {'profile': {'mode': 'b', 'hints': ['x'], 'added': True}}
        rendered = dump_document(desired, 'toml', original)
        self.assertEqual(parse_document(rendered, 'toml'), desired)
        self.assertIn(b'hints = [\n  "x", # local explanation\n]', rendered)
        self.assertEqual(dump_document(desired, 'toml', rendered), rendered)

    def test_existing_toml_inline_tables_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            codex = target / '.codex/config.toml'
            codex.parent.mkdir(parents=True)
            codex.write_text(
                'plugins = [{ name = "x", options = { active = true } }]\n',
                encoding='utf-8',
            )

            rendered = self.render(target, self.generated_tree(root))
            parsed = tomllib.loads(rendered.files_by_path['.codex/config.toml'].decode())

            self.assertEqual(
                parsed['plugins'],
                [{'name': 'x', 'options': {'active': True}}],
            )

    def test_existing_toml_omits_redundant_parent_tables_and_preserves_empty_tables(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            codex = target / '.codex/config.toml'
            codex.parent.mkdir(parents=True)
            codex.write_text(
                '[mcp_servers.sentry]\n'
                'command = "npx"\n'
                '\n'
                '[intentionally_empty]\n',
                encoding='utf-8',
            )

            rendered = self.render(target, self.generated_tree(root))
            content = rendered.files_by_path['.codex/config.toml'].decode()

            lines = content.splitlines()
            self.assertNotIn('[mcp_servers]', lines)
            self.assertIn('[mcp_servers.sentry]', lines)
            self.assertIn('[intentionally_empty]', lines)
            self.assertEqual(
                tomllib.loads(content)['mcp_servers']['sentry']['command'],
                'npx',
            )
            self.assertEqual(tomllib.loads(content)['intentionally_empty'], {})

    def test_dart_project_does_not_receive_project_specific_mcp_config(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            (target / 'pubspec.yaml').write_text('name: example\n', encoding='utf-8')

            rendered = self.render(target, self.generated_tree(root))
            parsed = tomllib.loads(rendered.files_by_path['.codex/config.toml'].decode())

            self.assertNotIn('mcp_servers', parsed)
            self.assertNotIn('.codex/config.dart-mcp.toml', rendered.files_by_path)

    def test_existing_jsonc_trailing_commas_do_not_change_string_values(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            settings = target / '.github/copilot/settings.json'
            settings.parent.mkdir(parents=True)
            original = (
                '{\n'
                '  // user-owned values\n'
                '  "unmanaged": "literal,}",\n'
                '  "items": [1, 2,],\n'
                '}\n'
            )
            settings.write_text(original, encoding='utf-8')

            rendered = self.render(target, self.generated_tree(root))

            self.assertNotIn('.github/copilot/settings.json', rendered.files_by_path)
            self.assertNotIn(
                PurePosixPath('.github/copilot/settings.json'),
                rendered.delete_paths,
            )
            self.assertEqual(settings.read_text(encoding='utf-8'), original)

    def test_historical_unowned_structured_fields_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            settings = target / '.github/copilot/settings.json'
            settings.parent.mkdir(parents=True)
            settings.write_text(
                json.dumps({
                    'extraKnownMarketplaces': {
                        'superpowers-marketplace': {'source': 'retired'},
                        'team-marketplace': {'source': 'kept'},
                    },
                    'enabledPlugins': {
                        'superpowers@superpowers-marketplace': True,
                        'team-tool@team-marketplace': True,
                    },
                    'editor': {'theme': 'team'},
                }),
                encoding='utf-8',
            )

            rendered = self.render(target, self.generated_tree(root))
            self.assertNotIn('.github/copilot/settings.json', rendered.files_by_path)
            self.assertNotIn(PurePosixPath('.github/copilot/settings.json'), rendered.delete_paths)

    def test_historical_unowned_structured_file_is_not_deleted(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            settings = target / '.github/copilot/settings.json'
            settings.parent.mkdir(parents=True)
            settings.write_text(
                json.dumps({
                    'extraKnownMarketplaces': {
                        'superpowers-marketplace': {'source': 'retired'},
                    },
                    'enabledPlugins': {
                        'superpowers@superpowers-marketplace': True,
                    },
                }),
                encoding='utf-8',
            )

            rendered = self.render(target, self.generated_tree(root))

            self.assertNotIn('.github/copilot/settings.json', rendered.files_by_path)
            self.assertNotIn(
                PurePosixPath('.github/copilot/settings.json'),
                rendered.delete_paths,
            )

    def test_transient_skill_cache_files_are_not_rendered(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / 'skill'
            cache = source / '__pycache__'
            cache.mkdir(parents=True)
            (source / 'SKILL.md').write_text('kept\n', encoding='utf-8')
            (source / '.DS_Store').write_bytes(b'transient')
            (cache / 'cached.pyc').write_bytes(b'transient')
            files = {}

            _copy_asset(files, source, PurePosixPath('.agents/skills/example'))

            paths = tuple(path.as_posix() for path in files)
            self.assertEqual(paths, ('.agents/skills/example/SKILL.md',))

    def test_generated_tree_rejects_control_plane_and_undeclared_paths(self):
        rejected_paths = (
            '.agents/skills/setup-project-agents/SKILL.md',
            '.agents/lock.json',
            '.agents/config.json',
            '.agents/rules/undeclared.md',
        )
        for rejected in rejected_paths:
            with self.subTest(path=rejected), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                generated = self.generated_tree(root)
                path = generated.joinpath(*PurePosixPath(rejected).parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('must not enter desired state\n', encoding='utf-8')

                with self.assertRaisesRegex(RenderError, 'undeclared generated path'):
                    self.render(root / 'target', generated)

    def test_declared_blueprint_generated_content_overlays_shared_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / 'source'
            shared_source = source / 'rules/shared.md'
            shared_source.parent.mkdir(parents=True)
            shared_source.write_text('shared\n', encoding='utf-8')
            contract_source = source / 'blueprints/shared.md'
            contract_source.parent.mkdir(parents=True)
            contract_source.write_bytes(b'contract')
            target_path = PurePosixPath('.agents/rules/shared.md')
            catalog = Catalog(
                'test',
                '1.0.0',
                'https://example.invalid/test.git',
                'main',
                (
                    AssetSpec(
                        'shared',
                        'rule',
                        PurePosixPath('rules/shared.md'),
                        target_path,
                        (Harness.CODEX,),
                    ),
                    AssetSpec(
                        'generated-shared',
                        'blueprint',
                        PurePosixPath('blueprints/shared.md'),
                        target_path,
                        (Harness.CODEX,),
                    ),
                ),
            )
            generated = root / 'generated/.agents/rules'
            generated.mkdir(parents=True)
            (generated / 'shared.md').write_text('generated\n', encoding='utf-8')
            config = ProjectConfig(
                ('shared',),
                (),
            )

            rendered = render_desired_state(
                source,
                root / 'target',
                catalog,
                config,
                root / 'generated',
            )

            self.assertEqual(
                rendered.files_by_path[target_path.as_posix()],
                (generated / 'shared.md').read_bytes(),
            )

    def test_renderer_uses_catalog_metadata_without_a_legacy_references_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / 'source'
            shutil.copytree(
                REPO_ROOT,
                source,
                ignore=shutil.ignore_patterns('.git', '.superpowers', '__pycache__', '*.pyc'),
            )
            rendered = render_desired_state(
                source,
                root / 'target',
                load_catalog(source),
                self.config(),
                self.generated_tree(root),
            )

            self.assertIn('AGENTS.md', rendered.files_by_path)

    def test_renderer_rejects_symlinked_target_reads(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            real_target = root / 'real-target'
            real_target.mkdir()
            linked_target = root / 'linked-target'
            linked_target.symlink_to(real_target, target_is_directory=True)
            generated = self.generated_tree(root)
            with self.assertRaisesRegex(RenderError, 'symlink'):
                self.render(linked_target, generated)

            outside = root / 'outside.json'
            outside.write_text('{}', encoding='utf-8')
            native = real_target / '.codex/config.toml'
            native.parent.mkdir(parents=True)
            native.symlink_to(outside)
            with self.assertRaisesRegex(RenderError, 'symlink'):
                self.render(real_target, generated)

    def test_removed_project_selection_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config_path = target / '.agents/config.json'
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                json.dumps({
                    'selected_rules': ['project-owned-rule'],
                }),
                encoding='utf-8',
            )
            with self.assertRaisesRegex(ValueError, 'selected_rules'):
                load_project_config(config_path, catalog=self.catalog)

    def test_project_config_rejects_retired_version_field(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config_path = target / '.agents/config.json'
            config_path.parent.mkdir(parents=True)
            config_path.write_text('{"version": 2}\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'unknown project config fields: version'):
                load_project_config(config_path, catalog=self.catalog)

    def test_malformed_ownership_sources_and_unknown_fields_are_rejected(self):
        malformed_values = (
            {'sources': [123]},
            {'sources': [{
                'id': 'example/repository',
                'url': 'https://github.com/other/repository',
                'requested_ref': None,
                'resolved_ref': 'main',
                'ref_kind': 'branch',
                'commit': 'a' * 40,
                'license': {
                    'spdx': 'MIT',
                    'path': 'LICENSE',
                    'sha256': 'b' * 64,
                },
                'skills': [{
                    'id': 'example/check',
                    'path': 'skills/check',
                }],
            }]},
            {'sources': [], 'unknown': []},
        )
        for malformed in malformed_values:
            with self.subTest(malformed=malformed), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                target = root / 'target'
                manifest = target / '.agents/smartkit.lock.json'
                manifest.parent.mkdir(parents=True)
                manifest.write_text(json.dumps({
                    'sources': malformed['sources'],
                    'assets': [],
                    **({'unknown': malformed['unknown']} if 'unknown' in malformed else {}),
                }), encoding='utf-8')

                with self.assertRaisesRegex(RenderError, 'ownership manifest'):
                    self.render(target, self.generated_tree(root))

    def test_ownership_manifest_rejects_mismatched_external_skill_provenance(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            external_root = root / 'external'
            skill = external_root / 'local-check/SKILL.md'
            skill.parent.mkdir(parents=True)
            skill.write_text(
                '---\nname: local-check\ndescription: Use for tests.\n---\n',
                encoding='utf-8',
            )
            (external_root / 'sources.json').write_text(json.dumps({
                'sources': [{
                    'id': 'example/local-check',
                    'url': 'https://github.com/example/local-check',
                    'requested_ref': None,
                    'resolved_ref': 'main',
                    'ref_kind': 'branch',
                    'commit': 'a' * 40,
                    'license': {'spdx': 'MIT', 'path': 'LICENSE', 'sha256': 'b' * 64},
                    'skills': [{
                        'id': 'example/local-check',
                        'path': 'skills/local-check',
                        'files': {'SKILL.md': hashlib.sha256(skill.read_bytes()).hexdigest()},
                    }],
                }],
            }), encoding='utf-8')
            config_path = target / '.agents/config.json'
            config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(json.dumps({
                'skills': [{
                    'source': 'example/local-check',
                    'include': ['skills/local-check'],
                }],
            }), encoding='utf-8')
            config = load_project_config(config_path, catalog=self.catalog)
            first = render_desired_state(
                REPO_ROOT, target, self.catalog, config,
                self.generated_tree(root), external_root,
            )
            self.materialize(target, first.files)
            manifest = target / '.agents/smartkit.lock.json'
            document = json.loads(manifest.read_text(encoding='utf-8'))
            tree = next(asset for asset in document['assets'] if asset['kind'] == 'tree')
            tree['source_path'] = 'skills/other'
            manifest.write_text(json.dumps(document), encoding='utf-8')

            with self.assertRaisesRegex(RenderError, 'Skill provenance is invalid'):
                render_desired_state(
                    REPO_ROOT, target, self.catalog, config,
                    self.generated_tree(root), external_root,
                )

    def test_managed_tree_rejects_junction_like_root(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            tree = target / 'owned'
            tree.mkdir()
            (tree / 'file.txt').write_text('content\n', encoding='utf-8')

            with mock.patch.object(
                ownership_module,
                '_is_link_like',
                side_effect=lambda path: path.name == 'owned',
            ):
                with self.assertRaisesRegex(OwnershipError, 'symlink|managed tree is unsafe'):
                    _actual_tree_digest(target, PurePosixPath('owned'))

    def test_reconciler_rejects_invalid_next_manifest_before_returning(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(OwnershipError, 'manifest source'):
                reconcile_ownership(
                    Path(temp_dir),
                    (),
                    (),
                    (),
                    sources=({'secret': 'must-not-be-written'},),
                )

    def test_full_setup_retires_verified_legacy_adapter_and_preserves_unowned_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'project'
            generated = self.generated_tree(root)
            relative = PurePosixPath('.codex/agents/change-set-verifier.toml')
            adapter = target / relative
            adapter.parent.mkdir(parents=True)
            adapter.write_bytes(b'legacy verifier\n')
            fresh = self.render(target, generated)
            self.assertNotIn(relative, fresh.delete_paths)
            self.materialize(target, fresh.files)

            lock_path = target / '.agents/smartkit.lock.json'
            lock = json.loads(lock_path.read_bytes())
            lock['assets'].append({
                'path': str(relative), 'kind': 'file', 'role': 'agent',
                'digest': hashlib.sha256(adapter.read_bytes()).hexdigest(),
            })
            lock_path.write_text(json.dumps(lock), encoding='utf-8')
            upgraded = self.render(target, generated)
            self.assertIn(relative, upgraded.delete_paths)
            ownership = json.loads(upgraded.files_by_path['.agents/smartkit.lock.json'])
            self.assertNotIn(str(relative), [item['path'] for item in ownership['assets']])

            adapter.write_bytes(b'edited verifier\n')
            with self.assertRaisesRegex(RenderError, 'modified outside setup'):
                self.render(target, generated)

    def test_codex_plugin_agent_directory_tracks_add_rename_and_delete_per_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / 'source'
            agents = source / 'agents/codex'
            agents.mkdir(parents=True)
            (agents / 'old.toml').write_text('name = "old"\n', encoding='utf-8')
            (agents / 'keep.toml').write_text('name = "keep"\n', encoding='utf-8')
            catalog = Catalog(
                'smartkit',
                '0.1.0',
                'https://example.invalid/agents.git',
                'main',
                (
                    AssetSpec(
                        'plugin-agents-codex',
                        'agent',
                        PurePosixPath('agents/codex'),
                        PurePosixPath('.codex/agents'),
                        (Harness.CODEX,),
                    ),
                ),
            )
            generated = root / 'generated'
            generated.mkdir()
            target = root / 'target'

            first = render_desired_state(
                source, target, catalog, self.config(), generated,
            )
            self.materialize(target, first.files)
            unmanaged = target / '.codex/agents/user-owned.toml'
            unmanaged.write_text('name = "user-owned"\n', encoding='utf-8')

            (agents / 'old.toml').rename(agents / 'renamed.toml')
            (agents / 'keep.toml').unlink()
            (agents / 'added.toml').write_text('name = "added"\n', encoding='utf-8')
            second = render_desired_state(
                source, target, catalog, self.config(), generated,
            )

            self.assertEqual(
                {
                    path.as_posix()
                    for path in second.delete_paths
                },
                {
                    '.codex/agents/keep.toml',
                    '.codex/agents/old.toml',
                },
            )
            self.assertIn('.codex/agents/added.toml', second.files_by_path)
            self.assertIn('.codex/agents/renamed.toml', second.files_by_path)
            self.assertNotIn(
                PurePosixPath('.codex/agents/user-owned.toml'),
                second.delete_paths,
            )

    def test_project_agent_can_use_retired_verifier_name(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            agent_source = target / '.agents/agents/change-set-verifier.md'
            agent_source.parent.mkdir(parents=True)
            agent_source.write_text('# Project verifier\n', encoding='utf-8')
            config_path = target / '.agents/config.json'
            config_path.write_text(json.dumps({
                'agents': [{
                    'id': 'change-set-verifier',
                    'source': '.agents/agents/change-set-verifier.md',
                    'description': 'Project verifier',
                    'harnesses': {'codex': {'sandbox_mode': 'workspace-write'}},
                }],
            }), encoding='utf-8')
            config = load_project_config(config_path, catalog=self.catalog)

            rendered = self.render_with_config(target, self.generated_tree(root), config)
            self.assertIn(b'.agents/agents/change-set-verifier.md',
                          rendered.files_by_path['.codex/agents/change-set-verifier.toml'])

    def test_project_agents_render_thin_host_adapters_and_preserve_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config = self.project_agent_config(target)

            rendered = self.render_with_config(target, self.generated_tree(root), config)

            self.assertNotIn('.agents/agents/l10n.md', rendered.files_by_path)
            self.assertIn(
                PurePosixPath('.agents/agents/l10n.md'), rendered.preserved_paths,
            )
            codex = rendered.files_by_path['.codex/agents/l10n.toml']
            self.assertEqual(tomllib.loads(codex.decode())['model'], 'gpt-5.6-terra')
            self.assertIn(b'Follow `.agents/agents/l10n.md`.', codex)
            self.assertIn(
                b'description: "Project-local agent: l10n"',
                rendered.files_by_path['.cursor/agents/l10n.md'],
            )
            self.assertIn(
                b'Apply @.agents/agents/l10n.md',
                rendered.files_by_path['.github/agents/l10n.agent.md'],
            )
            lock = json.loads(rendered.files_by_path['.agents/smartkit.lock.json'])
            agent_assets = {
                item['path'] for item in lock['assets'] if item['role'] in {'agent', 'project-agent'}
            }
            self.assertEqual(agent_assets, {
                '.codex/agents/l10n.toml',
                '.cursor/agents/l10n.md',
                '.github/agents/l10n.agent.md',
            })
            project_config = json.loads(
                rendered.files_by_path['.agents/config.json']
            )
            self.assertEqual(
                [agent['id'] for agent in project_config['agents']], ['l10n']
            )
            validate_rendered_state(rendered)

    def test_project_agent_requires_existing_nonempty_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config_path = target / '.agents/config.json'
            config_path.parent.mkdir(parents=True)
            config_path.write_text(json.dumps({
                'agents': [{
                    'id': 'l10n',
                    'source': '.agents/agents/l10n.md',
                    'description': 'L10n',
                    'harnesses': {'cursor': {'readonly': False}},
                }],
            }), encoding='utf-8')
            config = load_project_config(config_path, catalog=self.catalog)

            with self.assertRaisesRegex(RenderError, 'source is missing'):
                self.render_with_config(target, self.generated_tree(root), config)

    def test_removing_project_agent_deletes_only_managed_host_adapters(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config = self.project_agent_config(target)
            generated = self.generated_tree(root)
            first = self.render_with_config(target, generated, config)
            self.materialize(target, first.files)

            second = self.render(target, generated)

            self.assertEqual(
                set(second.delete_paths).intersection({
                    PurePosixPath('.codex/agents/l10n.toml'),
                    PurePosixPath('.cursor/agents/l10n.md'),
                    PurePosixPath('.github/agents/l10n.agent.md'),
                }),
                {
                    PurePosixPath('.codex/agents/l10n.toml'),
                    PurePosixPath('.cursor/agents/l10n.md'),
                    PurePosixPath('.github/agents/l10n.agent.md'),
                },
            )
            self.assertTrue((target / '.agents/agents/l10n.md').is_file())

    def test_project_rules_and_skills_are_discovered_without_becoming_managed_content(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            rule = target / '.agents/rules/local-policy.md'
            rule.parent.mkdir(parents=True)
            rule.write_text(
                '# Testing\n\n',
                encoding='utf-8',
            )
            skill = target / '.agents/skills/rule-testing/SKILL.md'
            skill.parent.mkdir(parents=True)
            skill.write_text(
                '---\nname: rule-testing\ndescription: Apply when writing tests.\n---\n'
                '# Testing\n\n',
                encoding='utf-8',
            )

            rendered = self.render(target, self.generated_tree(root))
            agents = rendered.files_by_path['AGENTS.md'].decode()
            self.assertIn('- `.agents/rules/local-policy.md`', agents)
            self.assertIn('- `.agents/rules/constraints.md`', agents)
            self.assertNotIn('| Rule | Strength |', agents)
            self.assertNotIn('| Description |', agents)
            self.assertNotIn('### On-demand rules', agents)
            self.assertNotIn('rule-testing', agents)
            self.assertNotIn('.agents/rules/local-policy.md', rendered.files_by_path)
            self.assertNotIn('.agents/skills/rule-testing/SKILL.md', rendered.files_by_path)
            self.assertIn(
                PurePosixPath('.agents/skills/rule-testing/SKILL.md'),
                rendered.preserved_paths,
            )
            validate_rendered_state(rendered)

            (target / 'AGENTS.md').write_text(
                '## Project rules\n\n### Required rules\n\n'
                '| Rule | Strength |\n| --- | --- |\n'
                '| `.agents/rules/local-policy.md` | Default |\n', encoding='utf-8',
            )
            required_only = self.render(target, self.generated_tree(root)).files_by_path['AGENTS.md'].decode()
            self.assertNotIn('### On-demand rules', required_only)
            self.assertIn('- `.agents/rules/local-policy.md`', required_only)

    def test_shared_rule_wrappers_remain_unconditional(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            asset = AssetSpec(
                'shared-policy', 'rule', PurePosixPath('rules/core-communication.md'),
                PurePosixPath('.agents/rules/shared-policy.md'), tuple(Harness),
                metadata={
                    'section': 'global', 'loading': 'always',
                    'cursor': {'description': 'Shared policy', 'alwaysApply': True},
                    'github': {'applyTo': '**'},
                },
            )
            rendered = render_desired_state(
                REPO_ROOT, root / 'target',
                replace(self.catalog, assets=(*self.catalog.assets, asset)),
                ProjectConfig(('shared-policy',), ()), self.generated_tree(root),
            )
            cursor = rendered.files_by_path['.cursor/rules/core-communication.mdc'].decode()
            copilot = rendered.files_by_path[
                '.github/instructions/core-communication.instructions.md'
            ].decode()
            self.assertIn('alwaysApply: true', cursor)
            self.assertNotIn('globs:', cursor)
            self.assertIn('applyTo: "**"', copilot)
            for wrapper in (cursor, copilot):
                self.assertIn('Apply @.agents/rules/shared-policy.md', wrapper)
            self.assertIn(b'- `.agents/rules/shared-policy.md`',
                          rendered.files_by_path['AGENTS.md'])
            validate_rendered_state(rendered)

    def test_project_rules_section_preserves_other_entry_content_without_locking_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            entry = target / 'AGENTS.md'
            outside = (
                '# Repository\n\n```md\n```oops\n## Project rules\n```\n\n'
                '## Agent skills\n\n'
                'GitHub Issues. See `docs/agents/issue-tracker.md`.\n'
            )
            entry.write_bytes(outside.encode('utf-8'))
            generated = self.generated_tree(root)

            first = self.render(target, generated)
            agents = first.files_by_path['AGENTS.md'].decode()
            self.assertIn('## Agent skills', agents)
            self.assertEqual(agents.count('## Project rules'), 2)
            self.assertNotIn('<!--', agents)
            manifest = json.loads(first.files_by_path['.agents/smartkit.lock.json'])
            self.assertFalse(any(
                asset['path'] == 'AGENTS.md' for asset in manifest['assets']
            ))

            self.materialize(target, first.files)
            entry.write_bytes(
                entry.read_bytes()
                .replace(
                    b'Read every project Rule',
                    b'Local generated-unit edit.\n\nRead every project Rule',
                )
                .replace(b'GitHub Issues', b'Local issues')
            )
            second = self.render(target, generated)
            updated = second.files_by_path['AGENTS.md'].decode()
            self.assertIn('Local issues', updated)
            self.assertNotIn('Local generated-unit edit.', updated)
            self.assertEqual(updated.count('## Project rules'), 2)
            self.assertTrue(updated.startswith(outside.replace('GitHub Issues', 'Local issues')))

    def test_switching_rule_entry_preserves_previously_owned_document_and_checks_its_digest(self):
        from project_config.transaction import apply_plan
        for previous, selected in (('AGENTS.md', 'AGENTS.local.md'), ('AGENTS.local.md', 'AGENTS.md')):
            for modified in (False, True):
                with self.subTest(previous=previous, modified=modified), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    target = root / 'target'
                    target.mkdir()
                    original = b'# Previously owned complete entry\r\n'
                    entry = target / previous
                    entry.write_bytes(original)
                    lock = target / '.agents/smartkit.lock.json'
                    lock.parent.mkdir()
                    lock.write_text(json.dumps({'sources': [], 'assets': [{
                        'kind': 'file', 'role': 'entry', 'path': previous,
                        'digest': hashlib.sha256(original).hexdigest(),
                    }]}), encoding='utf-8')
                    if modified:
                        entry.write_bytes(b'# Concurrent user edit\n')
                    expected = entry.read_bytes()
                    generated = self.generated_tree(root)
                    config = replace(self.config(), rule_entry=PurePosixPath(selected))
                    if modified:
                        before = {path.relative_to(target): path.read_bytes()
                                  for path in target.rglob('*') if path.is_file()}
                        with self.assertRaisesRegex(RenderError, 'modified outside setup'):
                            self.render_with_config(target, generated, config)
                        self.assertEqual({path.relative_to(target): path.read_bytes()
                                          for path in target.rglob('*') if path.is_file()}, before)
                        continue
                    rendered = self.render_with_config(target, generated, config)
                    self.assertNotIn(PurePosixPath(previous), rendered.delete_paths)
                    self.assertNotIn(previous, rendered.files_by_path)
                    apply_plan(target, build_plan(target, rendered.files, rendered.fields,
                                                 delete_paths=rendered.delete_paths, replace_roots=rendered.replace_roots))
                    self.assertEqual(entry.read_bytes(), expected)
                    self.assertIn(b'## Project rules', (target / selected).read_bytes())
                    self.assertFalse(any(asset['path'] == previous
                                         for asset in json.loads(lock.read_bytes())['assets']))

    def test_project_rules_replaces_existing_section_and_preserves_adjacent_sections(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            generated = self.generated_tree(root)
            prefix = '# Repository\n\nKeep this introduction.\n\n'
            suffix = '## Agent skills\n\nKeep this exact block.\n'
            entry = target / 'AGENTS.md'
            entry.write_bytes(
                (prefix + '## Project rules\n\nOutdated rules.\n'
                 '### Details\n\nOutdated details.\n\n' + suffix).encode('utf-8')
            )

            first = self.render(target, generated)
            updated = first.files_by_path['AGENTS.md'].decode()

            self.assertTrue(updated.startswith(prefix + '## Project rules\n'))
            self.assertTrue(updated.endswith(suffix))
            self.assertNotIn('Outdated', updated)
            self.assertNotIn('<!--', updated)
            self.materialize(target, first.files)
            second = self.render(target, generated)
            self.assertEqual(second.files_by_path['AGENTS.md'].decode(), updated)

    def test_project_rules_rejects_duplicate_sections(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            (target / 'AGENTS.md').write_text(
                '## Project rules\n\nFirst.\n\n'
                '## Project rules\n\nSecond.\n',
                encoding='utf-8',
            )

            with self.assertRaisesRegex(RenderError, 'duplicate ## Project rules'):
                self.render(target, self.generated_tree(root))

    def test_generated_blueprint_skills_are_not_rediscovered_as_project_owned(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            generated = self.generated_tree(root)
            first = self.render(target, generated)
            self.materialize(target, first.files)
            verification_matrix = (
                target
                / '.agents/skills/change-set-verification/references/verification-matrix.md'
            )
            verification_matrix.parent.mkdir(parents=True)
            verification_matrix.write_text('# local matrix\n', encoding='utf-8')
            setup_script = (
                target / '.agents/skills/prepare-worktree-environment/scripts/setup.ps1'
            )
            setup_script.parent.mkdir(parents=True)
            setup_script.write_text('Write-Output ready\n', encoding='utf-8')

            second = self.render(target, generated)

            self.assertNotIn(
                PurePosixPath('.agents/skills/change-set-verification/SKILL.md'),
                second.preserved_paths,
            )
            self.assertNotIn(
                PurePosixPath('.agents/skills/prepare-worktree-environment/SKILL.md'),
                second.preserved_paths,
            )
            self.assertIn(
                PurePosixPath(
                    '.agents/skills/change-set-verification/references/verification-matrix.md'
                ),
                second.preserved_paths,
            )
            self.assertIn(
                PurePosixPath(
                    '.agents/skills/prepare-worktree-environment/scripts/setup.ps1'
                ),
                second.preserved_paths,
            )
            self.assertNotIn(
                PurePosixPath('.agents/skills/change-set-verification'),
                second.replace_roots,
            )
            self.assertNotIn(
                PurePosixPath('.agents/skills/prepare-worktree-environment'),
                second.replace_roots,
            )

    @staticmethod
    def materialize(target: Path, files) -> None:
        for item in files:
            path = target.joinpath(*item.path.parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(item.content)

if __name__ == '__main__':
    unittest.main()
