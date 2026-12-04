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
            'maintenance': {'mode': 'repository', 'repository': 'test/config', 'branch': 'main', 'entry': 'app'},
        }), encoding='utf-8')
        self.catalog = workflow.load_catalog(setup_fixtures.REPO_ROOT)
        contracts = []
        for item in current_contracts(setup_fixtures.REPO_ROOT, self.catalog):
            path = self.target / item.target
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'# Existing {item.id}\n', encoding='utf-8')
            contracts.append(replace(item, outputs=(item.target,)))
        (self.target / '.agents/smartkit.lock.json').write_bytes(
            serialize_ownership(OwnershipState((), (), tuple(contracts), project_sync=True))
        )
        for patcher in (
            mock.patch.object(project_configuration, 'entry_root', return_value=self.entry),
            mock.patch.object(workflow, '_verify_codegraph', return_value={'ready': True}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.rule = Path('.agents/rules/constraints.md')
        self.source_rule = self.entry / 'files' / self.rule
        self.receipt = self.target / '.agents/project-config-sync.json'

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
        self.initialize_backup()
        fingerprint = self.upgrade()['fingerprint']
        revised = b'# Revised project rules\n'
        self.source_rule.write_bytes(revised)
        report = project_configuration.inspect(self.target)
        project_configuration.apply(self.target, accept_existing=report['fingerprint'])
        self.assertEqual(json.loads(self.config.read_bytes())['setupVersion'], '1.2.32')

        self.assertEqual(self.upgrade('--finish', fingerprint)['check'], 'clean')

        self.assertEqual((self.target / self.rule).read_bytes(), revised)
        self.assertEqual(self.source_rule.read_bytes(), revised)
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
