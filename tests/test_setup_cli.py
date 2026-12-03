from __future__ import annotations

import json
import hashlib
import ast
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path, PurePosixPath
from unittest import mock

from setup_test_support import copy_plugin_source, make_origin


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
sys.path.insert(0, str(REPO_ROOT / 'skills/maintain-project-config/scripts'))
SCRIPTS_ROOT = REPO_ROOT / 'skills' / 'setup-project-agents' / 'scripts'
sys.path.insert(0, str(SCRIPTS_ROOT))

try:
    import tomllib
except ModuleNotFoundError:
    from project_state._vendor import tomli as tomllib

import setup_project_agents  # noqa: E402
import bootstrap  # noqa: E402
from project_config import transaction  # noqa: E402


CANONICAL_REPOSITORY = 'https://github.com/wenyue/SmartKit.git'


def run_git(directory: Path, *args: str) -> str:
    completed = subprocess.run(
        ('git', '-C', str(directory), *args),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return completed.stdout.strip()


class SetupCliTest(unittest.TestCase):
    source_commit = 'a' * 40

    def source_args(self) -> list[str]:
        return [
            '--source-root', str(REPO_ROOT),
            '--source-commit', self.source_commit,
            '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
        ]

    def private_session(self, root: Path) -> Path:
        session = Path(tempfile.mkdtemp(dir=root))
        session.chmod(0o700)
        return session

    @staticmethod
    def write_generated_outputs(session: Path) -> None:
        request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
        declarations = []
        for item in request['generation_requests']:
            relative = item['target']
            path = session / 'generated' / PurePosixPath(relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'# generated {path.name}\n', encoding='utf-8')
            declarations.append({'id': item['id'], 'outputs': [
                {'path': relative, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()},
            ]})
        (session / 'generated/.setup-generation.json').write_text(
            json.dumps({'version': 2, 'requests': declarations}), encoding='utf-8'
        )

    @staticmethod
    def snapshot_tree(root: Path) -> dict[str, bytes]:
        return {
            path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob('*'))
            if path.is_file()
        }

    @staticmethod
    def snapshot_external_skills(specs, *, session: Path, existing_manifest=None):
        if not specs:
            return None
        root = session / 'external-skills'
        for source in specs:
            for spec in source.skills:
                skill = root / spec.name / 'SKILL.md'
                skill.parent.mkdir(parents=True)
                skill.write_text(
                    f'---\nname: {spec.name}\ndescription: Use for tests.\n---\n',
                    encoding='utf-8',
                )
        (root / 'sources.json').write_text(
            json.dumps({'sources': [
                {
                    'id': source.id, 'url': source.url,
                    'requested_ref': source.ref, 'resolved_ref': source.ref or 'main',
                    'ref_kind': 'branch', 'commit': 'a' * 40,
                    'license': {'spdx': 'MIT', 'path': 'LICENSE', 'sha256': 'b' * 64},
                    'skills': [
                        {
                            'id': spec.id,
                            'path': spec.path.as_posix(),
                            'files': {
                                'SKILL.md': hashlib.sha256(
                                    (root / spec.name / 'SKILL.md').read_bytes()
                                ).hexdigest(),
                            },
                        }
                        for spec in source.skills
                    ],
                }
                for source in specs
            ]}) + '\n', encoding='utf-8'
        )
        return root

    def prepare(self, target: Path, session: Path, *extra: str, snapshot=None) -> int:
        with mock.patch.object(
            setup_project_agents,
            'snapshot_external_skills',
            side_effect=snapshot or self.snapshot_external_skills,
        ):
            return setup_project_agents.main(
                [
                    'prepare', '--target', str(target), '--session', str(session),
                    *extra, *self.source_args(),
                ]
            )

    def test_prepare_rejects_removed_hooks_option(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)

            with redirect_stderr(StringIO()):
                result = self.prepare(target, session, '--hooks', 'enabled')

            self.assertEqual(result, 2)
            self.assertEqual(self.snapshot_tree(target), {})

    def test_legacy_or_unknown_completion_protocol_cannot_prepare_or_apply(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            (target / 'keep.txt').write_bytes(b'project data')
            session = self.private_session(root)
            source_args = self.source_args()
            capability = source_args.index('--completion-protocol')
            legacy_args = source_args[:capability] + source_args[capability + 2:]
            before = self.snapshot_tree(target)

            def refuse(phase):
                for extra in ([], ['--completion-protocol', 'unknown']):
                    with self.subTest(phase=phase, extra=extra), redirect_stderr(StringIO()) as error:
                        status = setup_project_agents.main([
                            phase, '--target', str(target), '--session', str(session),
                            *legacy_args, *extra,
                        ])
                    self.assertEqual(status, 2)
                    self.assertIn('update the installed SmartKit plugin', error.getvalue())
                    self.assertEqual(self.snapshot_tree(target), before)

            refuse('prepare')
            self.assertFalse((session / 'request.json').exists())
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            refuse('finish')
            with redirect_stdout(StringIO()):
                self.assertEqual(setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session), *source_args,
                ]), 0)
            self.assertTrue((target / '.agents/smartkit.lock.json').exists())

    def test_prepare_rejects_removed_platform_option(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)

            with redirect_stderr(StringIO()):
                result = self.prepare(target, session, '--platform', 'cursor')

            self.assertEqual(result, 2)
            self.assertEqual(self.snapshot_tree(target), {})

    def test_prepare_records_fixed_harnesses_primary_requests_and_target_fingerprint(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)

            self.assertEqual(self.prepare(target, session), 0)

            request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
            self.assertIsNone(request['external_snapshot_sha256'])
            self.assertEqual(request['target'], str(target.absolute()))
            self.assertEqual(request['source_root'], str(REPO_ROOT.absolute()))
            self.assertEqual(request['source_commit'], self.source_commit)
            self.assertRegex(request['source_fingerprint'], r'^[0-9a-f]{64}$')
            self.assertRegex(request['target_fingerprint'], r'^[0-9a-f]{64}$')
            self.assertEqual(
                request['harnesses'], ['codex', 'cursor', 'copilot', 'qoder']
            )
            self.assertEqual(
                request['external_sources'],
                [],
            )
            self.assertEqual(request['mcp_servers'], [])
            self.assertEqual(request['project_agents'], [])
            self.assertNotIn('hooks_enabled', request)
            self.assertNotIn('selected_agents', request)
            self.assertNotIn('model_requests', request)
            self.assertEqual(len(request['generation_requests']), 3)
            self.assertEqual(
                {item['target'] for item in request['generation_requests']},
                {
                    '.agents/rules/constraints.md',
                    '.agents/skills/change-set-verification/SKILL.md',
                    '.agents/skills/prepare-worktree-environment/SKILL.md',
                },
            )
            self.assertTrue((session / 'generated/.agents/rules').is_dir())
            self.assertTrue((session / 'generated/.agents/skills').is_dir())
            self.assertEqual(self.snapshot_tree(target), {})

    def test_target_fingerprint_tracks_setup_evidence_not_checkout_noise(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / 'target'
            target.mkdir()
            run_git(target, 'init', '--quiet')
            run_git(target, 'config', 'user.email', 'test@example.invalid')
            run_git(target, 'config', 'user.name', 'Setup Test')
            (target / '.gitignore').write_text('ignored.txt\n', encoding='utf-8')
            tracked = target / 'tracked.txt'
            tracked.write_text('baseline\n', encoding='utf-8')
            run_git(target, 'add', '.gitignore', 'tracked.txt')
            run_git(target, 'commit', '--quiet', '-m', 'baseline')
            catalog = setup_project_agents.load_catalog(REPO_ROOT)
            config = setup_project_agents.inspect_project(
                target, catalog=catalog,
            ).config

            def fingerprint() -> str:
                return setup_project_agents._target_fingerprint(
                    target,
                    source_root=REPO_ROOT,
                    catalog=catalog,
                    config=config,
                )

            baseline = fingerprint()

            ignored = target / 'ignored.txt'
            ignored.write_text('downstream effect\n', encoding='utf-8')
            self.assertEqual(fingerprint(), baseline)
            ignored.unlink()

            tracked.write_text('staged only\n', encoding='utf-8')
            run_git(target, 'add', 'tracked.txt')
            tracked.write_text('baseline\n', encoding='utf-8')
            self.assertEqual(fingerprint(), baseline)

            for relative in (
                'skills/fast-mode/SKILL.md',
                'skills/write-rules-and-skills/SKILL.md',
                '.cache/setup.log',
            ):
                path = target / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('unrelated work\n', encoding='utf-8')
            self.assertEqual(fingerprint(), baseline)

            project_rule = target / '.agents/rules/30-local.md'
            project_rule.parent.mkdir(parents=True)
            project_rule.write_text(
                '# Local\n\n',
                encoding='utf-8',
            )
            self.assertNotEqual(fingerprint(), baseline)

    def test_target_fingerprint_tracks_portable_copilot_mcp(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            catalog = setup_project_agents.load_catalog(REPO_ROOT)
            config = setup_project_agents.inspect_project(target, catalog=catalog).config
            config = setup_project_agents.ProjectConfig(
                config.selected_rules, config.selected_skills,
                mcp_servers=setup_project_agents.parse_mcp_servers([{
                    'id': 'local', 'command': 'python', 'harnesses': ['copilot'],
                }]),
            )

            def fingerprint():
                return setup_project_agents._target_fingerprint(
                    target, source_root=REPO_ROOT, catalog=catalog, config=config,
                )

            before = fingerprint()
            path = target / '.mcp.json'
            path.write_text('{"mcpServers": {}}', encoding='utf-8')
            self.assertNotEqual(fingerprint(), before)
            before = fingerprint()
            path.write_text('{"mcpServers": {"user-owned": {"command": "keep"}}}', encoding='utf-8')
            self.assertNotEqual(fingerprint(), before)

    def test_prepare_rejects_preexisting_ownership_conflict_before_generation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            managed = target / '.codex/rules/managed.rules'
            managed.parent.mkdir(parents=True)
            managed.write_text('changed\n', encoding='utf-8')
            lock = target / '.agents/smartkit.lock.json'
            lock.parent.mkdir(parents=True, exist_ok=True)
            lock.write_text(json.dumps({
                'sources': [],
                'assets': [{
                    'kind': 'file',
                    'role': 'rule',
                    'path': '.codex/rules/managed.rules',
                    'digest': hashlib.sha256(b'original\n').hexdigest(),
                }],
            }), encoding='utf-8')
            session = self.private_session(root)

            def unexpected_snapshot(*args, **kwargs):
                self.fail('external snapshot must not run after an ownership conflict')

            with redirect_stderr(StringIO()):
                result = self.prepare(
                    target, session, snapshot=unexpected_snapshot,
                )

            self.assertEqual(result, 2)
            self.assertFalse((session / 'generated').exists())
            self.assertFalse((session / 'request.json').exists())

    def test_prepare_refuses_conditional_rule_index_before_generation_or_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            rule = target / '.agents/rules/library.md'
            rule.parent.mkdir(parents=True)
            rule.write_text('# Library\n\n',
                            encoding='utf-8')
            (target / 'AGENTS.md').write_text(
                '## Project rules\n\n### On-demand rules\n\n'
                '| Description | Rule | Strength |\n| --- | --- | --- |\n'
                '| Library work | `.agents/rules/library.md` | Default |\n',
                encoding='utf-8',
            )
            session = self.private_session(root)
            before = self.snapshot_tree(target)
            error = StringIO()
            with redirect_stderr(error), mock.patch.object(
                setup_project_agents, 'snapshot_external_skills',
            ) as snapshot:
                result = setup_project_agents.main([
                    'prepare', '--target', str(target), '--session', str(session),
                    *self.source_args(),
                ])
            self.assertEqual(result, 2)
            self.assertIn('rule-', error.getvalue())
            self.assertEqual(self.snapshot_tree(target), before)
            self.assertFalse((session / 'request.json').exists())
            self.assertFalse((session / 'generated').exists())
            snapshot.assert_not_called()

    def test_prepare_refuses_alternate_conditional_declarations_before_effects(self):
        cases = (
            ('.agents/rules/library.md',
             '# Library\n\n',
             '## Project rules\n\n### On-demand rules\n\n'
             'Description | Rule | Strength\n--- | --- | ---\n'
             'Library work | `.agents/rules/library.md` | Default\n'),
            ('.agents/rules/library.md',
             '---\n  loading: on-demand\n---\n'
             '# Library\n\n',
             '## Project rules\n'),
            ('.agents/skills/rule-library/SKILL.md',
             '---\nname: rule-library\ndescription: Use for library work.\n'
             '"disable-model-invocation": true\n---\n'
             '# Library\n\n',
             '## Project rules\n'),
        )
        for relative, content, entry in cases:
            with self.subTest(path=relative, content=content), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / 'target'
                policy = target / relative
                policy.parent.mkdir(parents=True)
                policy.write_text(content, encoding='utf-8')
                (target / 'AGENTS.md').write_text(entry, encoding='utf-8')
                session = self.private_session(root)
                before = self.snapshot_tree(target)
                with redirect_stderr(StringIO()), mock.patch.object(
                    setup_project_agents, 'snapshot_external_skills',
                    side_effect=AssertionError('invalid policy must refuse before external snapshot'),
                ) as snapshot:
                    result = setup_project_agents.main([
                        'prepare', '--target', str(target), '--session', str(session),
                        *self.source_args(),
                    ])
                self.assertEqual(result, 2)
                self.assertEqual(self.snapshot_tree(target), before)
                self.assertFalse((session / 'request.json').exists())
                self.assertFalse((session / 'generated').exists())
                snapshot.assert_not_called()

    def test_local_rule_and_rule_skill_body_changes_invalidate_prepared_request(self):
        for relative, content in (
            ('.agents/rules/local-policy.md',
             '# Local\n\n'),
            ('.agents/skills/rule-testing/SKILL.md',
             '---\nname: rule-testing\ndescription: Use when writing tests.\n---\n'
             '# Testing\n\n'),
        ):
            with self.subTest(path=relative), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / 'target'
                source = target / relative
                source.parent.mkdir(parents=True)
                source.write_text(content, encoding='utf-8')
                session = self.private_session(root)
                self.assertEqual(self.prepare(target, session), 0)
                self.write_generated_outputs(session)
                source.write_text(content + '\nUpdated project policy.\n', encoding='utf-8')
                before = self.snapshot_tree(target)
                error = StringIO()
                with redirect_stderr(error):
                    result = setup_project_agents.main([
                        'finish', '--target', str(target), '--session', str(session),
                        *self.source_args(),
                    ])
                self.assertEqual(result, 2)
                self.assertIn('target changed', error.getvalue())
                self.assertEqual(self.snapshot_tree(target), before)

    def test_project_source_edits_are_allowed_before_prepare_but_frozen_after_it(self):
        for relative in (
            '.agents/rules/constraints.md',
            '.agents/skills/change-set-verification/SKILL.md',
            '.agents/skills/change-set-verification/references/checks.md',
        ):
            with self.subTest(path=relative), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                target = root / 'target'
                source = target / relative
                source.parent.mkdir(parents=True)
                source.write_bytes(b'project edit before setup\n')
                (target / '.agents/smartkit.lock.json').write_text(json.dumps({
                    'sources': [],
                    'assets': [{
                        'kind': 'file',
                        'role': 'rule' if '/rules/' in relative else 'skill',
                        'path': relative,
                        'digest': hashlib.sha256(b'old generated content\n').hexdigest(),
                    }],
                }), encoding='utf-8')
                session = self.private_session(root)
                self.assertEqual(self.prepare(target, session), 0)
                self.write_generated_outputs(session)
                source.write_bytes(b'project edit during setup\n')
                before = self.snapshot_tree(target)
                error = StringIO()
                with redirect_stderr(error):
                    result = setup_project_agents.main([
                        'finish', '--target', str(target), '--session', str(session),
                        *self.source_args(),
                    ])
                self.assertEqual(result, 2)
                self.assertIn('target changed', error.getvalue())
                self.assertEqual(self.snapshot_tree(target), before)

    def test_full_setup_reauthors_current_outputs_and_deletes_removed_contract_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / 'source'
            copy_plugin_source(source)
            target = root / 'target'
            target.mkdir()
            source_args = [
                '--source-root', str(source), '--source-commit', self.source_commit,
                '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
            ]

            def sync():
                session = self.private_session(root)
                arguments = ['--target', str(target), '--session', str(session), *source_args]
                self.assertEqual(setup_project_agents.main(['prepare', *arguments]), 0)
                request = json.loads((session / 'request.json').read_bytes())
                self.write_generated_outputs(session)
                with redirect_stdout(StringIO()):
                    self.assertEqual(setup_project_agents.main(['finish', *arguments]), 0)
                return request['generation_requests']

            self.assertEqual(len(sync()), 3)
            rule = target / '.agents/rules/constraints.md'
            skill = target / '.agents/skills/change-set-verification/SKILL.md'
            rule.write_bytes(b'project rule edit\n')
            skill.write_bytes(b'project skill edit\n')
            self.assertEqual(len(sync()), 3)
            self.assertNotEqual(rule.read_bytes(), b'project rule edit\n')
            self.assertNotEqual(skill.read_bytes(), b'project skill edit\n')
            catalog_path = source / 'setup-assets/catalog/assets.json'
            catalog = json.loads(catalog_path.read_bytes())
            catalog['assets'] = [
                item for item in catalog['assets'] if item['id'] not in {
                    'blueprint-constraints', 'blueprint-change-set-verification',
                }
            ]
            catalog_path.write_text(json.dumps(catalog), encoding='utf-8')
            self.assertEqual(len(sync()), 1)
            self.assertFalse(rule.exists())
            self.assertFalse(skill.exists())

    def test_prepare_rejects_config_changed_before_first_fingerprint(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            config = target / '.agents/config.json'
            config.parent.mkdir(parents=True)
            config.write_text('{}\n', encoding='utf-8')
            session = self.private_session(root)
            original_fingerprint = setup_project_agents._target_fingerprint
            mutated = False

            def fingerprint(*args, **kwargs):
                nonlocal mutated
                if not mutated:
                    mutated = True
                    config.write_text(json.dumps({
                        'mcp': [{
                            'id': 'changed',
                            'url': 'https://example.invalid/mcp',
                        }],
                    }), encoding='utf-8')
                return original_fingerprint(*args, **kwargs)

            with mock.patch.object(
                setup_project_agents,
                '_target_fingerprint',
                side_effect=fingerprint,
            ), redirect_stderr(StringIO()):
                result = self.prepare(target, session)

            self.assertEqual(result, 2)
            self.assertFalse((session / 'generated').exists())
            self.assertFalse((session / 'request.json').exists())

    def test_finish_rejects_a_source_registry_change_after_planning(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / 'source'
            copy_plugin_source(source)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            source_args = [
                '--source-root', str(source),
                '--source-commit', self.source_commit,
                '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
            ]
            self.assertEqual(
                setup_project_agents.main([
                    'prepare', '--target', str(target), '--session', str(session),
                    *source_args,
                ]),
                0,
            )
            self.write_generated_outputs(session)
            real_plan = setup_project_agents._plan
            registry = source / 'skills/registry.json'

            def mutate_source_after_plan(*args, **kwargs):
                result = real_plan(*args, **kwargs)
                registry.write_bytes(registry.read_bytes() + b'\n')
                return result

            error = StringIO()
            with mock.patch.object(
                    setup_project_agents,
                    '_plan',
                    side_effect=mutate_source_after_plan,
                ), \
                 redirect_stderr(error):
                result = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session),
                    *source_args,
                ])

            self.assertEqual(result, 2)
            self.assertIn('setup source changed during planning', error.getvalue())
            self.assertEqual(self.snapshot_tree(target), {})

    def test_source_fingerprint_binds_public_authoring_contract(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / 'source'
            copy_plugin_source(source)
            catalog = setup_project_agents.load_catalog(source)
            baseline = setup_project_agents._source_fingerprint(source, catalog)
            for relative in (
                'skills/write-rules-and-skills/SKILL.md',
                'setup-assets/catalog/migrations.json',
                'skills/setup-project-agents/scripts/adopt_project_agents.py',
                'skills/maintain-project-config/scripts/maintain.py',
                'skills/maintain-project-config/scripts/project_config/repository.py',
                'runtime/project_state/migrations.py',
                'runtime/project_state/_vendor/tomli/_parser.py',
                'skills/maintain-project-config/SKILL.md',
            ):
                with self.subTest(relative=relative):
                    contract = source / relative
                    original = contract.read_bytes()
                    contract.write_bytes(original + b'\n')
                    self.assertNotEqual(
                        setup_project_agents._source_fingerprint(source, catalog), baseline,
                    )
                    contract.write_bytes(original)
            asset = next(item for item in catalog.assets if item.id == 'blueprint-change-set-verification')
            resource = source / asset.source.parent / 'opaque.bin'
            resource.write_bytes(b'\x00\xff')
            added = setup_project_agents._source_fingerprint(source, catalog)
            self.assertNotEqual(added, baseline)
            resource.write_bytes(b'changed')
            self.assertNotEqual(setup_project_agents._source_fingerprint(source, catalog), added)
            resource.unlink()
            self.assertEqual(setup_project_agents._source_fingerprint(source, catalog), baseline)

    def test_read_only_entries_create_no_source_bytecode_and_changed_scripts_parse_as_python_38(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source'
            copy_plugin_source(source)
            environment = os.environ.copy()
            environment.pop('PYTHONDONTWRITEBYTECODE', None)
            for name in ('workflow.py', 'setup_project_agents.py'):
                completed = subprocess.run(
                    [sys.executable, str(source / 'skills/setup-project-agents/scripts' / name), '--help'],
                    env=environment, capture_output=True, text=True, check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(list(source.rglob('__pycache__')), [])
        for name in ('workflow.py', 'setup_project_agents.py', 'agents_setup/source.py', 'agents_setup/generation.py'):
            ast.parse((SCRIPTS_ROOT / name).read_text(encoding='utf-8'), feature_version=(3, 8))

    def test_native_agent_source_is_frozen_and_round_trips_through_request(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            source = target / '.agents/agents/local.qoder.md'
            source.parent.mkdir(parents=True)
            source.write_bytes(b'---\nmodel: current\n---\nPrompt\n')
            (target / '.agents/config.json').write_text(json.dumps({'agents': [{
                'id': 'local', 'description': 'Local agent', 'harnesses': {
                    'qoder': {'native_source': '.agents/agents/local.qoder.md'},
                },
            }]}), encoding='utf-8')
            catalog = setup_project_agents.load_catalog(REPO_ROOT)
            config = setup_project_agents.inspect_project(target, catalog=catalog).config
            before = setup_project_agents._target_fingerprint(
                target, source_root=REPO_ROOT, catalog=catalog, config=config,
            )
            request = setup_project_agents._request(
                None, config, catalog, target=target, source_root=REPO_ROOT,
                source_fingerprint='a' * 64, external_snapshot_sha256=None,
                target_fingerprint=before,
            )
            restored = setup_project_agents._request_config(
                request, None, target=target, source_root=REPO_ROOT, catalog=catalog,
            )
            self.assertEqual(config, restored)
            source.write_bytes(source.read_bytes() + b'Changed prompt\n')
            self.assertNotEqual(before, setup_project_agents._target_fingerprint(
                target, source_root=REPO_ROOT, catalog=catalog, config=config,
            ))

    def test_local_rule_entry_and_selection_are_frozen_through_finish(self):
        for mutation in ('create', 'change', 'delete', 'selection'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / 'target'
                target.mkdir()
                shared = target / 'AGENTS.md'
                shared.write_bytes(b'# Shared project route\r\n')
                config = target / '.agents/config.json'
                config.parent.mkdir()
                config.write_text('{"ruleEntry":"AGENTS.local.md"}', encoding='utf-8')
                local = target / 'AGENTS.local.md'
                if mutation != 'create':
                    local.write_bytes(b'# Personal configuration\n')
                session = self.private_session(root)
                with redirect_stdout(StringIO()):
                    self.assertEqual(self.prepare(target, session), 0)
                self.write_generated_outputs(session)
                if mutation in ('create', 'change'):
                    local.write_bytes(b'# Concurrent personal configuration\n')
                elif mutation == 'delete':
                    local.unlink()
                else:
                    config.write_text('{"ruleEntry":"AGENTS.md"}', encoding='utf-8')
                before = self.snapshot_tree(target)
                with redirect_stderr(StringIO()) as error, redirect_stdout(StringIO()):
                    self.assertEqual(setup_project_agents.main(['finish', '--target', str(target),
                        '--session', str(session), *self.source_args()]), 2)
                self.assertIn('target changed after start', error.getvalue())
                self.assertEqual(self.snapshot_tree(target), before)
                self.assertEqual(shared.read_bytes(), b'# Shared project route\r\n')
                self.assertFalse((target / '.agents/smartkit.lock.json').exists())

    def test_native_agent_inventory_freezes_addition_content_deletion_and_moves(self):
        for directory, suffix in (
            ('.codex/agents', '.toml'), ('.cursor/agents', '.md'),
            ('.github/agents', '.agent.md'), ('.qoder/agents', '.md'),
        ):
            with self.subTest(directory=directory), tempfile.TemporaryDirectory() as temporary:
                target = Path(temporary)
                native = target / directory
                native.mkdir(parents=True)
                catalog = setup_project_agents.load_catalog(REPO_ROOT)
                config = setup_project_agents.inspect_project(target, catalog=catalog).config
                def fingerprint():
                    return setup_project_agents._target_fingerprint(
                        target, source_root=REPO_ROOT, catalog=catalog, config=config,
                    )
                baseline = fingerprint()
                (native / 'unrelated.log').write_bytes(b'unrelated work')
                self.assertEqual(fingerprint(), baseline)
                agent = native / f'new-custom{suffix}'
                agent.write_bytes(b'custom Agent content')
                added = fingerprint()
                self.assertNotEqual(added, baseline)
                agent.write_bytes(b'changed custom Agent content')
                self.assertNotEqual(fingerprint(), added)
                agent.unlink()
                self.assertEqual(fingerprint(), baseline)
                agent.write_bytes(b'custom Agent content')
                moved = native / 'nested' / agent.name
                moved.parent.mkdir()
                agent.rename(moved)
                self.assertNotEqual(fingerprint(), added)

    def test_referenced_agent_content_and_reference_changes_are_frozen(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'target'
            native = target / 'team/special.toml'
            native.parent.mkdir(parents=True)
            native.write_bytes(b'model = "current"\n')
            host = target / '.codex/config.toml'
            host.parent.mkdir()
            host.write_text('[agents.local]\nconfig_file = "../team/special.toml"\n', encoding='utf-8')
            catalog = setup_project_agents.load_catalog(REPO_ROOT)
            config = setup_project_agents.inspect_project(target, catalog=catalog).config
            def fingerprint():
                return setup_project_agents._target_fingerprint(target, source_root=REPO_ROOT, catalog=catalog, config=config)
            before = fingerprint()
            native.write_bytes(b'model = "changed"\n')
            self.assertNotEqual(fingerprint(), before)
            before = fingerprint()
            host.write_text('[agents.local]\nconfig_file = "../team/missing.toml"\n', encoding='utf-8')
            self.assertNotEqual(fingerprint(), before)
            session = self.private_session(Path(directory))
            with redirect_stderr(StringIO()) as error:
                self.assertEqual(self.prepare(target, session), 2)
            self.assertIn('missing or not a regular file', error.getvalue())
            self.assertFalse((session / 'request.json').exists())

    def test_writer_inputs_rejects_empty_plan_registration_and_source_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            plan = root / 'plan.md'
            command = ['writer-inputs', '--target', str(target), '--session', str(session), '--plan', str(plan), *self.source_args()]
            plan.write_bytes(b'   \n')
            with redirect_stderr(StringIO()) as error:
                self.assertEqual(setup_project_agents.main(command), 2)
            self.assertIn('nonempty UTF-8', error.getvalue())
            plan.write_bytes(b'Reconcile all requested artifacts.\n')
            with mock.patch.object(setup_project_agents, '_source_fingerprint', return_value='0' * 64), redirect_stderr(StringIO()) as error:
                self.assertEqual(setup_project_agents.main(command), 2)
            self.assertIn('source changed after start', error.getvalue())
            self.write_generated_outputs(session)
            with redirect_stderr(StringIO()) as error:
                self.assertEqual(setup_project_agents.main(command), 2)
            self.assertIn('before registration', error.getvalue())
            self.assertEqual(list(session.glob('writer-inputs-*')), [])

    def test_blueprint_resources_are_opaque_copied_inputs_and_later_drift_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            copy_plugin_source(source)
            asset = next(item for item in setup_project_agents.load_catalog(source).assets
                         if item.id == 'blueprint-change-set-verification')
            opaque = source / asset.source.parent / 'fixed-content.json'
            opaque.write_bytes(b'{opaque to setup, even when not JSON}\x00\xff')
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            arguments = ['--target', str(target), '--session', str(session), '--source-root', str(source),
                         '--source-commit', 'offline', '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1']
            with redirect_stdout(StringIO()):
                self.assertEqual(setup_project_agents.main(['prepare', *arguments]), 0)
            plan = root / 'plan.md'
            plan.write_bytes(b'Use the writer to assess each artifact.\n')
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(setup_project_agents.main(['writer-inputs', *arguments, '--plan', str(plan)]), 0)
            bundle = Path(json.loads(output.getvalue())['bundle'])
            inputs = json.loads((bundle / 'inputs.json').read_bytes())
            item = next(item for item in inputs['inputs'] if item['request']['id'] == asset.id)
            self.assertEqual((bundle / item['blueprint_root'] / 'fixed-content.json').read_bytes(), opaque.read_bytes())
            self.write_generated_outputs(session)
            opaque.write_bytes(b'changed after start')
            for command in (['writer-inputs', '--plan', str(plan)], ['finish']):
                with self.subTest(command=command), redirect_stderr(StringIO()) as error:
                    self.assertEqual(setup_project_agents.main([*command, *arguments]), 2)
                self.assertIn('source changed after start', error.getvalue())
                self.assertEqual(list(target.iterdir()), [])

    def test_writer_inputs_keep_opaque_catalog_ids_out_of_bundle_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            copy_plugin_source(source)
            catalog_path = source / 'setup-assets/catalog/assets.json'
            document = json.loads(catalog_path.read_bytes())
            ids = iter(('con', 'nul', 'prn', 'com1', 'long-' + 'a' * 300))
            for item in document['assets']:
                if item['kind'] == 'blueprint':
                    item['id'] = next(ids)
            catalog_path.write_text(json.dumps(document), encoding='utf-8')
            assets = {item.id: item for item in setup_project_agents.load_catalog(source).assets
                      if item.kind == 'blueprint'}
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            arguments = ['--target', str(target), '--session', str(session), '--source-root', str(source),
                         '--source-commit', 'offline', '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1']
            with redirect_stdout(StringIO()):
                self.assertEqual(setup_project_agents.main(['prepare', *arguments]), 0)
            request = json.loads((session / 'request.json').read_bytes())
            plan = root / 'plan.md'
            plan.write_bytes(b'Preserve request identities and complete blueprint inputs.\n')
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(setup_project_agents.main(['writer-inputs', *arguments, '--plan', str(plan)]), 0)
            bundle = Path(json.loads(output.getvalue())['bundle'])
            inputs = json.loads((bundle / 'inputs.json').read_bytes())
            self.assertEqual([item['request'] for item in inputs['inputs']], request['generation_requests'])
            roots = set()
            for item in inputs['inputs']:
                asset = assets[item['request']['id']]
                copied_root = setup_project_agents.safe_relative(item['blueprint_root'], 'copied blueprint root')
                self.assertNotIn(copied_root.as_posix().casefold(), roots)
                roots.add(copied_root.as_posix().casefold())
                entry = source / asset.source
                files = entry.parent.rglob('*') if asset.target.name == 'SKILL.md' else (entry,)
                expected = {path.relative_to(entry.parent).as_posix(): path.read_bytes()
                            for path in files if path.is_file()}
                self.assertEqual(self.snapshot_tree(bundle / copied_root), expected)
                self.assertEqual(item['blueprint'], (copied_root / entry.name).as_posix())
                self.assertEqual(item['request']['source'], asset.source.as_posix())
                self.assertEqual({resource['path'] for resource in item['blueprint_files']}, set(expected))
                for resource in item['blueprint_files']:
                    self.assertEqual(resource['copy'], (copied_root / resource['path']).as_posix())
                    self.assertEqual(resource['sha256'], hashlib.sha256(expected[resource['path']]).hexdigest())

    def test_unreadable_blueprint_resource_refuses_preparation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            asset = next(item for item in setup_project_agents.load_catalog(REPO_ROOT).assets
                         if item.id == 'blueprint-change-set-verification')
            denied_root = REPO_ROOT / asset.source.parent
            scandir = os.scandir

            def denied(path):
                if Path(path) == denied_root:
                    raise PermissionError('cannot enumerate blueprint resources')
                return scandir(path)

            with mock.patch.object(os, 'scandir', side_effect=denied), redirect_stderr(StringIO()):
                self.assertEqual(self.prepare(target, session), 2)
            self.assertFalse((session / 'request.json').exists())
            self.assertEqual(list(target.iterdir()), [])

    def test_fileless_codex_role_allows_prepare_and_its_declaration_is_frozen(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            host = target / '.codex/config.toml'
            host.parent.mkdir(parents=True)
            host.write_bytes(b'[agents.reviewer]\ndescription = "Review code"\n')
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            request = (session / 'request.json').read_bytes()
            plan = root / 'plan.md'
            plan.write_bytes(b'Preserve the role and assess every blueprint.\n')
            command = ['writer-inputs', '--target', str(target), '--session', str(session), '--plan', str(plan), *self.source_args()]
            with redirect_stdout(StringIO()):
                self.assertEqual(setup_project_agents.main(command), 0)
            host.write_bytes(b'[agents.reviewer]\ndescription = "Changed responsibility"\n')
            with redirect_stderr(StringIO()) as error:
                self.assertEqual(setup_project_agents.main(command), 2)
            self.assertIn('target changed after start', error.getvalue())
            self.assertEqual((session / 'request.json').read_bytes(), request)

    def test_unreadable_skill_support_refuses_prepare_and_writer_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            skill = target / '.agents/skills/change-set-verification'
            support = skill / 'references/private/must-preserve.md'
            support.parent.mkdir(parents=True)
            support.write_bytes(b'Project obligation that must remain visible.\n')
            (skill / 'SKILL.md').write_bytes(b'Existing project Skill.\n')
            before = self.snapshot_tree(target)
            session = self.private_session(root)
            scandir = os.scandir

            def denied(path):
                if Path(path) == support.parent:
                    raise PermissionError(f'cannot enumerate Skill support: {path}')
                return scandir(path)

            with mock.patch.object(os, 'scandir', side_effect=denied), redirect_stderr(StringIO()) as error:
                self.assertEqual(self.prepare(target, session), 2)
            self.assertIn(str(support.parent), error.getvalue())
            self.assertFalse((session / 'request.json').exists())
            self.assertEqual(self.prepare(target, session), 0)
            request = (session / 'request.json').read_bytes()
            registration = (session / 'generated/.setup-generation.json').read_bytes()
            plan = root / 'plan.md'
            plan.write_bytes(b'Preserve every existing project obligation.\n')
            with mock.patch.object(os, 'scandir', side_effect=denied), redirect_stderr(StringIO()) as error:
                status = setup_project_agents.main(['writer-inputs', '--target', str(target), '--session', str(session), '--plan', str(plan), *self.source_args()])
            self.assertEqual(status, 2)
            self.assertIn(str(support.parent), error.getvalue())
            self.assertEqual(list(session.glob('writer-inputs-*')), [])
            self.assertEqual((session / 'request.json').read_bytes(), request)
            self.assertEqual((session / 'generated/.setup-generation.json').read_bytes(), registration)
            self.assertEqual(self.snapshot_tree(target), before)

    def test_agent_reference_traversal_components_remain_frozen_after_normalization(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            native = target / '.codex/agents/local.toml'
            native.parent.mkdir(parents=True)
            native.write_bytes(b'model = "working"\n')
            traversed = target / 'traversed'
            traversed.mkdir()
            (target / '.codex/config.toml').write_text('[agents.local]\nconfig_file = "../traversed/../.codex/agents/local.toml"\n', encoding='utf-8')
            catalog = setup_project_agents.load_catalog(REPO_ROOT)
            config = setup_project_agents.inspect_project(target, catalog=catalog).config
            def fingerprint():
                return setup_project_agents._target_fingerprint(target, source_root=REPO_ROOT, catalog=catalog, config=config)
            before = fingerprint()
            traversed.rmdir()
            self.assertNotEqual(fingerprint(), before)

    def test_writer_inputs_discards_partial_bundle_on_final_drift_check(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            plan = root / 'plan.md'
            plan.write_bytes(b'Reconcile all requested artifacts.\n')
            write_json = setup_project_agents._write_json
            def changed(path, document):
                write_json(path, document)
                if path.name == 'inputs.json':
                    source = target / '.agents/rules/added.md'
                    source.parent.mkdir(parents=True)
                    source.write_bytes(b'External concurrent work\n')
            with mock.patch.object(setup_project_agents, '_write_json', side_effect=changed), redirect_stderr(StringIO()) as error:
                status = setup_project_agents.main(['writer-inputs', '--target', str(target), '--session', str(session), '--plan', str(plan), *self.source_args()])
            self.assertEqual(status, 2)
            self.assertIn('target changed after start', error.getvalue())
            self.assertEqual(list(session.glob('writer-inputs-*')), [])
            self.assertEqual((target / '.agents/rules/added.md').read_bytes(), b'External concurrent work\n')

    def test_writer_inputs_include_recorded_and_unrecorded_files_of_renamed_skill(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            old = PurePosixPath('.agents/skills/old-verifier/SKILL.md')
            helper = old.parent / 'scripts/keep.py'
            extra = old.parent / 'references/project.bin'
            for relative, content in ((old, b'old entry\r\n'), (helper, b'print("keep")\n'), (extra, b'\x00\xff')):
                path = target / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            catalog = setup_project_agents.load_catalog(REPO_ROOT)
            current = next(item for item in setup_project_agents.generation_requests(REPO_ROOT, target, catalog, None) if item['id'] == 'blueprint-change-set-verification')
            (target / '.agents/smartkit.lock.json').write_text(json.dumps({
                'sources': [], 'assets': [], 'contracts': [{
                    'id': current['id'], 'source': current['source'], 'target': str(old),
                    'fingerprint': 'a' * 64, 'outputs': [str(old), str(helper)],
                }],
            }), encoding='utf-8')
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            plan = root / 'plan.md'
            plan.write_bytes(b'Retain valid older Skill support.\n')
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(setup_project_agents.main(['writer-inputs', '--target', str(target), '--session', str(session), '--plan', str(plan), *self.source_args()]), 0)
            bundle = Path(json.loads(output.getvalue())['bundle'])
            inputs = json.loads((bundle / 'inputs.json').read_bytes())
            selected = next(item for item in inputs['inputs'] if item['request']['id'] == current['id'])
            self.assertTrue(any(item['path'] == current['target'] and item['missing'] for item in selected['existing']))
            for relative in (old, helper, extra):
                self.assertEqual((bundle / 'existing' / relative).read_bytes(), (target / relative).read_bytes())
            # Even unrecorded support consumed from the old directory belongs to this session's evidence.
            (target / extra).write_bytes(b'changed')
            with redirect_stderr(StringIO()) as error:
                self.assertEqual(setup_project_agents.main(['writer-inputs', '--target', str(target), '--session', str(session), '--plan', str(plan), *self.source_args()]), 2)
            self.assertIn('target changed after start', error.getvalue())

    def test_writer_inputs_cleanup_failure_preserves_primary_error_and_residual_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            plan = root / 'plan.md'
            plan.write_bytes(b'Reconcile all requested artifacts.\n')
            with mock.patch.object(setup_project_agents, '_write_json', side_effect=OSError('write fault')), \
                 mock.patch.object(setup_project_agents.shutil, 'rmtree', side_effect=OSError('cleanup fault')), \
                 redirect_stderr(StringIO()) as error:
                self.assertEqual(setup_project_agents.main(['writer-inputs', '--target', str(target), '--session', str(session), '--plan', str(plan), *self.source_args()]), 2)
            remaining = list(session.glob('writer-inputs-*'))
            self.assertEqual(len(remaining), 1)
            self.assertIn('write fault', error.getvalue())
            self.assertIn('cleanup fault', error.getvalue())
            self.assertIn(str(remaining[0]), error.getvalue())

    def test_finish_refuses_an_undeclared_native_agent_added_after_prepare(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            native = target / '.cursor/agents'
            native.mkdir(parents=True)
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            (native / 'new-custom.md').write_bytes(b'---\nname: new-custom\n---\nPrompt\n')
            before = self.snapshot_tree(target)
            error = StringIO()
            with redirect_stderr(error):
                status = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session),
                    *self.source_args(),
                ])
            self.assertEqual(status, 2)
            self.assertIn('target changed', error.getvalue())
            self.assertEqual(self.snapshot_tree(target), before)

    def test_finish_installs_only_exactly_declared_generated_skill_resources(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            manifest_path = session / 'generated/.setup-generation.json'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            request = next(
                item for item in manifest['requests']
                if item['id'] == 'blueprint-change-set-verification'
            )
            helper = '.agents/skills/change-set-verification/scripts/select.py'
            exact_cache_path = (
                '.agents/skills/change-set-verification/'
                'scripts/__pycache__/selection.json'
            )
            helper_path = session / 'generated' / PurePosixPath(helper)
            helper_path.parent.mkdir(parents=True)
            helper_path.write_text('print("selected")\n', encoding='utf-8')
            cache_path = session / 'generated' / PurePosixPath(exact_cache_path)
            cache_path.parent.mkdir(parents=True)
            cache_path.write_text('{"selected": true}\n', encoding='utf-8')
            request['outputs'].extend(
                {'path': relative, 'sha256': hashlib.sha256((session / 'generated' / relative).read_bytes()).hexdigest()}
                for relative in (helper, exact_cache_path)
            )
            manifest_path.write_text(json.dumps(manifest), encoding='utf-8')

            with redirect_stdout(StringIO()):
                self.assertEqual(
                    setup_project_agents.main([
                        'finish', '--target', str(target), '--session', str(session),
                        *self.source_args(),
                    ]),
                    0,
                )

            self.assertEqual((target / helper).read_bytes(), helper_path.read_bytes())
            self.assertEqual(
                (target / exact_cache_path).read_bytes(), cache_path.read_bytes()
            )
            ownership = json.loads(
                (target / '.agents/smartkit.lock.json').read_text(encoding='utf-8')
            )
            owned_paths = {item['path'] for item in ownership['assets']}
            self.assertNotIn(helper, owned_paths)
            self.assertNotIn(exact_cache_path, owned_paths)

    def test_finish_rejects_generated_output_omitted_from_exact_manifest(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            undeclared = session / 'generated/.agents/skills/change-set-verification/scripts/extra.py'
            undeclared.parent.mkdir(parents=True)
            undeclared.write_text('pass\n', encoding='utf-8')

            before = self.snapshot_tree(target)
            with redirect_stderr(StringIO()):
                result = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session),
                    *self.source_args(),
                ])

            self.assertEqual(result, 2)
            self.assertEqual(self.snapshot_tree(target), before)

    def test_finish_reports_non_utf8_generation_manifest_without_mutation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            (session / 'generated/.setup-generation.json').write_bytes(b'\xff')

            error = StringIO()
            with redirect_stderr(error):
                result = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session),
                    *self.source_args(),
                ])

            self.assertEqual(result, 2)
            self.assertIn('cannot read generation manifest', error.getvalue())
            self.assertEqual(self.snapshot_tree(target), {})

    def test_generated_outputs_reject_junction_like_directory_without_descent(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            request = json.loads(
                (session / 'request.json').read_text(encoding='utf-8')
            )
            junction = (
                session / 'generated/.agents/skills/change-set-verification'
            )

            with mock.patch.object(
                    setup_project_agents,
                    '_is_link_like',
                    side_effect=lambda path: path == junction,
                ), \
                 self.assertRaisesRegex(
                    setup_project_agents.SetupError,
                    'generated output contains a link-like entry',
                ):
                setup_project_agents._generated_outputs(
                    session, request['generation_requests']
                )

    def test_target_fingerprint_does_not_descend_into_junction_like_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            junction = target / '.agents/rules'
            junction.mkdir(parents=True)
            child = junction / 'outside.txt'
            child.write_text('first\n', encoding='utf-8')
            catalog = setup_project_agents.load_catalog(REPO_ROOT)
            config = setup_project_agents.inspect_project(
                target, catalog=catalog,
            ).config

            def fingerprint() -> str:
                return setup_project_agents._target_fingerprint(
                    target,
                    source_root=REPO_ROOT,
                    catalog=catalog,
                    config=config,
                )

            def link_like(path: Path) -> bool:
                return path == junction

            with mock.patch.object(
                    setup_project_agents,
                    '_is_link_like',
                    side_effect=link_like,
                ), \
                 mock.patch.object(
                    setup_project_agents.os,
                    'readlink',
                    return_value='../outside',
                ):
                first = fingerprint()
                child.write_text('second\n', encoding='utf-8')
                second = fingerprint()

            self.assertEqual(first, second)
            with mock.patch.object(
                    setup_project_agents,
                    '_is_link_like',
                    side_effect=link_like,
                ), \
                 mock.patch.object(
                    setup_project_agents.os,
                    'readlink',
                    side_effect=OSError('inaccessible junction target'),
                ), \
                 self.assertRaisesRegex(
                    setup_project_agents.SetupError,
                    'link-like entry that cannot be fingerprinted',
                ):
                fingerprint()

    def test_http_project_mcp_round_trips_through_prepare_and_finish(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            config = target / '.agents/config.json'
            config.parent.mkdir()
            config.write_text(json.dumps({
                'mcp': [{
                    'id': 'sentry',
                    'url': 'https://mcp.sentry.dev/mcp',
                    'overrides': [{
                        'when': {'harnesses': ['cursor']},
                        'set': {'url': 'https://cursor.sentry.dev/mcp'},
                    }],
                    'readiness': {
                        'harnesses': ['codex'],
                        'operatingSystems': ['linux'],
                        'checks': [],
                    },
                }],
            }), encoding='utf-8')
            session = self.private_session(root)

            self.assertEqual(self.prepare(target, session), 0)
            request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
            self.assertEqual(request['mcp_servers'], [{
                'id': 'sentry',
                'harnesses': ['codex', 'cursor', 'copilot', 'qoder'],
                'url': 'https://mcp.sentry.dev/mcp',
                'overrides': [{
                    'when': {'harnesses': ['cursor']},
                    'set': {'url': 'https://cursor.sentry.dev/mcp'},
                }],
                'readiness': {
                    'harnesses': ['codex'],
                    'operatingSystems': ['linux'],
                    'checks': [],
                },
            }])
            self.write_generated_outputs(session)
            invocation = [
                '--target', str(target), '--session', str(session),
                *self.source_args(),
            ]
            self.assertEqual(setup_project_agents.main(['finish', *invocation]), 0)
            self.assertEqual(
                tomllib.loads((target / '.codex/config.toml').read_text())[
                    'mcp_servers'
                ]['sentry'],
                {'url': 'https://mcp.sentry.dev/mcp'},
            )
            self.assertEqual(
                json.loads((target / '.cursor/mcp.json').read_text())[
                    'mcpServers'
                ]['sentry'],
                {'type': 'http', 'url': 'https://cursor.sentry.dev/mcp'},
            )
            self.assertEqual(
                json.loads((target / '.mcp.json').read_text())[
                    'mcpServers'
                ]['sentry'],
                {'type': 'http', 'url': 'https://mcp.sentry.dev/mcp', 'tools': ['*']},
            )
            self.assertEqual(
                json.loads((target / '.qoder/mcp.json').read_text())[
                    'mcpServers'
                ]['sentry'],
                {'url': 'https://mcp.sentry.dev/mcp'},
            )
            lock = json.loads(
                (target / '.agents/smartkit.lock.json').read_text()
            )
            keys = {
                asset['key'] for asset in lock['assets'] if asset['role'] == 'project-mcp'
            }
            self.assertTrue(any(key.startswith('mcp_servers.sentry.') for key in keys))
            self.assertTrue(any(key.startswith('mcpServers.sentry.') for key in keys))
            self.assertFalse(any(key.startswith('servers.sentry.') for key in keys))
            self.assertFalse((target / '.vscode/mcp.json').exists())

    def test_finish_rejects_cross_target_replay(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            other_target = root / 'other-target'
            target.mkdir()
            other_target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)

            self.assertEqual(
                setup_project_agents.main(
                    ['finish', '--target', str(other_target), '--session', str(session), *self.source_args()]
                ),
                2,
            )
            self.assertEqual(self.snapshot_tree(target), {})
            self.assertEqual(self.snapshot_tree(other_target), {})

    def test_finish_requires_all_generated_outputs_then_writes_a_complete_project(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)

            self.assertEqual(
                setup_project_agents.main(
                    ['finish', '--target', str(target), '--session', str(session), *self.source_args()]
                ),
                2,
            )
            self.assertEqual(self.snapshot_tree(target), {})

            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            self.assertEqual(
                setup_project_agents.main(
                    ['finish', '--target', str(target), '--session', str(session), *self.source_args()]
                ),
                0,
            )
            self.assertTrue((target / '.agents/rules/constraints.md').is_file())
            self.assertTrue((target / '.agents/skills/change-set-verification/SKILL.md').is_file())
            self.assertFalse((target / '.agents/lock.json').exists())

    def test_external_skill_is_snapshotted_and_force_replaces_its_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            config = target / '.agents/config.json'
            config.parent.mkdir(parents=True)
            config.write_text(
                json.dumps(
                    {
                        'skills': [{
                            'source': 'example/repository',
                            'ref': 'main',
                            'include': ['skills/external-check'],
                        }],
                    }
                ),
                encoding='utf-8',
            )
            installed = target / '.agents/skills/external-check'
            session = self.private_session(root)

            def snapshot(specs, *, session, existing_manifest=None):
                self.assertEqual(
                    [item.name for source in specs for item in source.skills],
                    ['external-check'],
                )
                destination = session / 'external-skills'
                for name in ('external-check',):
                    skill = destination / name / 'SKILL.md'
                    skill.parent.mkdir(parents=True)
                    skill.write_text(
                        f'---\nname: {name}\ndescription: Use for checks.\n---\n',
                        encoding='utf-8',
                    )
                (destination / 'sources.json').write_text(
                    json.dumps({'sources': [{
                        'id': 'example/repository',
                        'url': 'https://github.com/example/repository',
                        'requested_ref': 'main', 'resolved_ref': 'main',
                        'ref_kind': 'branch', 'commit': 'a' * 40,
                        'license': {'spdx': 'MIT', 'path': 'LICENSE', 'sha256': 'b' * 64},
                        'skills': [{
                            'id': 'example/external-check',
                            'path': 'skills/external-check',
                            'files': {
                                'SKILL.md': hashlib.sha256(
                                    (destination / 'external-check/SKILL.md').read_bytes()
                                ).hexdigest(),
                            },
                        }],
                    }]}) + '\n', encoding='utf-8'
                )
                return destination

            self.assertEqual(self.prepare(target, session, snapshot=snapshot), 0)
            request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
            self.assertRegex(request['external_snapshot_sha256'], r'^[0-9a-f]{64}$')
            self.assertEqual(
                [item['source'] for item in request['external_sources']],
                ['example/repository'],
            )
            self.write_generated_outputs(session)
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(
                    setup_project_agents.main(
                        ['finish', '--target', str(target), '--session', str(session), *self.source_args()]
                    ),
                    0,
                )
            self.assertIn('name: external-check', (installed / 'SKILL.md').read_text())
            result = json.loads(output.getvalue())
            self.assertEqual(result['external_skills'], ['external-check'])
            self.assertEqual(result['external_sources'], [{
                'id': 'example/repository',
                'url': 'https://github.com/example/repository',
                'requested_ref': 'main',
                'resolved_ref': 'main',
                'ref_kind': 'branch',
                'commit': 'a' * 40,
                'license': {
                    'spdx': 'MIT',
                    'path': 'LICENSE',
                    'sha256': 'b' * 64,
                },
                'skills': [{
                    'id': 'example/external-check',
                    'path': 'skills/external-check',
                }],
            }])

    def test_finish_rejects_external_snapshot_metadata_changed_after_prepare(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            config = target / '.agents/config.json'
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps({
                'skills': [{
                    'source': 'example/repository',
                    'include': ['skills/external-check'],
                }],
            }), encoding='utf-8')
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            metadata = session / 'external-skills/sources.json'
            document = json.loads(metadata.read_text(encoding='utf-8'))
            document['sources'][0]['secret'] = 'must-not-enter-manifest'
            metadata.write_text(json.dumps(document), encoding='utf-8')

            with redirect_stderr(StringIO()):
                result = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session),
                    *self.source_args(),
                ])

            self.assertEqual(result, 2)
            self.assertEqual(self.snapshot_tree(target), {
                '.agents/config.json': config.read_bytes(),
            })

    def test_prepare_reports_external_license_failure_without_writing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            config = target / '.agents/config.json'
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps({
                'skills': [{
                    'source': 'example/repository',
                    'include': ['skills/external-check'],
                }],
            }), encoding='utf-8')
            session = self.private_session(root)

            def reject(*args, **kwargs):
                raise setup_project_agents.ExternalSkillError(
                    'external source license example/repository is ambiguous'
                )

            with redirect_stderr(StringIO()):
                result = self.prepare(target, session, snapshot=reject)

            self.assertEqual(result, 2)
            self.assertEqual(self.snapshot_tree(target), {
                '.agents/config.json': config.read_bytes(),
            })

    def test_first_adoption_rejects_conflicting_managed_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            collision = target / '.agents/rules/constraints.md'
            collision.parent.mkdir(parents=True)
            collision.write_text('user-owned\n', encoding='utf-8')
            before = self.snapshot_tree(target)

            with redirect_stderr(StringIO()):
                self.assertEqual(
                    setup_project_agents.main(
                        ['finish', '--target', str(target), '--session', str(session), *self.source_args()]
                    ),
                    2,
                )
            self.assertEqual(self.snapshot_tree(target), before)

    def test_finish_rejects_tampered_selections_without_writing(self):
        tamper = (
            ('selected_rules', ['unknown-rule']),
            ('selected_skills', ['refactor-code', 'refactor-code']),
        )
        for key, value in tamper:
            with self.subTest(key=key), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                target = root / 'target'
                target.mkdir()
                session = self.private_session(root)
                self.assertEqual(self.prepare(target, session), 0)
                self.write_generated_outputs(session)
                request_path = session / 'request.json'
                request = json.loads(request_path.read_text(encoding='utf-8'))
                request[key] = value
                request_path.write_text(json.dumps(request), encoding='utf-8')

                self.assertEqual(
                    setup_project_agents.main(
                        ['finish', '--target', str(target), '--session', str(session), *self.source_args()]
                    ),
                    2,
                )
                self.assertEqual(self.snapshot_tree(target), {})

    def test_finish_emits_one_project_scoped_structured_result(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            finish_args = [
                'finish', '--target', str(target), '--session', str(session),
                *self.source_args(),
            ]

            finish_output = StringIO()
            with redirect_stdout(finish_output):
                self.assertEqual(setup_project_agents.main(finish_args), 0)
            finish_result = json.loads(finish_output.getvalue())
            self.assertEqual(finish_result['phase'], 'finish')
            self.assertEqual(finish_result['source_commit'], self.source_commit)
            self.assertEqual(finish_result['changed_paths'], sorted(finish_result['changed_paths']))
            self.assertIn('.agents/rules/constraints.md', finish_result['changed_paths'])
            self.assertEqual(
                finish_result['harnesses'], ['codex', 'cursor', 'copilot', 'qoder']
            )
            self.assertEqual(finish_result['external_skills'], [])
            self.assertEqual(finish_result['external_sources'], [])
            self.assertEqual(finish_result['preserved_paths'], [])
            self.assertEqual(
                set(finish_result),
                {
                    'phase', 'source_commit', 'changed_paths', 'harnesses',
                    'external_skills', 'external_sources', 'preserved_paths',
                    'setup_config_sha256',
                },
            )
            self.assertEqual(finish_result['setup_config_sha256'], hashlib.sha256(
                (target / '.agents/config.json').read_bytes()
            ).hexdigest())

    def test_finish_rolls_back_when_post_apply_validation_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            before = self.snapshot_tree(target)
            real_plan = setup_project_agents._plan
            calls = 0

            def fail_postcondition(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise setup_project_agents.SetupError('injected post-apply failure')
                return real_plan(*args, **kwargs)

            error = StringIO()
            with mock.patch.object(
                    setup_project_agents,
                    '_plan',
                    side_effect=fail_postcondition,
                ), \
                 redirect_stderr(error):
                result = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session),
                    *self.source_args(),
                ])

            self.assertEqual(result, 2)
            self.assertIn('injected post-apply failure', error.getvalue())
            self.assertEqual(self.snapshot_tree(target), before)

    def test_finish_preserves_unrelated_target_change_during_postcondition(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            real_plan = setup_project_agents._plan
            calls = 0
            concurrent = target / 'concurrent.txt'

            def add_concurrent_change(*args, **kwargs):
                nonlocal calls
                calls += 1
                result = real_plan(*args, **kwargs)
                if calls == 2:
                    concurrent.write_text('keep concurrent work\n', encoding='utf-8')
                return result

            output = StringIO()
            with mock.patch.object(
                    setup_project_agents,
                    '_plan',
                    side_effect=add_concurrent_change,
                ), \
                 redirect_stdout(output):
                result = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session),
                    *self.source_args(),
                ])

            self.assertEqual(result, 0)
            self.assertEqual(json.loads(output.getvalue())['phase'], 'finish')
            self.assertEqual(
                concurrent.read_text(encoding='utf-8'), 'keep concurrent work\n'
            )
            self.assertTrue((target / '.agents/smartkit.lock.json').is_file())

    def test_finish_keeps_old_verifier_while_an_independent_role_references_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            relative = '.codex/agents/change-set-verifier.toml'
            adapter = target / relative
            adapter.parent.mkdir(parents=True)
            adapter.write_text('name = "change-set-verifier"\n', encoding='utf-8')
            (target / '.codex/config.toml').write_text(
                '[agents.review]\nconfig_file = "agents/change-set-verifier.toml"\n',
                encoding='utf-8',
            )
            lock = target / '.agents/smartkit.lock.json'
            lock.parent.mkdir(parents=True)
            lock.write_text(json.dumps({
                'sources': [], 'assets': [{
                    'kind': 'file', 'role': 'agent', 'path': relative,
                    'digest': hashlib.sha256(adapter.read_bytes()).hexdigest(),
                }],
            }), encoding='utf-8')
            session = self.private_session(root)
            with redirect_stdout(StringIO()):
                self.assertEqual(self.prepare(target, session), 0)
            self.write_generated_outputs(session)
            before = self.snapshot_tree(target)
            errors = StringIO()
            with redirect_stdout(StringIO()), redirect_stderr(errors):
                status = setup_project_agents.main([
                    'finish', '--target', str(target), '--session', str(session), *self.source_args(),
                ])
            self.assertEqual(status, 2)
            self.assertIn('agents.review.config_file', errors.getvalue())
            self.assertEqual(self.snapshot_tree(target), before)

    def test_finish_omits_retired_verifier_on_all_hosts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = self.private_session(root)
            prepare_args = [
                'prepare', '--target', str(target), '--session', str(session),
                *self.source_args(),
            ]
            self.assertEqual(setup_project_agents.main(prepare_args), 0)
            request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
            self.assertNotIn('model_requests', request)
            self.assertNotIn('selected_agents', request)
            self.write_generated_outputs(session)

            with redirect_stdout(StringIO()):
                self.assertEqual(
                    setup_project_agents.main(
                        [
                            'finish', '--target', str(target), '--session', str(session),
                            *self.source_args(),
                        ]
                    ),
                    0,
                )
            for relative in (
                '.codex/agents/change-set-verifier.toml',
                '.qoder/agents/change-set-verifier.md',
                '.cursor/agents/change-set-verifier.md',
                '.github/agents/change-set-verifier.agent.md',
            ):
                self.assertFalse((target / relative).exists())
            ownership = json.loads(
                (target / '.agents/smartkit.lock.json').read_text(encoding='utf-8')
            )
            self.assertFalse(any(item['role'] == 'agent' for item in ownership['assets']))

    def test_project_agent_round_trips_through_prepare_and_finish(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            source = target / '.agents/agents/l10n.md'
            source.parent.mkdir(parents=True)
            source.write_text('# L10n\n\nUse project localization policy.\n', encoding='utf-8')
            config = target / '.agents/config.json'
            config.write_text(json.dumps({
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
            session = self.private_session(root)
            invocation = [
                '--target', str(target), '--session', str(session), *self.source_args(),
            ]

            self.assertEqual(setup_project_agents.main(['prepare', *invocation]), 0)
            request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
            self.assertEqual(request['project_agents'][0]['id'], 'l10n')
            self.write_generated_outputs(session)
            with redirect_stdout(StringIO()):
                self.assertEqual(setup_project_agents.main(['finish', *invocation]), 0)

            self.assertTrue((target / '.codex/agents/l10n.toml').is_file())
            self.assertTrue((target / '.cursor/agents/l10n.md').is_file())
            self.assertTrue((target / '.github/agents/l10n.agent.md').is_file())
            self.assertTrue(source.is_file())

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX session ownership checks')
    def test_rejects_nonprivate_session_before_target_mutation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target = root / 'target'
            target.mkdir()
            session = root / 'session'
            session.mkdir(mode=0o755)
            session.chmod(0o755)

            self.assertEqual(self.prepare(target, session), 2)
            self.assertEqual(stat.S_IMODE(session.stat().st_mode), 0o755)
            self.assertEqual(self.snapshot_tree(target), {})


class SetupEndToEndTest(unittest.TestCase):
    """The public setup path, without depending on retired synchronizer fixtures."""

    @mock.patch.dict(os.environ, {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': 'core.autocrlf',
        'GIT_CONFIG_VALUE_0': 'true',
    })
    def test_source_fixtures_exclude_local_state_and_isolate_git_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'local-source'
            source.mkdir()
            (source / 'VERSION').write_bytes(b'fixture source\n')
            for name in ('.git', '.worktrees', '.venv', '.playwright-mcp', '__pycache__'):
                local = source / name
                local.mkdir()
                (local / 'private-state').write_bytes(b'not plugin source')
            copied = root / 'copied'
            with mock.patch('setup_test_support.REPO_ROOT', source):
                copy_plugin_source(copied)
            self.assertEqual([path.name for path in copied.iterdir()], ['VERSION'])
            self.assertEqual((copied / 'VERSION').read_bytes(), b'fixture source\n')
            run_git(copied, 'init', '--quiet')
            run_git(copied, 'checkout', '--quiet', '-b', 'master')
            run_git(copied, 'config', 'user.email', 'test@example.invalid')
            run_git(copied, 'config', 'user.name', 'Setup Test')
            run_git(copied, 'add', '.')
            run_git(copied, 'commit', '--quiet', '-m', 'minimal fixture')

            first = root / 'first'
            second = root / 'second'
            first.mkdir()
            second.mkdir()
            with mock.patch('setup_test_support._source_repository', return_value=copied):
                origin, work = make_origin(first)
                baseline = run_git(work, 'rev-parse', 'HEAD')
                (work / 'VERSION').write_bytes(b'changed by first case\n')
                run_git(work, 'add', 'VERSION')
                run_git(work, 'commit', '--quiet', '-m', 'first case change')
                run_git(work, 'push', '--quiet', 'origin', 'master')
                _, independent = make_origin(second)
            self.assertEqual(run_git(independent, 'rev-parse', 'HEAD'), baseline)
            self.assertEqual((independent / 'VERSION').read_bytes(), b'fixture source\n')
            self.assertNotEqual(run_git(origin, 'rev-parse', 'HEAD'), baseline)

    @staticmethod
    def private_session(root: Path, name: str) -> Path:
        session = root / name
        session.mkdir(mode=0o700)
        session.chmod(0o700)
        return session

    @staticmethod
    def snapshot_tree(root: Path) -> dict[str, bytes]:
        return {
            path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob('*'))
            if path.is_file()
        }

    @staticmethod
    def write_generated_outputs(session: Path) -> None:
        request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
        declarations = []
        for item in request['generation_requests']:
            relative = item['target']
            path = session / 'generated' / PurePosixPath(relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'# generated {path.name}\n', encoding='utf-8')
            declarations.append({'id': item['id'], 'outputs': [
                {'path': relative, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()},
            ]})
        (session / 'generated/.setup-generation.json').write_text(
            json.dumps({'version': 2, 'requests': declarations}), encoding='utf-8'
        )

    def bootstrap_prepare(self, origin: Path, target: Path, session: Path) -> None:
        with mock.patch.object(bootstrap, 'CANONICAL_REPOSITORY', origin.as_uri()):
            self.assertEqual(
                bootstrap.main([
                    'prepare', '--target', str(target), '--session', str(session),
                    '--completion-protocol', 'setup-version-codegraph-v1',
                ]),
                0,
            )

    def finish_pinned(self, target: Path, session: Path) -> tuple[int, dict[str, object] | None]:
        request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
        source_root = Path(request['source_root'])
        completed = subprocess.run(
            (
                sys.executable,
                str(source_root / 'skills/setup-project-agents/scripts/setup_project_agents.py'),
                'finish', '--target', str(target), '--session', str(session),
                '--source-root', str(source_root),
                '--source-commit', request['source_commit'] or 'offline', '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
            ),
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return completed.returncode, json.loads(completed.stdout) if completed.stdout else None

    def finish_with_injected_transaction_failure(self, target: Path, session: Path) -> int:
        """Only fault injection stays in-process; ordinary E2E finishes use the pinned CLI."""
        request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
        return setup_project_agents.main([
            'finish', '--target', str(target), '--session', str(session),
            '--source-root', request['source_root'],
            '--source-commit', request['source_commit'] or 'offline', '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
        ])

    def test_remote_master_upgrade_is_idempotent_and_keeps_setup_control_plane_out_of_snapshot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            origin, work = make_origin(root)
            target = root / 'target'
            target.mkdir()

            first_session = self.private_session(root, 'first-session')
            self.bootstrap_prepare(origin, target, first_session)
            self.write_generated_outputs(first_session)
            first_result, _ = self.finish_pinned(target, first_session)
            self.assertEqual(first_result, 0)
            self.assertFalse((target / '.agents/lock.json').exists())
            self.assertFalse((target / '.codex/hooks.json').exists())
            self.assertFalse((target / '.cursor/hooks.json').exists())
            self.assertFalse((target / '.github/hooks/project-agent-tool-check.json').exists())
            self.assertNotIn(
                'hooks', tomllib.loads((target / '.codex/config.toml').read_text()).get('features', {})
            )
            self.assertFalse((target / '.github/copilot/settings.json').exists())
            self.assertFalse((target / '.agents/skills/setup-project-agents').exists())
            (target / 'unmanaged.txt').write_text('keep\n', encoding='utf-8')
            before_upgrade = self.snapshot_tree(target)

            rule = work / 'setup-assets/templates/harness-config/cursor.cli.json'
            rule_document = json.loads(rule.read_text(encoding='utf-8'))
            rule_document['permissions']['allow'].append('Shell(git status)')
            rule.write_text(json.dumps(rule_document) + '\n', encoding='utf-8')
            run_git(work, 'add', 'setup-assets/templates/harness-config/cursor.cli.json')
            run_git(work, 'commit', '--quiet', '-m', 'update managed rule')
            run_git(work, 'push', '--quiet', 'origin', 'master')

            second_session = self.private_session(root, 'second-session')
            self.bootstrap_prepare(origin, target, second_session)
            self.write_generated_outputs(second_session)
            second_result, second_output = self.finish_pinned(target, second_session)
            self.assertEqual(second_result, 0)
            assert second_output is not None
            self.assertIn('.cursor/cli.json', second_output['changed_paths'])
            self.assertEqual((target / 'unmanaged.txt').read_bytes(), before_upgrade['unmanaged.txt'])
            after_upgrade = self.snapshot_tree(target)
            changed = {
                path for path in set(before_upgrade) | set(after_upgrade)
                if before_upgrade.get(path) != after_upgrade.get(path)
            }
            self.assertEqual(
                changed,
                {
                    '.cursor/cli.json',
                    '.agents/smartkit.lock.json',
                },
            )

            third_session = self.private_session(root, 'third-session')
            self.bootstrap_prepare(origin, target, third_session)
            self.write_generated_outputs(third_session)
            third_result, third_output = self.finish_pinned(target, third_session)
            self.assertEqual(third_result, 0)
            assert third_output is not None
            self.assertEqual(third_output['changed_paths'], [])

    def test_failure_paths_fall_back_fail_closed_and_restore_the_original_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            origin, work = make_origin(root)
            target = root / 'target'
            target.mkdir()

            invalid_catalog = work / 'setup-assets/catalog/assets.json'
            document = json.loads(invalid_catalog.read_text(encoding='utf-8'))
            document['plugin']['ref'] = 'not-master'
            invalid_catalog.write_text(json.dumps(document), encoding='utf-8')
            run_git(work, 'add', 'setup-assets/catalog/assets.json')
            run_git(work, 'commit', '--quiet', '-m', 'invalid fetched source')
            run_git(work, 'push', '--quiet', 'origin', 'master')
            before_invalid = self.snapshot_tree(target)
            invalid_session = self.private_session(root, 'invalid-session')
            with mock.patch.object(bootstrap, 'CANONICAL_REPOSITORY', origin.as_uri()):
                self.assertEqual(
                    bootstrap.main(['prepare', '--target', str(target), '--session', str(invalid_session)]),
                    1,
                )
            self.assertEqual(self.snapshot_tree(target), before_invalid)

            offline_target = root / 'offline-target'
            offline_target.mkdir()
            offline_session = self.private_session(root, 'offline-session')
            stderr = StringIO()
            with mock.patch.object(bootstrap, 'CANONICAL_REPOSITORY', (root / 'missing.git').as_uri()), redirect_stderr(stderr):
                self.assertEqual(
                    bootstrap.main([
                        'prepare', '--target', str(offline_target), '--session', str(offline_session),
                        '--completion-protocol', 'setup-version-codegraph-v1',
                    ]),
                    0,
                )
            self.assertIn('WARNING: canonical master is unavailable', stderr.getvalue())

            source = root / 'source'
            copy_plugin_source(source)
            baseline_session = self.private_session(root, 'baseline-session')
            self.assertEqual(setup_project_agents.main([
                'prepare', '--target', str(target), '--session', str(baseline_session),
                '--source-root', str(source),
                '--source-commit', 'a' * 40, '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
            ]), 0)
            self.write_generated_outputs(baseline_session)
            self.assertEqual(self.finish_pinned(target, baseline_session)[0], 0)
            original = self.snapshot_tree(target)
            collision_target = root / 'collision-target'
            collision_target.mkdir()
            collision = collision_target / '.codex/rules/setup-project-agents.rules'
            collision.parent.mkdir(parents=True)
            collision.write_text('user collision\n', encoding='utf-8')
            collision_content = collision.read_bytes()
            collision_session = self.private_session(root, 'collision-session')
            self.assertEqual(setup_project_agents.main([
                'prepare', '--target', str(collision_target), '--session', str(collision_session),
                '--source-root', str(source),
                '--source-commit', 'a' * 40, '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
            ]), 0)
            self.write_generated_outputs(collision_session)
            self.assertEqual(self.finish_pinned(collision_target, collision_session)[0], 2)
            self.assertEqual(
                collision.read_bytes(),
                collision_content,
            )

            source_rule = source / 'setup-assets/templates/harness-config/codex.config.toml'
            source_rule.write_text(
                source_rule.read_text(encoding='utf-8') + '\n# changed once\n',
                encoding='utf-8',
            )
            second_source_rule = source / 'setup-assets/templates/harness-config/cursor.cli.json'
            second_document = json.loads(
                second_source_rule.read_text(encoding='utf-8')
            )
            second_document['permissions']['deny'].append('Shell(git clean)')
            second_source_rule.write_text(
                json.dumps(second_document) + '\n',
                encoding='utf-8',
            )
            rollback_session = self.private_session(root, 'rollback-session')
            self.assertEqual(setup_project_agents.main([
                'prepare', '--target', str(target), '--session', str(rollback_session),
                '--source-root', str(source),
                '--source-commit', 'b' * 40, '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v1',
            ]), 0)
            self.write_generated_outputs(rollback_session)
            before_rollback = self.snapshot_tree(target)
            real_replace = transaction._replace
            calls = 0

            def replace_then_fail(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError('injected replacement failure')
                return real_replace(*args, **kwargs)

            with mock.patch.object(transaction, '_replace', side_effect=replace_then_fail):
                self.assertEqual(self.finish_with_injected_transaction_failure(target, rollback_session), 2)
            self.assertEqual(self.snapshot_tree(target), before_rollback)


if __name__ == '__main__':
    unittest.main()
