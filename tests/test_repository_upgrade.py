from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from unittest import mock

import test_setup_workflow as setup_fixtures
from agents_setup.generation import current_contracts
from project_config import project_configuration
from project_config.ownership import serialize_ownership
from project_state.ownership import OwnershipState
import workflow


class RepositoryUpgradeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / 'project'
        self.entry = Path(temp.name) / 'backup/projects/app'
        self.entry.mkdir(parents=True)
        self.target.mkdir()
        setup_fixtures.run_git(self.target, 'init', '--quiet')
        setup_fixtures.SetupWorkflowTest.write_matt_context(self.target)
        self.config = self.target / '.agents/config.json'
        self.config.parent.mkdir()
        self.config.write_text(json.dumps({
            'setupVersion': '1.2.32',
            'maintenance': {'mode': 'repository', 'repository': 'test/config', 'branch': 'main', 'entry': 'app', 'entryDirectory': 'projects/app'},
        }), encoding='utf-8')
        self.catalog = workflow.load_catalog(setup_fixtures.REPO_ROOT)
        contracts = []
        for item in current_contracts(setup_fixtures.REPO_ROOT, self.catalog):
            path = self.target / item.target
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'# Existing {item.id}\n', encoding='utf-8')
            path.with_suffix('.zh-CN.md').write_text('# 项目文档\n', encoding='utf-8')
            contracts.append(replace(item, outputs=(item.target, item.target.with_suffix('.zh-CN.md'))))
        self.contracts = tuple(contracts)
        self.write_contracts(self.contracts)
        for patcher in (
            mock.patch.object(project_configuration, 'entry_root', return_value=self.entry),
            mock.patch.object(workflow, '_verify_codegraph', return_value={'ready': True}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.rule = Path('.agents/rules/constraints.md')
        self.source_rule = self.entry / 'files' / self.rule
        self.receipt = self.target / '.agents/project-config-sync.json'

    def write_contracts(self, contracts):
        (self.target / '.agents/smartkit.lock.json').write_bytes(
            serialize_ownership(OwnershipState((), (), contracts, project_sync=True))
        )

    def initialize_backup(self, paths=()):
        project_configuration.initialize_entry(self.target, self.entry, paths)
        project_configuration.apply(self.target, automatic=True)

    def upgrade(self, *args, expected=0):
        output, diagnostic = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(diagnostic):
            status = workflow.main(['upgrade', '--target', str(self.target), *args])
        self.assertEqual(status, expected, diagnostic.getvalue())
        return json.loads(output.getvalue()) if status == 0 else diagnostic.getvalue()

    def test_accepted_source_edit_finishes_with_matching_config_and_receipt(self):
        self.check_accepted_legacy_upgrade(explicit_files=False)

    def test_explicit_english_file_selection_can_add_accepted_mirrors_after_preview(self):
        self.check_accepted_legacy_upgrade(explicit_files=True)

    def check_accepted_legacy_upgrade(self, *, explicit_files):
        self.write_contracts(tuple(replace(item, outputs=(item.target,)) for item in self.contracts))
        for item in self.contracts:
            (self.target / item.target.with_suffix('.zh-CN.md')).unlink()
        selected = ['.agents/config.json', *(item.target.as_posix() for item in self.contracts)]
        self.initialize_backup(selected if explicit_files else ())
        preview = self.upgrade()
        revised = b'# Revised project rules\n'
        self.source_rule.write_bytes(revised)
        revised_mirror = '# 修订后的项目规则\n'.encode()
        for request in preview['generation_requests']:
            (self.entry / 'files' / request['mirror']).write_bytes(revised_mirror)
        if explicit_files:
            path = self.entry / 'manifest.json'
            scope = json.loads(path.read_bytes())
            self.assertEqual(set(scope['files']), set(selected))
            self.assertEqual(scope['directories'], [])
            scope['files'].extend(request['mirror'] for request in preview['generation_requests'])
            path.write_text(json.dumps(scope), encoding='utf-8')
        report = project_configuration.inspect(self.target)
        project_configuration.apply(self.target, accept_existing=report['fingerprint'])
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], '1.2.32')

        self.assertEqual(self.upgrade('--finish', preview['fingerprint'])['check'], 'clean')

        self.assertEqual((self.target / self.rule).read_bytes(), revised)
        self.assertEqual(self.source_rule.read_bytes(), revised)
        self.assertEqual((self.target / self.rule).with_suffix('.zh-CN.md').read_bytes(), revised_mirror)
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], self.catalog.plugin_version)
        self.assertEqual(self.config.read_bytes(), (self.entry / 'files/.agents/config.json').read_bytes())
        scope, files = project_configuration.backup.read_backup(self.entry)
        receipt = json.loads(self.receipt.read_bytes())
        self.assertEqual(receipt['sourceFingerprint'], project_configuration.backup.fingerprint(scope, files))
        self.assertTrue(receipt['automatic'])
        self.assertEqual(project_configuration.inspect(self.target)['changes'], [])

    def test_unreconciled_source_edit_preserves_both_sides_and_previous_version(self):
        self.initialize_backup()
        fingerprint = self.upgrade()['fingerprint']
        old_config = self.config.read_bytes()
        old_rule = (self.target / self.rule).read_bytes()
        old_receipt = self.receipt.read_bytes()
        self.source_rule.write_bytes(b'# Unreviewed source edit\n')

        self.upgrade('--finish', fingerprint, expected=2)

        self.assertEqual(self.config.read_bytes(), old_config)
        self.assertEqual((self.entry / 'files/.agents/config.json').read_bytes(), old_config)
        self.assertEqual((self.target / self.rule).read_bytes(), old_rule)
        self.assertEqual(self.source_rule.read_bytes(), b'# Unreviewed source edit\n')
        self.assertEqual(self.receipt.read_bytes(), old_receipt)

    def test_failed_version_write_keeps_agreement_and_allows_retry(self):
        self.initialize_backup()
        fingerprint = self.upgrade()['fingerprint']
        apply_plan = project_configuration.apply_plan

        def reject_final_backup(root, plan, *, postcondition=None):
            if root == self.entry and any(
                str(change.path) == 'files/.agents/config.json' and change.content is not None
                and json.loads(change.content)['setupVersion'] == self.catalog.plugin_version
                for change in plan.changes
            ):
                raise workflow.TransactionError(OSError('backup unavailable during final version write'))
            return apply_plan(root, plan, postcondition=postcondition)

        with mock.patch.object(project_configuration, 'apply_plan', side_effect=reject_final_backup):
            diagnostic = self.upgrade('--finish', fingerprint, expected=2)
        self.assertIn('backup unavailable during final version write', diagnostic)
        for path in (self.config, self.entry / 'files/.agents/config.json'):
            self.assertEqual(json.loads(path.read_bytes())['setupVersion'], '1.2.32')
        self.assertEqual(project_configuration.inspect(self.target)['changes'], [])

        retry = self.upgrade()['fingerprint']
        self.assertEqual(self.upgrade('--finish', retry)['setup_version'], self.catalog.plugin_version)
        self.assertEqual(self.config.read_bytes(), (self.entry / 'files/.agents/config.json').read_bytes())

    def test_unselected_backup_output_with_different_bytes_is_preserved(self):
        self.initialize_backup(['.agents/config.json'])
        preview = self.upgrade()
        original_rule = (self.target / self.rule).read_bytes()
        authored_rule = b'# Source work pending inclusion in the backup\n'
        self.source_rule.parent.mkdir(parents=True)
        self.source_rule.write_bytes(authored_rule)

        self.upgrade('--finish', preview['fingerprint'], expected=2)

        self.assertEqual(self.source_rule.read_bytes(), authored_rule)
        self.assertEqual((self.target / self.rule).read_bytes(), original_rule)
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], '1.2.32')

    def test_recorded_target_mirror_cannot_claim_an_unselected_backup_draft(self):
        self.initialize_backup(['.agents/config.json', *(item.target.as_posix() for item in self.contracts)])
        draft = self.source_rule.with_suffix('.zh-CN.md')
        independent = b'# Independent backup translation draft\n'
        draft.write_bytes(independent)
        target_mirror = (self.target / self.rule).with_suffix('.zh-CN.md')
        target_bytes = target_mirror.read_bytes()
        scope = (self.entry / 'manifest.json').read_bytes()

        diagnostic = self.upgrade(expected=2)

        self.assertIn('unowned backup file', diagnostic)
        self.assertIn(draft.name, diagnostic)
        self.assertEqual(draft.read_bytes(), independent)
        self.assertEqual(target_mirror.read_bytes(), target_bytes)
        self.assertEqual((self.entry / 'manifest.json').read_bytes(), scope)

    def test_initialization_preserves_an_identical_unselected_backup_mirror(self):
        from test_setup_cli import SetupCliTest
        import setup_project_agents

        (self.target / '.agents/smartkit.lock.json').unlink()
        config = json.loads(self.config.read_bytes())
        del config['setupVersion']
        self.config.write_text(json.dumps(config), encoding='utf-8')
        for item in self.contracts:
            for output in item.outputs:
                (self.target / output).unlink()
        self.initialize_backup(['.agents/config.json'])
        mirror = self.rule.with_suffix('.zh-CN.md')
        source_mirror = self.entry / 'files' / mirror
        source_mirror.parent.mkdir(parents=True)
        content = f'# generated {mirror.name}\n'.encode()
        source_mirror.write_bytes(content)
        initial_scope = (self.entry / 'manifest.json').read_bytes()
        helper = SetupCliTest()
        session = helper.private_session(self.target.parent)
        with redirect_stdout(StringIO()):
            self.assertEqual(helper.prepare(self.target, session), 0)
            helper.write_generated_outputs(session)
            with redirect_stderr(StringIO()) as error:
                status = setup_project_agents.main(['finish', '--target', str(self.target),
                    '--session', str(session), *helper.source_args()])
        self.assertEqual(status, 2, error.getvalue())
        self.assertIn(mirror.as_posix(), error.getvalue())
        self.assertEqual(source_mirror.read_bytes(), content)
        self.assertEqual((self.entry / 'manifest.json').read_bytes(), initial_scope)
        self.assertFalse((self.target / mirror).exists())
