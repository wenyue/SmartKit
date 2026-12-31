from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from unittest import mock

import test_setup_external as external_fixtures
import test_setup_workflow as fixtures
from setup_test_support import project_config_environment


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/setup-project-agents/scripts'))

import workflow  # noqa: E402
from agents_setup.generation import current_contracts  # noqa: E402
from project_config.ownership import serialize_ownership  # noqa: E402
from project_state.ownership import OwnershipState  # noqa: E402


class InPlaceUpgradeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.target = Path(temporary.name) / 'project'
        self.target.mkdir()
        fixtures.run_git(self.target, 'init', '--quiet')
        fixtures.SetupWorkflowTest.write_matt_context(self.target)
        self.config = self.target / '.agents/config.json'
        self.config.parent.mkdir()
        self.config.write_text(json.dumps({
            'maintenance': {'mode': 'local'}, 'setupVersion': '1.2.32',
        }), encoding='utf-8')
        catalog = workflow.load_catalog(ROOT)
        self.version = catalog.plugin_version.rsplit('.', 1)[0] + '.0'
        self.contracts = tuple(
            replace(item, outputs=(item.target, item.target.with_suffix('.zh-CN.md')))
            for item in current_contracts(ROOT, catalog)
        )
        self.lock = self.target / '.agents/smartkit.lock.json'
        self.write_lock(self.contracts)
        for contract in self.contracts:
            path = self.target / contract.target
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / contract.source).read_bytes())
            path.with_suffix('.zh-CN.md').write_text('# 项目文档\n', encoding='utf-8')
        self.rule = self.target / '.agents/rules/constraints.md'

        # A public upgrade of an existing project must never launch first-time setup.
        patch = mock.patch.object(workflow, '_create_session', side_effect=AssertionError('unexpected session'))
        patch.start()
        self.addCleanup(patch.stop)
        runtime = mock.patch.object(workflow, '_verify_codegraph', return_value={
            'ready': True, 'message': 'test MCP responds',
        })
        self.runtime = runtime.start()
        self.addCleanup(runtime.stop)

    def write_lock(self, contracts):
        self.lock.write_bytes(serialize_ownership(OwnershipState((), (), contracts, True)))

    def upgrade(self, *options, expected=0):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = workflow.main(['upgrade', '--target', str(self.target), *options])
        self.assertEqual(result, expected, stderr.getvalue() + stdout.getvalue())
        return json.loads(stdout.getvalue()) if expected == 0 else stderr.getvalue() + stdout.getvalue()

    def snapshot(self):
        return {
            path.relative_to(self.target): path.read_bytes()
            for path in self.target.rglob('*')
            if path.is_file() and '.git' not in path.relative_to(self.target).parts
        }

    def test_preview_is_read_only_and_finish_preserves_authored_and_unrelated_files(self):
        self.write_lock(tuple(replace(item, outputs=(item.target,)) for item in self.contracts))
        mirrors = [self.target / item.target.with_suffix('.zh-CN.md') for item in self.contracts]
        for path in mirrors:
            path.unlink()
        unrelated = self.target / 'work-in-progress.txt'
        unrelated.write_bytes(b'independent local edits\n')
        before = self.snapshot()
        preview = self.upgrade()
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn('session', preview)
        expected = {path.relative_to(self.target).as_posix() for path in mirrors}
        self.assertEqual({request['mirror'] for request in preview['generation_requests']}, expected)
        self.assertTrue(expected.issubset(preview['outputs']))
        self.assertIn('missing in-place upgrade output', self.upgrade('--finish', preview['fingerprint'], expected=2))
        self.rule.write_bytes(b'# Migrated project policy\n')
        for path in mirrors:
            path.write_text('# 更新后的项目文档\n', encoding='utf-8')
        finish = self.upgrade('--finish', preview['fingerprint'])
        self.assertEqual(finish['check'], 'clean')
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], self.version)
        self.assertEqual(self.rule.read_bytes(), b'# Migrated project policy\n')
        self.assertEqual(unrelated.read_bytes(), b'independent local edits\n')
        self.assertIn('.agents/rules/constraints.md', (self.target / 'AGENTS.md').read_text())
        self.assertNotIn('.zh-CN.md', (self.target / 'AGENTS.md').read_text())
        self.assertTrue(expected.isdisjoint(finish['preserved_paths']))
        for contract in json.loads(self.lock.read_bytes())['contracts']:
            self.assertIn(Path(contract['target']).with_suffix('.zh-CN.md').as_posix(), contract['outputs'])
        self.assertTrue((self.target / '.codex/config.toml').is_file())

    def test_failed_verification_leaves_edits_and_prior_version_for_retry(self):
        preview = self.upgrade()
        self.rule.write_bytes(b'# Completed part of migration\n')
        self.runtime.side_effect = workflow.WorkflowError('fixture MCP unavailable')
        error = self.upgrade('--finish', preview['fingerprint'], expected=2)
        self.assertIn('fixture MCP unavailable', error)
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], '1.2.32')
        self.assertEqual(self.rule.read_bytes(), b'# Completed part of migration\n')
        self.runtime.side_effect = None
        retry = self.upgrade()
        self.upgrade('--finish', retry['fingerprint'])
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], self.version)
        self.assertEqual(self.rule.read_bytes(), b'# Completed part of migration\n')

    def test_retry_after_version_write_failure_reuses_finished_configuration(self):
        preview = self.upgrade()
        self.rule.write_bytes(b'# Authored before the first finish\n')
        with mock.patch.object(workflow, '_prepare_setup_version', side_effect=OSError('version update failed')):
            error = self.upgrade('--finish', preview['fingerprint'], expected=2)
        self.assertIn('version update failed', error)
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], '1.2.32')
        adapter = self.target / '.codex/config.toml'
        adapter_before = adapter.read_bytes()
        retry = self.upgrade()
        self.upgrade('--finish', retry['fingerprint'])
        self.assertEqual(self.rule.read_bytes(), b'# Authored before the first finish\n')
        self.assertEqual(adapter.read_bytes(), adapter_before)
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], self.version)

    def test_existing_unowned_blueprint_target_is_never_claimed(self):
        self.write_lock(tuple(
            item for item in self.contracts
            if self.target / item.target != self.rule
        ))
        self.rule.write_bytes(b'# Personal policy in a colliding path\n')
        before = self.snapshot()
        self.upgrade(expected=2)
        self.assertEqual(self.snapshot(), before)

    def test_finish_records_new_supporting_output_created_in_place(self):
        skill = next(item for item in self.contracts if item.target.name == 'SKILL.md')
        support = skill.target.parent / 'references/upgrade.md'
        options = []
        for relative in [*(path for item in self.contracts for path in item.outputs), support]:
            options.extend(['--output', str(relative)])
        preview = self.upgrade(*options)
        path = self.target / support
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'# Project-specific checks\n')
        self.upgrade(*options, '--finish', preview['fingerprint'])
        recorded = json.loads(self.lock.read_bytes())['contracts']
        outputs = next(item['outputs'] for item in recorded if item['id'] == skill.id)
        self.assertIn(str(support), outputs)
        self.assertEqual(path.read_bytes(), b'# Project-specific checks\n')

    def test_explicit_outputs_require_mirrors_and_preview_rejects_unowned_mirrors(self):
        options = [value for item in self.contracts for value in ('--output', str(item.target))]
        self.assertIn('entry and mirror', self.upgrade(*options, expected=2))
        self.write_lock(tuple(replace(item, outputs=(item.target,)) for item in self.contracts))
        before = self.snapshot()
        self.assertIn('unowned project file', self.upgrade(expected=2))
        self.assertEqual(self.snapshot(), before)

    def test_upgrade_refreshes_declared_external_skill_and_records_its_provenance(self):
        from agents_setup import external

        work, origin = external_fixtures.SetupExternalSkillTest().make_repository(self.target.parent)
        repository = 'example/repository'
        source_url = 'https://github.com/' + repository
        source_path = 'plugins/example/skills/external-check'
        config = json.loads(self.config.read_bytes())
        config['skills'] = [{'source': repository, 'ref': 'main', 'include': [source_path]}]
        self.config.write_text(json.dumps(config), encoding='utf-8')
        environment = external.isolated_git_environment

        def local_transport(cwd):
            # Keep production metadata and Git ref resolution while permitting only file transport.
            return {
                **environment(cwd), 'GIT_ALLOW_PROTOCOL': 'file', 'GIT_CONFIG_COUNT': '1',
                'GIT_CONFIG_KEY_0': f'url.{origin.as_uri()}.insteadOf', 'GIT_CONFIG_VALUE_0': source_url,
            }

        with mock.patch.object(external, 'isolated_git_environment', side_effect=local_transport):
            initial = self.upgrade('--finish', self.upgrade()['fingerprint'])['external_sources'][0]
            installed = self.target / '.agents/skills/external-check/SKILL.md'
            previous_content = installed.read_bytes()
            source = work / source_path / 'SKILL.md'
            source.write_text(source.read_text(encoding='utf-8') + '\nNew upstream content.\n', encoding='utf-8')
            fixtures.run_git(work, 'add', '.')
            fixtures.run_git(work, 'commit', '--quiet', '-m', 'update declared external Skill')
            fixtures.run_git(work, 'push', '--quiet', 'origin', 'main')
            # Reuse the recorded ownership and external baseline to exercise an upgrade of installed assets.
            config = json.loads(self.config.read_bytes())
            config['setupVersion'] = '1.2.32'
            self.config.write_text(json.dumps(config), encoding='utf-8')
            preview = self.upgrade()
            self.assertEqual(installed.read_bytes(), previous_content)
            result = self.upgrade('--finish', preview['fingerprint'])

        commit = subprocess.check_output(['git', '-C', str(work), 'rev-parse', 'HEAD'], text=True).strip()
        self.assertNotEqual(initial['commit'], commit)
        self.assertEqual(result['external_sources'], [{**initial, 'commit': commit}])
        recorded = json.loads(self.lock.read_bytes())
        self.assertEqual(recorded['sources'], result['external_sources'])
        self.assertEqual(recorded['sources'][0]['url'], source_url)
        self.assertEqual(recorded['sources'][0]['license']['spdx'], 'MIT')
        asset = next(asset for asset in recorded['assets'] if asset['path'] == '.agents/skills/external-check')
        self.assertEqual((asset['source'], asset['source_path']), (repository, source_path))
        self.assertIn('New upstream content.', installed.read_text(encoding='utf-8'))

    def test_public_setup_inspects_migrates_and_returns_to_regular_upgrade(self):
        from project_config import repository
        config = workflow.project_configuration
        home = self.target.parent / 'migration-storage'
        with mock.patch.dict(os.environ, project_config_environment(home)):
            old = {'mode': 'repository', 'repository': 'review/config', 'branch': 'main', 'entry': 'old-slug'}
            self.config.write_text(json.dumps({'setupVersion': '1.2.34', 'maintenance': old}), encoding='utf-8')
            checkout = repository._checkout_path('review/config', 'main')
            checkout.mkdir(parents=True)
            fixtures.run_git(checkout, 'init', '--quiet')
            fixtures.run_git(checkout, 'checkout', '--quiet', '-b', 'main')
            fixtures.run_git(checkout, 'remote', 'add', 'origin', 'https://github.com/review/config.git')
            (checkout / '.git/smartkit-project-config.json').write_text(json.dumps({
                'repository': 'review/config', 'branch': 'main'}), encoding='utf-8')
            entry = checkout / 'actual-directory'
            entry.mkdir()
            (entry / 'manifest.json').write_bytes(config._json({'files': [], 'directories': []}))
            def inspect():
                out = StringIO()
                with redirect_stdout(out):
                    self.assertEqual(workflow.main(['inspect', '--target', str(self.target)]), 0, out.getvalue())
                return json.loads(out.getvalue())
            context = self.target / 'docs/agents/domain.md'
            content = context.read_bytes()
            context.unlink()
            original = self.snapshot()
            first = inspect()
            self.assertEqual(first['migration_decision'], 'choose_repository_relative_directory')
            self.assertEqual(first['migrations']['entries'][0]['script'], 'references/migrations/1_3_0.py')
            args = ('--migration-entry-directory', 'actual-directory')
            preview = self.upgrade(*args)
            self.assertEqual(preview['phase'], 'upgrade-migration')
            self.assertEqual(original, self.snapshot())
            self.assertEqual(self.upgrade(*args, '--accept-migration-plan', preview['fingerprint'])['status'], 'migrated')
            self.assertIn('Matt repository setup is incomplete', self.upgrade(expected=2))
            context.write_bytes(content)
            final = inspect()
            self.assertNotIn('migration_decision', final)
            self.assertEqual(final['next_command'], 'upgrade')
            self.assertEqual(self.upgrade()['phase'], 'upgrade')

    def test_upgrade_rolls_back_when_git_inclusion_applies_after_directory_creation(self):
        self.config.write_text(json.dumps({
            'setupVersion': '1.2.32', 'maintenance': {'mode': 'local-only'},
        }), encoding='utf-8')
        (self.target / '.gitignore').write_text('!/.codex/\n', encoding='utf-8')
        self.assertFalse((self.target / '.codex').exists())
        preview = self.upgrade()
        old = self.snapshot()
        git_exclude = self.target / '.git/info/exclude'
        old_exclude = git_exclude.read_bytes()
        diagnostic = self.upgrade('--finish', preview['fingerprint'], expected=2)
        self.assertIn('existing Git rule explicitly includes configuration path', diagnostic)
        self.assertEqual(self.snapshot(), old)
        self.assertEqual(git_exclude.read_bytes(), old_exclude)
        self.assertFalse((self.target / '.codex').exists())

    def test_public_setup_runs_versioned_configuration_folder_migration(self):
        self.check_folder_migration({'setupVersion': '1.2.35'})

    def test_explicit_folder_migration_unblocks_first_setup_without_recording_a_version(self):
        self.lock.unlink()
        (self.target / 'docs/agents/domain.md').unlink()
        self.check_folder_migration({})
        self.assertIn('Matt repository setup is incomplete', self.upgrade(expected=2))
        self.assertFalse(self.lock.exists())

    def check_folder_migration(self, baseline):
        from project_config import project_configuration as configuration

        binding = {'mode': 'repository', 'repository': 'review/config',
                   'branch': 'main', 'entryDirectory': 'app'}
        self.config.write_text(json.dumps({**baseline, 'maintenance': binding}),
                               encoding='utf-8')
        entry = self.target.parent / 'backup'
        stored = entry / 'files/.cursor/cli.json'
        selected = self.target / '.cursor/cli.json'
        for path in (stored, selected):
            path.parent.mkdir(parents=True)
            path.write_text('{}\n', encoding='utf-8')
        (entry / 'manifest.json').write_text(json.dumps({
            'files': ['.cursor/cli.json'], 'directories': [],
        }), encoding='utf-8')
        with mock.patch.object(configuration, 'entry_root', return_value=entry):
            preview = self.upgrade('--migration-version', '1.3.0')
            self.assertEqual(preview['scope'], {'files': [], 'directories': ['.cursor']})
            self.assertEqual(preview['status'], 'preview')
            result = self.upgrade('--migration-version', '1.3.0',
                                  '--accept-migration-plan', preview['fingerprint'])
            self.assertEqual(result['status'], 'migrated')
            self.assertEqual(configuration.inspect(self.target)['changes'], [])
        self.assertEqual(json.loads(self.config.read_bytes()), {**baseline, 'maintenance': binding})

    def test_repository_mode_uses_bound_source_and_records_final_agreement(self):
        from project_config import repository

        configuration = workflow.project_configuration
        home = self.target.parent / 'personal-storage'
        with mock.patch.dict(os.environ, project_config_environment(home)):
            binding = {
                'mode': 'repository', 'repository': 'review/config',
                'branch': 'main', 'entryDirectory': 'projects/app',
            }
            self.config.write_text(json.dumps({
                'setupVersion': '1.2.32', 'maintenance': binding,
            }), encoding='utf-8')
            checkout = repository._checkout_path('review/config', 'main')
            checkout.mkdir(parents=True)
            fixtures.run_git(checkout, 'init', '--quiet')
            fixtures.run_git(checkout, 'checkout', '--quiet', '-b', 'main')
            fixtures.run_git(checkout, 'remote', 'add', 'origin', 'https://github.com/review/config.git')
            (checkout / '.git/smartkit-project-config.json').write_text(
                json.dumps({'repository': 'review/config', 'branch': 'main'}), encoding='utf-8',
            )
            entry = checkout / 'projects/app'
            entry.mkdir(parents=True)
            configuration.initialize_entry(self.target, entry, ['.agents'])
            configuration.apply(self.target)

            preview = self.upgrade()
            self.assertEqual(Path(preview['authoring_root']), entry / 'files')
            backed_up_rule = entry / 'files' / self.rule.relative_to(self.target)
            backed_up_rule.write_bytes(b'# Updated at the bound source\n')
            changes = configuration.inspect(self.target)
            configuration.apply(self.target, accept_existing=changes['fingerprint'])
            self.upgrade('--finish', preview['fingerprint'])

            self.assertEqual(self.rule.read_bytes(), backed_up_rule.read_bytes())
            self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], self.version)
            self.assertEqual((entry / 'files/.agents/config.json').read_bytes(), self.config.read_bytes())
            report = configuration.inspect(self.target)
            self.assertEqual(report['changes'], [])
            receipt = json.loads((self.target / '.agents/project-config-sync.json').read_bytes())
            self.assertEqual(receipt['sourceFingerprint'], report['source_fingerprint'])

    def test_blank_primary_entries_leave_previous_version_for_retry(self):
        preview = self.upgrade()
        skill = next(item.target for item in self.contracts if item.target.name == 'SKILL.md')
        for primary, content in ((self.rule, b''), (self.target / skill, b'  \n\t'),
                                 (self.rule.with_suffix('.zh-CN.md'), b'\t\n')):
            with self.subTest(primary=primary.name):
                original = primary.read_bytes()
                primary.write_bytes(content)
                self.upgrade('--finish', preview['fingerprint'], expected=2)
                self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], '1.2.32')
                self.assertEqual(primary.read_bytes(), content)
                primary.write_bytes(original)
        self.assertEqual(self.upgrade('--finish', preview['fingerprint'])['setup_version'], self.version)

    def test_config_drift_after_preview_keeps_new_content_and_previous_version(self):
        preview = self.upgrade()
        config = json.loads(self.config.read_bytes())
        config['ruleEntry'] = 'AGENTS.local.md'
        self.config.write_text(json.dumps(config), encoding='utf-8')
        before = self.snapshot()
        self.upgrade('--finish', preview['fingerprint'], expected=2)
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
