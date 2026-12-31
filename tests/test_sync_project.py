from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path, PurePosixPath
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
sys.path.insert(0, str(REPO_ROOT / 'skills/maintain-project-config/scripts'))
sys.path.insert(0, str(REPO_ROOT / 'skills/setup-project-agents/scripts'))

import workflow
from project_config import project_sync
from project_state.catalog import load_catalog
from agents_setup.generation import current_contracts
from project_state.ownership import OWNERSHIP_PATH
from project_config.ownership import _actual_tree_digest, _value_digest, load_ownership
from project_config.planner import build_plan
from project_config.project import inspect_project
from agents_setup.renderer import render_desired_state
from project_config.transaction import apply_plan
from project_state.structured import parse_document


class SyncProjectTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = self.root / 'project'
        self.target.mkdir()
        self.catalog = load_catalog(REPO_ROOT)
        self.config = {'agents': [self.agent('local')], 'mcp': [self.server('local')]}
        self.write('.agents/agents/local.md', '# Project agent\n')
        self.save_config()
        self.write('AGENTS.md', '# Project\r\n\r\n## Agent skills\r\n\r\nKeep exact bytes.\r\n')
        generated = self.root / 'generated'
        outputs = []
        for contract in current_contracts(REPO_ROOT, self.catalog):
            output = generated / contract.target
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(b'project generated source\n')
            outputs.append(contract.target)
        rendered = render_desired_state(
            REPO_ROOT, self.target, self.catalog,
            inspect_project(self.target, catalog=self.catalog).config,
            generated, generated_outputs=tuple(outputs),
        )
        apply_plan(self.target, build_plan(
            self.target, rendered.files, rendered.fields,
            delete_paths=rendered.delete_paths, replace_roots=rendered.replace_roots,
        ))

    @staticmethod
    def agent(name):
        return {'id': name, 'source': f'.agents/agents/{name}.md', 'description': 'Project agent',
                'harnesses': {'codex': {'sandbox_mode': 'workspace-write'},
                              'cursor': {'readonly': False},
                              'copilot': {'disable_model_invocation': False}, 'qoder': {}}}

    @staticmethod
    def server(name):
        return {'id': name, 'command': 'python', 'args': ['-m', 'local'],
                'harnesses': ['codex', 'cursor', 'copilot', 'qoder']}

    def write(self, relative, content):
        path = self.target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode('utf-8'))

    def save_config(self):
        for agent in self.config.get('agents', []):
            if not (self.target / agent['source']).exists():
                self.write(agent['source'], '# Project agent\n')
        self.write('.agents/config.json', json.dumps(self.config))

    def snapshot(self):
        return {path.relative_to(self.target).as_posix(): path.read_bytes()
                for path in self.target.rglob('*') if path.is_file()}

    def sync(self, check=False):
        return project_sync.synchronize_project(REPO_ROOT, self.target, check_only=check)

    def legacy_copilot_mcp(self):
        entry = {'type': 'stdio', 'command': 'python', 'args': ['-m', 'local']}
        self.write('.vscode/mcp.json', json.dumps({'servers': {
            'local': entry,
            'user-owned': {'type': 'http', 'url': 'https://keep.invalid/mcp'},
        }, 'inputs': []}))
        (self.target / '.mcp.json').unlink()
        lock_path = self.target / OWNERSHIP_PATH
        lock = json.loads(lock_path.read_bytes())
        lock['assets'] = [asset for asset in lock['assets'] if asset['path'] != '.mcp.json']
        lock['assets'].extend({
            'kind': 'field', 'role': 'project-mcp', 'path': '.vscode/mcp.json',
            'key': 'servers.local.' + key, 'digest': _value_digest(value),
        } for key, value in entry.items())
        lock_path.write_text(json.dumps(lock), encoding='utf-8')

    def test_broad_sync_uses_local_rule_entry_and_preserves_shared_entry(self):
        self.config['ruleEntry'] = 'AGENTS.local.md'
        self.save_config()
        self.write('AGENTS.local.md', '# Personal\r\n\r\nKeep local context.\r\n')
        self.write('.agents/rules/personal.md', '# Personal policy\n')
        before = self.snapshot()
        result = self.sync(True)
        self.assertEqual(result.check, 'drift')
        self.assertIn('AGENTS.local.md', result.changed_paths)
        self.assertNotIn('AGENTS.md', result.changed_paths)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.sync().check, 'clean')
        self.assertIn(b'- `.agents/rules/personal.md`', (self.target / 'AGENTS.local.md').read_bytes())
        self.assertEqual((self.target / 'AGENTS.md').read_bytes(), before['AGENTS.md'])
        after = self.snapshot()
        self.assertEqual(self.sync().changed_paths, ())
        self.assertEqual(self.snapshot(), after)

    def test_native_settings_sync_update_and_retirement_preserve_unrelated_fields(self):
        path = self.target / '.codex/config.toml'
        path.write_bytes(path.read_bytes() + b'\n[features] # Local settings\nkeep_local = true # personal choice\n')
        self.config['settings'] = [{'path': '.codex/config.toml', 'key': 'features.project_value', 'value': 'first'}]
        self.save_config()
        self.assertEqual(self.sync().check, 'clean')
        self.assertEqual(parse_document(path.read_bytes(), 'toml')['features'], {'keep_local': True, 'project_value': 'first'})
        self.config['settings'][0]['value'] = 'second'
        self.save_config()
        self.assertEqual(self.sync().check, 'clean')
        self.assertEqual(parse_document(path.read_bytes(), 'toml')['features']['project_value'], 'second')
        path.write_bytes(path.read_bytes().replace(b'project_value = "second"', b'project_value = "second" # retained note'))
        del self.config['settings']
        self.save_config()
        self.assertEqual(self.sync().check, 'clean')
        self.assertEqual(parse_document(path.read_bytes(), 'toml')['features'], {'keep_local': True})

        self.assertIn(b'[features] # Local settings', path.read_bytes())
        self.assertIn(b'keep_local = true # personal choice', path.read_bytes())
        self.assertIn(b'# retained note', path.read_bytes())

    def test_local_sync_preserves_comments_inside_changed_mcp_arguments(self):
        path = self.target / '.codex/config.toml'
        before = path.read_bytes()
        self.assertIn(b'args = ["-m", "local"]', before)
        before = before.replace(
            b'args = ["-m", "local"]', b'args = [\n  "-m", # module switch\n  "local",\n]'
        )
        path.write_bytes(before)
        self.config['mcp'][0]['args'] = ['-m', 'updated', '--help']
        self.save_config()
        self.assertEqual(self.sync().check, 'clean')
        after = path.read_bytes()
        self.assertIn(b'args = [\n  "-m", # module switch\n  "updated",', after)
        self.assertEqual(parse_document(after, 'toml')['mcp_servers']['local']['args'], ['-m', 'updated', '--help'])
        self.assertEqual(self.sync(True).changed_paths, ())

    def test_local_sync_migrates_legacy_copilot_config_and_converges(self):
        self.legacy_copilot_mcp()
        before = self.snapshot()
        self.assertEqual(self.sync(True).check, 'drift')
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.sync().check, 'clean')
        self.assertEqual(json.loads((self.target / '.vscode/mcp.json').read_bytes()), {
            'servers': {'user-owned': {'type': 'http', 'url': 'https://keep.invalid/mcp'}},
            'inputs': [],
        })
        self.assertEqual(json.loads((self.target / '.mcp.json').read_bytes()), {
            'mcpServers': {'local': {
                'type': 'stdio', 'command': 'python', 'args': ['-m', 'local'], 'tools': ['*'],
            }},
        })
        self.assertFalse(any(asset.path.as_posix() == '.vscode/mcp.json'
                             for asset in load_ownership(self.target).assets))
        self.assertEqual(self.sync(True).changed_paths, ())
        after = self.snapshot()
        self.assertEqual(self.sync().changed_paths, ())
        self.assertEqual(self.snapshot(), after)

    def test_legacy_copilot_migration_refuses_destination_conflicts_without_writes(self):
        self.legacy_copilot_mcp()
        self.write('.mcp.json', json.dumps({'mcpServers': {
            'local': {'command': 'user-command'},
        }}))
        before = self.snapshot()
        with self.assertRaisesRegex(project_sync.ProjectSyncError, 'conflicts with user configuration'):
            self.sync()
        self.assertEqual(self.snapshot(), before)

    def test_legacy_copilot_migration_refuses_modified_owned_fields_without_writes(self):
        self.legacy_copilot_mcp()
        path = self.target / '.vscode/mcp.json'
        document = json.loads(path.read_bytes())
        document['servers']['local']['command'] = 'user-command'
        path.write_text(json.dumps(document), encoding='utf-8')
        before = self.snapshot()
        with self.assertRaisesRegex(project_sync.ProjectSyncError, 'modified outside setup'):
            self.sync()
        self.assertEqual(self.snapshot(), before)

    def add_external(self):
        self.config['skills'] = [{'source': 'example/repository', 'ref': 'main',
                                 'include': ['skills/external-check']}]
        self.save_config()
        self.write('.agents/skills/external-check/SKILL.md', '# External preserved\n')
        path = self.target / OWNERSHIP_PATH
        lock = json.loads(path.read_bytes())
        lock['sources'] = [{'id': 'example/repository', 'url': 'https://github.com/example/repository',
                            'requested_ref': 'main', 'resolved_ref': 'main', 'ref_kind': 'branch',
                            'commit': 'a' * 40, 'license': {'spdx': 'MIT', 'path': 'LICENSE', 'sha256': 'b' * 64},
                            'skills': [{'id': 'example/external-check', 'path': 'skills/external-check'}]}]
        lock['assets'].append({'kind': 'tree', 'role': 'skill', 'path': '.agents/skills/external-check',
                               'digest': _actual_tree_digest(self.target, PurePosixPath('.agents/skills/external-check')),
                               'source': 'example/repository', 'source_path': 'skills/external-check'})
        path.write_text(json.dumps(lock), encoding='utf-8')

    def test_local_sync_converges_all_supported_routes_and_preserves_other_owners(self):
        self.add_external()
        self.write('.agents/rules/30-local.md', '# Local\n\n')
        self.write('.agents/skills/local-check/SKILL.md', '# Local skill\n')
        self.config['agents'] = [self.agent('renamed')]
        self.config['mcp'] = [self.server('renamed')]
        self.save_config()
        self.write('.cursor/mcp.json', json.dumps({'mcpServers': {
            'local': {'type': 'stdio', 'command': 'python', 'args': ['-m', 'local'], 'user': 'preserve'},
            'unrelated': {'url': 'https://example.invalid/mcp'}}}))
        before = self.snapshot()
        old_lock = load_ownership(self.target)
        with mock.patch.object(workflow, '_create_session') as create_session:
            checked = self.sync(True)
            self.assertEqual(checked.check, 'drift')
            self.assertEqual(self.snapshot(), before)
            result = self.sync()
            create_session.assert_not_called()
        self.assertEqual(result.check, 'clean')
        self.assertIn('.agents/skills/local-check/SKILL.md', result.preserved_paths)
        for path in ('.codex/agents/renamed.toml', '.cursor/agents/renamed.md',
                     '.github/agents/renamed.agent.md', '.qoder/agents/renamed.md'):
            self.assertTrue((self.target / path).is_file(), path)
            self.assertFalse((self.target / path.replace('renamed', 'local')).exists())
        for path, fmt, key in (('.codex/config.toml', 'toml', 'mcp_servers'),
                               ('.cursor/mcp.json', 'json', 'mcpServers'),
                               ('.mcp.json', 'json', 'mcpServers'),
                               ('.qoder/mcp.json', 'json', 'mcpServers')):
            doc = parse_document((self.target / path).read_bytes(), fmt)
            self.assertEqual(doc[key]['renamed']['command'], 'python')
            if key == 'mcpServers' and path.startswith('.cursor'):
                self.assertEqual(doc[key]['local'], {'user': 'preserve'})
                self.assertIn('unrelated', doc[key])
            else:
                self.assertNotIn('local', doc[key])
        after = self.snapshot()
        self.assertEqual(after['.agents/skills/external-check/SKILL.md'], before['.agents/skills/external-check/SKILL.md'])
        self.assertTrue(after['AGENTS.md'].startswith(b'# Project\r\n\r\n'))
        self.assertIn(b'## Agent skills\r\n\r\nKeep exact bytes.\r\n', after['AGENTS.md'])
        self.assertIn(b'30-local.md', after['AGENTS.md'])
        new_lock = load_ownership(self.target)
        self.assertEqual(new_lock.contracts, old_lock.contracts)
        self.assertEqual(new_lock.sources, old_lock.sources)
        for asset in old_lock.assets:
            if not asset.role.startswith('project-'):
                self.assertIn(asset, new_lock.assets)
        self.assertEqual(self.sync(True).changed_paths, ())
        self.assertEqual(self.sync().changed_paths, ())
        self.assertEqual(self.snapshot(), after)

    def test_local_edits_update_mappings_and_rule_metadata_without_regeneration(self):
        self.write('.agents/rules/30-before.md', '# Local\n\n')
        self.sync()
        (self.target / '.agents/rules/30-before.md').unlink()
        self.write('.agents/rules/31-after.md', '# Local\n\n')
        self.config['agents'][0]['description'] = 'Updated project responsibility'
        self.config['agents'][0]['harnesses'].pop('cursor')
        self.config['mcp'][0]['command'] = 'updated-runtime'
        self.config['mcp'][0]['args'] = []
        self.config['mcp'][0]['env'] = ['LOCAL_TOKEN']
        self.save_config()
        contracts = load_ownership(self.target).contracts
        self.sync()
        self.assertFalse((self.target / '.cursor/agents/local.md').exists())
        self.assertIn(b'Updated project responsibility', (self.target / '.qoder/agents/local.md').read_bytes())
        document = parse_document((self.target / '.codex/config.toml').read_bytes(), 'toml')
        self.assertEqual(document['mcp_servers']['local']['command'], 'updated-runtime')
        self.assertEqual(document['mcp_servers']['local']['env_vars'], ['LOCAL_TOKEN'])
        entry = (self.target / 'AGENTS.md').read_bytes()
        self.assertNotIn(b'30-before.md', entry)
        self.assertIn(b'- `.agents/rules/31-after.md`', entry)
        self.assertNotIn(b'| Rule | Strength |', entry)
        self.assertEqual(load_ownership(self.target).contracts, contracts)
        self.assertEqual(self.sync().changed_paths, ())

    def test_rule_skill_uses_native_discovery_without_adapter_or_index_rows(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        self.write(relative, '---\nname: rule-testing\ndescription: Use when writing tests.\n---\n'
                   '# Testing\n\n'
                   '\n## Integration tests\n\nPreserve isolation.\n')
        original = (self.target / relative).read_bytes()
        result = self.sync()
        self.assertIn(relative, result.preserved_paths)
        self.assertEqual((self.target / relative).read_bytes(), original)
        self.assertNotIn(b'rule-testing', (self.target / 'AGENTS.md').read_bytes())
        for path in self.target.rglob('*rule-testing*'):
            self.assertEqual(path, self.target / '.agents/skills/rule-testing')
        self.assertEqual(self.sync(True).check, 'clean')

    def test_invalid_rule_skill_refuses_sync_without_writing(self):
        valid = ('---\nname: rule-testing\ndescription: Use when writing tests.\n---\n'
                 '# Testing\n\n')
        for content in (
            valid.replace('name: rule-testing', 'name: another-name'),
            valid.replace('description: Use when writing tests.\n', ''),
            valid.replace('description:', 'disable-model-invocation: true\ndescription:'),
            valid.replace('description:', 'disable-model-invocation: true # manual only\ndescription:'),
        ):
            for check in (False, True):
                with self.subTest(content=content, check=check):
                    self.write('.agents/skills/rule-testing/SKILL.md', content)
                    before = self.snapshot()
                    with self.assertRaises(project_sync.ProjectSyncError):
                        self.sync(check)
                    self.assertEqual(self.snapshot(), before)

    def test_rule_skill_invocation_controls_cannot_use_yaml_key_variants_to_bypass_validation(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        for declaration in ('"disable-model-invocation": true',
                            "'disable-model-invocation': true",
                            'disable-model-invocation : true',
                            'disable-model-invocation: false\n"disable-model-invocation": true'):
            with self.subTest(declaration=declaration):
                self.write(relative,
                           '---\nname: rule-testing\ndescription: Use when writing tests.\n' +
                           declaration + '\n---\n'
                           '# Testing\n\n')
                before = self.snapshot()
                for check in (False, True):
                    with self.subTest(check=check):
                        with self.assertRaises(project_sync.ProjectSyncError):
                            self.sync(check)
                        self.assertEqual(self.snapshot(), before)

    def test_rule_skill_invocation_validation_preserves_false_controls_and_description_text(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        for fields in (
            'description: Use when writing tests.\n"disable-model-invocation": false\n',
            'description: Use when writing tests.\ndisable-model-invocation : false\n',
            'description: |-\n  Use when reviewing this literal:\n  disable-model-invocation: true\n',
        ):
            with self.subTest(fields=fields):
                self.write(relative, '---\nname: rule-testing\n' + fields + '---\n'
                           '# Testing\n\n')
                original = (self.target / relative).read_bytes()
                self.assertEqual(self.sync().check, 'clean')
                self.assertEqual((self.target / relative).read_bytes(), original)
                self.assertIn(relative, self.sync(True).preserved_paths)

    def test_rule_skill_name_rejects_block_and_nonstring_values_with_name_diagnostics(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        for name in ('>\n  rule-testing', '|\n  rule-testing', '123', 'null', '""'):
            with self.subTest(name=name):
                self.write(relative, '---\nname: ' + name + '\n'
                           'description: Use when writing tests.\n---\n'
                           '# Testing\n\n')
                before = self.snapshot()
                for check in (False, True):
                    with self.subTest(check=check):
                        with self.assertRaises(project_sync.ProjectSyncError) as caught:
                            self.sync(check)
                        self.assertIn('name', str(caught.exception))
                        self.assertNotIn('description', str(caught.exception))
                        self.assertEqual(self.snapshot(), before)

    def test_rule_skill_name_preserves_supported_string_forms(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        for name in ('rule-testing', 'rule-testing # name',
                     '"rule-testing" # name', "'rule-testing' # name"):
            with self.subTest(name=name):
                self.write(relative, '---\nname: ' + name + '\n'
                           'description: Use when writing tests.\n---\n'
                           '# Testing\n\n')
                original = (self.target / relative).read_bytes()
                self.assertEqual(self.sync().check, 'clean')
                self.assertEqual((self.target / relative).read_bytes(), original)

    def test_legacy_conditional_rule_requires_source_migration_before_sync(self):
        self.write('.agents/rules/library.md',
                   '# Library\n\n')
        entry = self.target / 'AGENTS.md'
        entry.write_bytes(entry.read_bytes() +
            b'\n### On-demand rules\n\n'
            b'| Description | Rule | Strength |\n| --- | --- | --- |\n'
            b'| Library work | `.agents/rules/library.md` | Default |\n'
        )
        before = self.snapshot()
        for check in (False, True):
            with self.subTest(check=check):
                with self.assertRaisesRegex(project_sync.ProjectSyncError, 'rule-'):
                    self.sync(check)
                self.assertEqual(self.snapshot(), before)

    def test_rule_skill_description_requires_a_nonempty_native_string(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        for description in (
            '# comment only', 'null', '~', '"" # TODO', "'' # TODO",
            '[] # TODO', '[tests, lint]', '{}', '{test: lint}',
            '123', '1.5', 'true # TODO', 'false',
            '> # empty block', '|-\n  ',
        ):
            with self.subTest(description=description):
                self.write(relative,
                           '---\nname: rule-testing\ndescription: ' + description + '\n---\n'
                           '# Testing\n\n')
                before = self.snapshot()
                with self.assertRaisesRegex(project_sync.ProjectSyncError, 'description'):
                    self.sync()
                self.assertEqual(self.snapshot(), before)

    def test_rule_skill_descriptions_preserve_native_string_forms(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        for description in (
            'Apply when writing tests. # comment',
            '"Apply when writing tests." # comment',
            "'Apply when writing tests.' # comment",
            '"123"', "'false'", '"# Apply to tests"',
            '>\n  Apply when writing tests.\n  Include integration tests.',
            '|- # description\n  Apply when writing tests.',
        ):
            with self.subTest(description=description):
                self.write(relative,
                           '---\nname: rule-testing\ndescription: ' + description + '\n---\n'
                           '# Testing\n\n')
                original = (self.target / relative).read_bytes()
                self.assertEqual(self.sync().check, 'clean')
                self.assertEqual((self.target / relative).read_bytes(), original)

    def test_rule_skill_change_during_sync_rolls_back_adapters_and_preserves_source_edit(self):
        relative = '.agents/skills/rule-testing/SKILL.md'
        self.write(relative, '---\nname: rule-testing\ndescription: Use when writing tests.\n---\n'
                   '# Testing\n\n')
        self.config['agents'] = [self.agent('renamed')]
        self.save_config()
        before = self.snapshot()
        original_apply = project_sync.apply_plan

        def change_source_then_apply(target, plan, *, postcondition):
            self.write(relative, before[relative].decode() + '\nPreserve isolation.\n')
            return original_apply(target, plan, postcondition=postcondition)

        with mock.patch.object(project_sync, 'apply_plan', side_effect=change_source_then_apply):
            with self.assertRaisesRegex(project_sync.ProjectSyncError, 'inputs changed'):
                self.sync()
        after = self.snapshot()
        self.assertIn(b'Preserve isolation.', after.pop(relative))
        before.pop(relative)
        self.assertEqual(after, before)

    def test_native_drift_during_planning_refuses_to_overwrite_observed_document(self):
        self.config['mcp'][0]['command'] = 'updated-runtime'
        self.save_config()
        real_build = project_sync.build_plan
        original = self.snapshot()
        drifted = b'{"unrelated": "concurrent writer"}\n'
        def changed_target(*args, **kwargs):
            (self.target / '.cursor/mcp.json').write_bytes(drifted)
            return real_build(*args, **kwargs)
        with mock.patch.object(project_sync, 'build_plan', side_effect=changed_target):
            with self.assertRaisesRegex(project_sync.ProjectSyncError, 'adapters changed while synchronization was planned'):
                self.sync()
        after = self.snapshot()
        self.assertEqual(after.pop('.cursor/mcp.json'), drifted)
        original.pop('.cursor/mcp.json')
        self.assertEqual(after, original)

    def test_deletion_retires_only_project_mappings_and_keeps_generated_sources(self):
        before = self.snapshot()
        self.config = {}
        self.save_config()
        self.sync()
        self.assertFalse((self.target / '.qoder/agents/local.md').exists())
        self.assertEqual((self.target / '.agents/rules/constraints.md').read_bytes(),
                         before['.agents/rules/constraints.md'])
        self.assertEqual(self.sync().changed_paths, ())

    def test_external_declaration_changes_require_full_setup_without_writing(self):
        self.add_external()
        for skills in ([], [{'source': 'example/repository', 'ref': 'next', 'include': ['skills/external-check']}]):
            self.config['skills'] = skills
            self.save_config()
            before = self.snapshot()
            with self.assertRaisesRegex(project_sync.ProjectSyncError, 'external Skill declarations changed; run full setup'):
                self.sync()
            self.assertEqual(self.snapshot(), before)

    def test_legacy_or_missing_ownership_requires_full_setup_but_rule_index_still_works(self):
        path = self.target / OWNERSHIP_PATH
        lock = json.loads(path.read_bytes())
        lock.pop('project_sync')
        path.write_text(json.dumps(lock), encoding='utf-8')
        for remove in (False, True):
            if remove:
                path.unlink()
            before = self.snapshot()
            with self.assertRaisesRegex(project_sync.ProjectSyncError, 'run full setup first'):
                self.sync()
            self.assertEqual(self.snapshot(), before)
            with redirect_stdout(StringIO()):
                self.assertEqual(workflow.main(['sync-project-rules', '--target', str(self.target)]), 0)

    def test_unmanaged_adapter_collision_is_refused(self):
        self.config['agents'] = [self.agent('new')]
        self.save_config()
        self.write('.cursor/agents/new.md', 'user content')
        before = self.snapshot()
        with self.assertRaisesRegex(project_sync.ProjectSyncError, 'unrecorded Agent adapter collision'):
            self.sync()
        self.assertEqual(self.snapshot(), before)

    def test_retiring_alias_target_waits_for_independent_codex_role(self):
        adapter = '.codex/agents/change-set-verifier.toml'
        self.write(adapter, 'name = "change-set-verifier"\n')
        lock_path = self.target / OWNERSHIP_PATH
        lock = json.loads(lock_path.read_bytes())
        lock['assets'].append({
            'path': adapter, 'kind': 'file', 'role': 'agent',
            'digest': hashlib.sha256((self.target / adapter).read_bytes()).hexdigest(),
        })
        lock_path.write_text(json.dumps(lock), encoding='utf-8')
        config = self.target / '.codex/config.toml'
        original = config.read_bytes()
        for value in ('agents/../agents/change-set-verifier.toml', str(self.target / adapter)):
            with self.subTest(reference=value):
                config.write_bytes(original + (
                    '\n[agents.review]\nconfig_file = ' + json.dumps(value) + '\n'
                ).encode())
                before = self.snapshot()
                for check in (True, False):
                    with self.assertRaisesRegex(project_sync.ProjectSyncError, 'agents.review.config_file'):
                        self.sync(check)
                self.assertEqual(self.snapshot(), before)
        config.write_bytes(original)
        self.assertIn(adapter, self.sync().changed_paths)

    def test_retire_only_recorded_unmodified_verifier(self):
        path = '.codex/agents/change-set-verifier.toml'
        content = 'name = "change-set-verifier"\n'
        self.write(path, content)
        self.assertEqual(self.sync().changed_paths, ())
        self.assertTrue((self.target / path).is_file())

        lock_path = self.target / OWNERSHIP_PATH
        lock = json.loads(lock_path.read_bytes())
        lock['assets'].append({'path': path, 'role': 'agent', 'kind': 'file',
                               'digest': hashlib.sha256(content.encode()).hexdigest()})
        lock_path.write_text(json.dumps(lock), encoding='utf-8')
        self.write(path, content + '# user edits\n')
        before = self.snapshot()
        with self.assertRaisesRegex(project_sync.ProjectSyncError, 'modified outside setup'):
            self.sync()
        self.assertEqual(self.snapshot(), before)

        self.write(path, content)
        self.assertIn(path, self.sync(True).changed_paths)
        self.assertTrue((self.target / path).is_file())
        self.assertIn(path, self.sync().changed_paths)
        self.assertFalse((self.target / path).exists())
        self.assertFalse(any(asset.path.as_posix() == path for asset in load_ownership(self.target).assets))
        self.assertEqual(self.sync(True).changed_paths, ())

    def test_modified_project_adapter_and_ambiguous_rule_section_refuse_without_mutation(self):
        path = self.target / '.qoder/agents/local.md'
        original = path.read_bytes()
        path.write_bytes(b'user modified adapter')
        before = self.snapshot()
        with self.assertRaisesRegex(project_sync.ProjectSyncError, 'modified outside setup'):
            self.sync()
        self.assertEqual(self.snapshot(), before)
        path.write_bytes(original)
        with (self.target / 'AGENTS.md').open('ab') as stream:
            stream.write(b'\n## Project rules\n')
        with self.assertRaisesRegex(project_sync.ProjectSyncError, 'duplicate'):
            self.sync()

    def test_input_drift_during_apply_rolls_back_owned_changes_and_preserves_drift(self):
        self.config['agents'] = [self.agent('renamed')]
        self.save_config()
        before = self.snapshot()
        real_apply = project_sync.apply_plan
        def drift(target, plan, *, postcondition):
            self.write('.agents/agents/renamed.md', '# Concurrent source edit\n')
            return real_apply(target, plan, postcondition=postcondition)
        with mock.patch.object(project_sync, 'apply_plan', side_effect=drift):
            with self.assertRaisesRegex(project_sync.ProjectSyncError, 'inputs changed during synchronization'):
                self.sync()
        after = self.snapshot()
        self.assertEqual(after.pop('.agents/agents/renamed.md'), b'# Concurrent source edit\n')
        before.pop('.agents/agents/renamed.md')
        self.assertEqual(after, before)

    def test_cli_check_uses_only_local_inputs(self):
        self.config['maintenance'] = {'mode': 'repository', 'repository': 'alice/config',
                                      'branch': 'main', 'entryDirectory': 'app'}
        self.config['agents'] = []
        self.save_config()
        out = StringIO()
        before = self.snapshot()
        with redirect_stdout(out), mock.patch.object(workflow, '_create_session') as create, \
                mock.patch('project_config.repository.open_checkout', side_effect=AssertionError('backup access')):
            self.assertEqual(workflow.main(['sync-project', '--target', str(self.target), '--check']), 1)
        self.assertEqual(self.snapshot(), before)
        create.assert_not_called()
        self.assertEqual(json.loads(out.getvalue())['phase'], 'sync-project')
