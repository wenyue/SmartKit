from __future__ import annotations

import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
sys.path.insert(0, str(ROOT / 'skills/maintain-project-config/scripts'))
sys.path.insert(0, str(ROOT / 'skills/setup-project-agents/scripts'))


class ProjectConfigurationTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue((ROOT / 'skills/maintain-project-config/scripts/project_config/project_configuration.py').is_file(),
                        'project configuration projection is not implemented')
        self.module = importlib.import_module('project_config.project_configuration')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = self.root / 'target'
        self.entry = self.root / 'entry'
        self.target.mkdir()
        self.entry.mkdir()
        self.binding = {'mode': 'repository', 'repository': 'user/config', 'branch': 'main', 'entryDirectory': 'projects/app'}
        self.write(self.target, '.agents/config.json', json.dumps({'maintenance': self.binding, 'setupVersion': '1.2.21'}))
        self.resolve = mock.patch.object(self.module, 'entry_root', return_value=self.entry)
        self.resolve.start()
        self.addCleanup(self.resolve.stop)

    @staticmethod
    def write(root, path, value):
        destination = root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(value, encoding='utf-8')

    def initialize(self):
        self.write(self.target, '.agents/rules/personal.md', '# Personal\n')
        self.module.initialize_entry(self.target, self.entry, ['.agents'])
        self.module.apply(self.target)

    def apply_reviewed(self):
        report = self.module.inspect(self.target)
        return self.module.apply(self.target, accept_existing=report['fingerprint'])

    def test_import_and_apply_preserve_local_records_and_unselected_files(self):
        self.initialize()
        self.write(self.entry, 'files/.agents/rules/personal.md', '# Changed\n')
        self.write(self.target, 'notes.txt', 'keep')
        self.apply_reviewed()
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Changed\n')
        config = json.loads((self.target / '.agents/config.json').read_text())
        self.assertEqual(config['setupVersion'], '1.2.21')
        self.assertEqual(config['maintenance'], self.binding)
        self.assertEqual((self.target / 'notes.txt').read_text(), 'keep')
        self.assertFalse((self.entry / 'config.json').exists())

    def test_established_backup_requires_review_before_replacing_target_edits(self):
        self.initialize()
        self.write(self.target, '.agents/rules/personal.md', '# Local edit\n')
        self.write(self.entry, 'files/.agents/rules/personal.md', '# Remote edit\n')
        report = self.module.inspect(self.target)
        self.assertEqual(report['conflicts'], ['.agents/rules/personal.md'])
        self.assertIn('-# Local edit', report['diffs']['.agents/rules/personal.md'])
        self.assertIn('+# Remote edit', report['diffs']['.agents/rules/personal.md'])
        before = {path: path.read_bytes() for root in (self.target, self.entry)
                  for path in root.rglob('*') if path.is_file()}
        with self.assertRaisesRegex(ValueError, 'configuration conflict'):
            self.module.apply(self.target)
        self.assertEqual({path: path.read_bytes() for root in (self.target, self.entry)
                          for path in root.rglob('*') if path.is_file()}, before)
        self.module.apply(self.target, accept_existing=report['fingerprint'])
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Remote edit\n')

    def test_adoption_backs_up_explicitly_selected_local_content(self):
        self.initialize()
        self.write(self.target, '.agents/rules/personal.md', '# Accepted local\n')
        self.module.adopt(self.target, ['.agents/rules/personal.md'])
        self.assertEqual((self.entry / 'files/.agents/rules/personal.md').read_text(), '# Accepted local\n')
        self.module.apply(self.target)
        self.write(self.entry, 'files/.agents/rules/personal.md', '# New remote\n')
        self.write(self.target, '.agents/rules/personal.md', '# Different local\n')
        self.module.adopt(self.target, ['.agents/rules/personal.md'])
        self.assertEqual((self.entry / 'files/.agents/rules/personal.md').read_text(), '# Different local\n')
        with self.assertRaisesRegex(ValueError, 'requires explicit'):
            self.module.adopt(self.target, [])

    def test_adoption_checks_proposed_scope_before_writing_and_skips_check_on_preview(self):
        self.initialize()
        self.write(self.target, '.cursor/a', 'local')
        before = self.module.inspect(self.target)
        verify_scope = mock.Mock(side_effect=ValueError('scope conflict'))
        plan = self.module.adopt(self.target, ['.cursor'], preview=True, verify_scope=verify_scope)
        verify_scope.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'scope conflict'):
            self.module.adopt(self.target, ['.cursor'], accept_plan=plan['plan_fingerprint'], verify_scope=verify_scope)
        verify_scope.assert_called_once_with({'files': [], 'directories': ['.agents', '.cursor']})
        self.assertEqual(self.module.inspect(self.target), before)
        self.assertFalse((self.entry / 'files/.cursor').exists())

    def test_unmodified_recorded_deletion_is_applied(self):
        self.initialize()
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[]}')
        self.apply_reviewed()
        self.assertFalse((self.target / '.agents/rules/personal.md').exists())

    def test_backup_retirement_does_not_consult_setup_ownership(self):
        import hashlib
        from pathlib import PurePosixPath
        from project_state.ownership import OwnedAsset, OwnershipState
        from project_config.ownership import serialize_ownership
        self.initialize()
        relative = PurePosixPath('.agents/rules/personal.md')
        content = (self.target / relative).read_bytes()
        state = OwnershipState((), (OwnedAsset('file', 'rule', relative, hashlib.sha256(content).hexdigest()),))
        (self.target / '.agents/smartkit.lock.json').write_bytes(serialize_ownership(state))
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[]}')
        lock_before = (self.target / '.agents/smartkit.lock.json').read_bytes()
        self.apply_reviewed()
        self.assertFalse((self.target / relative).exists())
        self.assertEqual((self.target / '.agents/smartkit.lock.json').read_bytes(), lock_before)

    def test_configuration_is_backed_up_and_restored_as_a_complete_file(self):
        self.write(self.target, '.agents/config.json', json.dumps({'maintenance': self.binding, 'setupVersion': '1.2.21', 'mcp': []}))
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        self.write(self.entry, 'files/.agents/config.json', json.dumps({'maintenance': self.binding, 'replacement': True}))
        self.apply_reviewed()
        config = json.loads((self.target / '.agents/config.json').read_text())
        self.assertNotIn('mcp', config)
        self.assertIn('maintenance', config)
        self.assertNotIn('setupVersion', config)
        self.assertTrue(config['replacement'])

    def test_equivalent_git_addresses_restore_original_bytes_and_keep_receipt_valid(self):
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        source = (self.entry / 'files/.agents/config.json').read_bytes()
        alias = {**self.binding, 'repository': 'https://github.com/user/config.git'}
        self.write(self.target, '.agents/config.json', json.dumps({'maintenance': alias}))
        (self.target / '.agents/project-config-sync.json').unlink()
        report = self.module.inspect(self.target)
        self.module.apply(self.target, accept_existing=report['fingerprint'])
        self.assertEqual((self.target / '.agents/config.json').read_bytes(), source)
        self.assertEqual(self.module.inspect(self.target)['changes'], [])

    def test_agents_generated_section_is_part_of_the_complete_backup(self):
        self.write(self.target, 'AGENTS.md', '# Instructions\n\n## Project rules\n\nOld index\n\n## Personal\n\nUser rules\n')
        self.module.initialize_entry(self.target, self.entry, ['AGENTS.md'])
        self.module.apply(self.target)
        self.write(self.entry, 'files/AGENTS.md', '# Instructions\n\n## Personal\n\nUpdated personal rules\n')
        self.apply_reviewed()
        text = (self.target / 'AGENTS.md').read_text()
        self.assertEqual(text, '# Instructions\n\n## Personal\n\nUpdated personal rules\n')

    def test_initial_collision_requires_matching_review_token(self):
        self.initialize()
        (self.target / '.agents/project-config-sync.json').unlink()
        self.write(self.target, '.agents/rules/personal.md', '# Existing independent\n')
        observation = self.module.inspect(self.target)
        self.assertTrue(observation['conflicts'])
        with self.assertRaisesRegex(ValueError, 'conflict'):
            self.module.apply(self.target)
        with self.assertRaises(ValueError):
            self.module.apply(self.target, accept_existing='stale')
        self.module.apply(self.target, accept_existing=observation['fingerprint'])
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')

    def test_every_difference_requires_acceptance_with_or_without_automatic_sync(self):
        for automatic in (False, True):
            for change in ('source-edit', 'source-add-empty', 'source-delete', 'target-edit',
                           'target-add-empty', 'target-delete', 'both-edit', 'binary-edit'):
                with self.subTest(automatic=automatic, change=change):
                    root = self.root / f'{automatic}-{change}'
                    self.target, self.entry = root / 'target', root / 'entry'
                    self.target.mkdir(parents=True)
                    self.entry.mkdir()
                    self.resolve.stop()
                    self.resolve = mock.patch.object(self.module, 'entry_root', return_value=self.entry)
                    self.resolve.start()
                    self.addCleanup(self.resolve.stop)
                    self.write(self.target, '.agents/config.json', json.dumps({'maintenance': self.binding}))
                    self.write(self.target, '.agents/rules/personal.md', '# Original\n')
                    self.module.initialize_entry(self.target, self.entry, ['.agents'])
                    self.module.apply(self.target, automatic=automatic)
                    source_path = self.entry / 'files/.agents/rules/personal.md'
                    target_path = self.target / '.agents/rules/personal.md'
                    if change in ('source-edit', 'both-edit'):
                        source_path.write_text('# Source\n')
                    if change in ('target-edit', 'both-edit'):
                        target_path.write_text('# Local\n')
                    if change == 'source-add-empty':
                        self.write(self.entry, 'files/.agents/rules/new.md', '')
                    if change == 'target-add-empty':
                        self.write(self.target, '.agents/rules/new.md', '')
                    if change == 'source-delete':
                        source_path.unlink()
                    if change == 'target-delete':
                        target_path.unlink()
                    if change == 'binary-edit':
                        target_path.write_bytes(b'\x00\xff')
                    self.write(self.target, 'outside.txt', 'preserve')
                    report = self.module.inspect(self.target)
                    self.assertTrue(report['changes'])
                    self.assertEqual(report['conflicts'], report['changes'])
                    self.assertEqual(report['local_updates_only'], change in (
                        'target-edit', 'target-add-empty', 'target-delete', 'binary-edit'))
                    self.assertTrue(all(report['diffs'].values()))
                    before = {path: (path.read_bytes(), path.stat().st_mtime_ns)
                              for directory in (self.target, self.entry)
                              for path in directory.rglob('*') if path.is_file()}
                    with self.assertRaisesRegex(ValueError, 'configuration conflict'):
                        self.module.apply(self.target)
                    self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns)
                                      for directory in (self.target, self.entry)
                                      for path in directory.rglob('*') if path.is_file()}, before)
                    self.module.apply(self.target, accept_existing=report['fingerprint'])
                    self.assertEqual(self.module.inspect(self.target)['changes'], [])
                    self.assertEqual((self.target / 'outside.txt').read_text(), 'preserve')

    def test_reviewed_fingerprint_expires_when_either_side_changes(self):
        self.initialize()
        receipt = self.target / '.agents/project-config-sync.json'
        previous = receipt.read_bytes()
        for root, relative in ((self.entry, 'files/.agents/rules/personal.md'),
                               (self.target, '.agents/rules/personal.md')):
            report = self.module.inspect(self.target)
            self.write(root, relative, '# Changed after inspection\n')
            with self.assertRaisesRegex(ValueError, 'reviewed configuration fingerprint changed'):
                self.module.apply(self.target, accept_existing=report['fingerprint'])
            self.assertEqual(receipt.read_bytes(), previous)
            self.write(root, relative, '# Personal\n')

    def test_guarded_adoption_preserves_newer_local_files_and_updates_receipt(self):
        relative = '.agents/rules/personal.md'
        self.write(self.target, relative, '# Original\n')
        self.module.initialize_entry(self.target, self.entry, ['.agents'])
        self.module.apply(self.target, automatic=True)
        receipt = self.target / '.agents/project-config-sync.json'
        previous = receipt.read_bytes()
        self.write(self.target, relative, '# Local change\n')
        added = '.agents/rules/added.md'
        self.write(self.target, added, '# Local addition\n')
        report = self.module.inspect(self.target)
        self.assertTrue(report['local_updates_only'])
        self.assertEqual(report['changes'], [added, relative])
        self.assertEqual(self.module.reconcile(self.target)['status'], 'needs-choice')
        self.assertEqual((self.entry / 'files' / relative).read_text(), '# Original\n')
        with self.assertRaisesRegex(ValueError, 'requires exact differing files'):
            self.module.adopt(self.target, ['.agents/rules'], accept_existing=report['fingerprint'])
        for root, path, text in ((self.target, relative, '# Local change\n'),
                                 (self.entry, 'files/' + relative, '# Original\n')):
            self.write(root, path, '# Edited since inspection\n')
            with self.assertRaisesRegex(ValueError, 'reviewed configuration fingerprint changed'):
                self.module.adopt(self.target, report['changes'], accept_existing=report['fingerprint'])
            self.assertEqual(receipt.read_bytes(), previous)
            self.write(root, path, text)
        build_plan = self.module.build_plan

        def edit_after_planning(*args, **kwargs):
            plan = build_plan(*args, **kwargs)
            self.write(self.target, relative, '# Concurrent local edit\n')
            return plan

        with mock.patch.object(self.module, 'build_plan', side_effect=edit_after_planning):
            with self.assertRaisesRegex(ValueError, 'configuration changed during backup planning'):
                self.module.adopt(self.target, report['changes'], accept_existing=report['fingerprint'])
        self.assertEqual((self.entry / 'files' / relative).read_text(), '# Original\n')
        self.write(self.target, relative, '# Local change\n')
        self.write(self.entry, 'files/' + relative, '# Independent backup change\n')
        self.assertEqual(self.module.reconcile(self.target, adopt_local=True)['status'], 'needs-choice')
        self.assertEqual((self.entry / 'files' / relative).read_text(), '# Independent backup change\n')
        self.write(self.entry, 'files/' + relative, '# Original\n')
        plan = self.module.reconcile(self.target, adopt_local=True)
        self.assertEqual(plan['status'], 'planned')
        self.assertFalse((self.entry / 'files' / added).exists())
        self.write(self.target, added, '# Changed after review\n')
        with self.assertRaisesRegex(ValueError, 'reviewed adoption plan changed'):
            self.module.reconcile(self.target, adopt_local=True, accept_plan=plan['plan_fingerprint'])
        self.write(self.target, added, '# Local addition\n')
        adopted = self.module.reconcile(self.target, adopt_local=True, accept_plan=plan['plan_fingerprint'])
        self.assertEqual(adopted['status'], 'adopted')
        self.assertEqual(set(adopted['source_changes']), {'projects/app/files/' + added, 'projects/app/files/' + relative})
        self.assertEqual(receipt.read_bytes(), previous)
        self.assertEqual(self.module.reconcile(self.target)['status'], 'in-sync')
        self.module.apply(self.target)
        self.assertEqual((self.entry / 'files' / relative).read_text(), '# Local change\n')
        self.assertEqual((self.entry / 'files' / added).read_text(), '# Local addition\n')
        self.assertTrue(json.loads(receipt.read_bytes())['automatic'])
        self.assertNotEqual(receipt.read_bytes(), previous)

    def test_reconcile_distinguishes_source_updates_from_local_changes_without_writes(self):
        cases = {
            'equal': 'in-sync',
            'source-edit': 'source-updated',
            'source-add': 'source-updated',
            'source-delete': 'source-updated',
            'local-edit': 'needs-choice',
            'local-add': 'needs-choice',
            'local-delete': 'needs-choice',
            'both-edit': 'needs-choice',
            'source-includes-local': 'needs-choice',
            'new-scope-conflict': 'needs-choice',
            'retired-scope-local-add': 'needs-choice',
        }
        relative = '.agents/rules/personal.md'
        for change, expected in cases.items():
            target, entry = self.root / change / 'target', self.root / change / 'entry'
            entry.mkdir(parents=True)
            with self.subTest(change=change), mock.patch.object(self.module, 'entry_root', return_value=entry):
                self.write(target, '.agents/config.json', json.dumps({'maintenance': self.binding}))
                self.write(target, relative, '# Original\n')
                self.module.initialize_entry(target, entry, ['.agents'])
                self.module.apply(target, automatic=True)
                if change in ('source-edit', 'both-edit'):
                    self.write(entry, 'files/' + relative, '# Repository update\n')
                if change in ('local-edit', 'both-edit'):
                    self.write(target, relative, '# Local update\n')
                if change in ('source-add', 'source-includes-local'):
                    self.write(entry, 'files/.agents/rules/added.md', '')
                if change in ('local-add', 'source-includes-local', 'retired-scope-local-add'):
                    self.write(target, '.agents/rules/added.md', '# Local addition\n')
                if change == 'source-includes-local':
                    self.write(entry, 'files/.agents/rules/added.md', '# Local addition\n')
                    self.write(entry, 'files/.agents/rules/another.md', '# Repository addition\n')
                if change == 'source-delete':
                    (entry / 'files' / relative).unlink()
                if change == 'local-delete':
                    (target / relative).unlink()
                if change == 'new-scope-conflict':
                    self.write(target, '.cursor/mcp.json', '{"local":true}\n')
                    self.write(entry, 'files/.cursor/mcp.json', '{"repository":true}\n')
                    self.write(entry, 'manifest.json', json.dumps({
                        'files': [], 'directories': ['.agents', '.cursor']}))
                if change == 'retired-scope-local-add':
                    self.write(entry, 'manifest.json', json.dumps({'files': [], 'directories': []}))
                before = {path: (path.read_bytes(), path.stat().st_mtime_ns)
                          for root in (target, entry) for path in root.rglob('*') if path.is_file()}
                report = self.module.reconcile(target)
                self.assertEqual(report['status'], expected)
                self.assertEqual(report['local_updates_only'], change.startswith('local-'))
                self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns)
                                  for root in (target, entry) for path in root.rglob('*') if path.is_file()}, before)
                if expected == 'source-updated':
                    self.module.apply(target, accept_existing=report['fingerprint'])
                    self.assertEqual(self.module.reconcile(target)['status'], 'in-sync')

    def test_retired_scope_includes_local_additions_in_review_and_adoption(self):
        added = '.agents/rules/added.md'
        original = '.agents/rules/original.md'
        for populated in (False, True):
            target, entry = self.root / str(populated) / 'target', self.root / str(populated) / 'entry'
            entry.mkdir(parents=True)
            with self.subTest(populated=populated), mock.patch.object(self.module, 'entry_root', return_value=entry):
                self.write(target, '.agents/config.json', json.dumps({'maintenance': self.binding}))
                (target / '.agents/rules').mkdir()
                if populated:
                    self.write(target, original, '# Original\n')
                self.module.initialize_entry(target, entry, ['.agents'])
                self.module.apply(target)
                receipt = (target / self.module.STATE).read_bytes()
                self.write(target, added, '# Local addition\n')
                self.write(entry, 'manifest.json', json.dumps({'files': [], 'directories': []}))
                report = self.module.reconcile(target, adopt_local=True)
                self.assertEqual(report['status'], 'needs-choice')
                self.assertEqual(set(report['changes']), {added, original} if populated else {added})
                self.assertIn('# Local addition', report['diffs'][added])
                self.assertEqual((target / self.module.STATE).read_bytes(), receipt)
                with self.assertRaisesRegex(ValueError, 'configuration conflict'):
                    self.module.apply(target)
                self.module.adopt(target, report['changes'], accept_existing=report['fingerprint'])
                self.module.apply(target)
                self.assertEqual((entry / 'files' / added).read_text(), '# Local addition\n')
                self.assertEqual(self.module.reconcile(target)['status'], 'in-sync')

    def test_guarded_adoption_requires_complete_review_of_retired_directory(self):
        selected = '.cursor/a'
        sibling = '.cursor/b'
        self.write(self.target, selected, 'local')
        self.module.initialize_entry(self.target, self.entry, ['.cursor'])
        self.module.apply(self.target)
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[]}')
        self.write(self.target, sibling, 'local addition')
        report = self.module.inspect(self.target)
        self.assertEqual(report['changes'], [selected, sibling])
        with self.assertRaisesRegex(ValueError, 'complete directory'):
            self.module.adopt(self.target, [selected], accept_existing=report['fingerprint'])
        self.assertFalse((self.entry / 'files' / sibling).exists())
        self.assertEqual(self.module.inspect(self.target), report)
        self.module.adopt(self.target, report['changes'], accept_existing=report['fingerprint'])
        self.assertEqual(self.module.inspect(self.target)['changes'], [])
        self.assertEqual((self.entry / 'files' / sibling).read_text(), 'local addition')

    def test_guarded_adoption_of_retired_directory_ignores_kept_settings_on_both_sides(self):
        self.write(self.target, '.cursor/mcp.json', '{}')
        self.write(self.target, '.cursor/cli.json', 'source')
        self.module.initialize_entry(self.target, self.entry, ['.cursor'])
        self.module.apply(self.target, host_settings='keep')
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[]}')
        self.write(self.target, '.cursor/cli.json', 'local')
        report = self.module.inspect(self.target)
        self.assertEqual(report['changes'], ['.cursor/mcp.json'])
        self.module.adopt(self.target, report['changes'], accept_existing=report['fingerprint'])
        self.assertEqual(self.module.inspect(self.target)['changes'], [])
        self.assertEqual((self.entry / 'files/.cursor/cli.json').read_text(), 'source')
        self.assertEqual((self.target / '.cursor/cli.json').read_text(), 'local')

    def test_guarded_adoption_preserves_unreviewed_retired_destination(self):
        selected = '.cursor/a'
        self.write(self.target, selected, 'local')
        self.module.initialize_entry(self.target, self.entry, ['.cursor'])
        self.module.apply(self.target)
        for path in ('.cursor/b', selected):
            with self.subTest(path=path):
                self.write(self.entry, 'manifest.json', '{"files":[],"directories":[]}')
                report = self.module.inspect(self.target)
                destination = self.entry / 'files' / path
                self.write(self.entry, 'files/' + path, 'unreviewed')
                with self.assertRaisesRegex(ValueError, 'unreviewed'):
                    self.module.adopt(self.target, [selected], accept_existing=report['fingerprint'])
                self.assertEqual(destination.read_text(), 'unreviewed')
                self.assertEqual(self.module.inspect(self.target), report)
                destination.unlink()

    def test_guarded_adoption_respects_declared_custom_ancestor(self):
        selected = 'custom/sub/a'
        sibling = 'custom/sub/b'
        for path in (selected, sibling):
            self.write(self.target, path, 'original')
        self.module.initialize_entry(self.target, self.entry, ['custom'])
        self.module.apply(self.target)
        for path in (selected, sibling):
            self.write(self.target, path, 'local')
        report = self.module.inspect(self.target)
        self.module.adopt(self.target, [selected], accept_existing=report['fingerprint'])
        self.assertEqual((self.entry / 'files' / selected).read_text(), 'local')
        self.assertEqual((self.entry / 'files' / sibling).read_text(), 'original')
        self.assertEqual(self.module.inspect(self.target)['changes'], [sibling])
        self.assertEqual(self.module.inspect(self.target)['scope'], report['scope'])

    def test_retired_binding_outside_inspection_requires_explicit_directory_selection(self):
        self.initialize()
        binding = self.entry / 'files/.agents/config.json'
        binding.unlink()
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[]}')
        report = self.module.inspect(self.target)
        self.assertEqual(report['changes'], ['.agents/rules/personal.md'])
        with self.assertRaisesRegex(ValueError, 'unreviewed'):
            self.module.adopt(self.target, report['changes'], accept_existing=report['fingerprint'])
        self.assertFalse(binding.exists())
        self.module.adopt(self.target, ['.agents'])
        self.assertEqual(binding.read_bytes(), (self.target / '.agents/config.json').read_bytes())
        self.assertEqual(self.module.inspect(self.target)['changes'], [])

    def test_retired_scope_restoration_removes_reviewed_local_additions(self):
        (self.target / '.agents/rules').mkdir()
        self.module.initialize_entry(self.target, self.entry, ['.agents'])
        self.module.apply(self.target)
        added = '.agents/rules/added.md'
        self.write(self.target, added, '# Local addition\n')
        self.write(self.target, 'notes.txt', 'Preserve\n')
        self.write(self.entry, 'manifest.json', json.dumps({'files': [], 'directories': []}))
        report = self.module.inspect(self.target)
        self.assertEqual(report['changes'], [added])
        self.module.apply(self.target, accept_existing=report['fingerprint'])
        self.assertFalse((self.target / added).exists())
        self.assertEqual((self.target / 'notes.txt').read_text(), 'Preserve\n')
        self.assertEqual(self.module.reconcile(self.target)['status'], 'in-sync')

    def test_legacy_receipt_cannot_prove_source_only_update(self):
        self.initialize()
        path = self.target / self.module.STATE
        state = json.loads(path.read_bytes())
        state.pop('sourceManifest', None)
        path.write_text(json.dumps(state))
        previous = path.read_bytes()
        self.write(self.entry, 'files/.agents/rules/personal.md', '# Repository update\n')
        with self.assertRaisesRegex(ValueError, 'lacks sourceManifest'):
            self.module.reconcile(self.target)
        self.assertEqual(path.read_bytes(), previous)

    def test_agreement_does_not_overwrite_existing_obsolete_receipt(self):
        self.initialize()
        path = self.target / self.module.STATE
        state = json.loads(path.read_bytes())
        state.pop('sourceManifest')
        path.write_text(json.dumps(state))
        before = path.read_bytes()
        rule = self.target / '.agents/rules/personal.md'
        local = rule.read_bytes()
        with self.assertRaisesRegex(ValueError, 'lacks sourceManifest'):
            self.module.apply(self.target)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(rule.read_bytes(), local)

    def test_reuse_requires_current_receipt_even_when_local_and_source_agree(self):
        path = '.agents/rules/constraints.md'
        self.write(self.target, path, '# Initial')
        self.module.initialize_entry(self.target, self.entry, ['.agents'])
        self.assertFalse(self.module.applied_files(self.target))
        self.module.apply(self.target)
        self.assertEqual(self.module.applied_files(self.target)[path], b'# Initial')
        self.write(self.target, path, '# Next')
        self.assertFalse(self.module.applied_files(self.target))
        self.write(self.entry, 'files/' + path, '# Next')
        self.assertFalse(self.module.applied_files(self.target))
        self.module.apply(self.target)
        self.assertEqual(self.module.applied_files(self.target)[path], b'# Next')

    def test_keep_preserves_referenced_agents_until_the_local_role_is_removed(self):
        (self.root / 'work').mkdir()
        self.target = self.root / 'work' / '..' / 'target'
        config = '.codex/config.toml'
        references = ['agents/local.toml', 'agents/team/local.toml', '../team/custom.toml']
        roles = ['.codex/agents/local.toml', '.codex/agents/team/local.toml', 'team/custom.toml']
        self.write(self.target, config, '# local roles\n')
        for path in roles:
            self.write(self.target, path, 'name = "local"\n')
        self.module.initialize_entry(self.target, self.entry, ['.codex', 'team'])
        self.module.apply(self.target, host_settings='keep', automatic=True)
        receipt = self.target / '.agents/project-config-sync.json'
        before = receipt.read_bytes()
        for path in roles:
            (self.entry / 'files' / path).unlink()
        for reference in references:
            with self.subTest(reference=reference):
                self.write(self.target, config, f'[agents.review]\nconfig_file = "{reference}"\n')
                report = self.module.reconcile(self.target)
                self.assertEqual(report['status'], 'source-updated')
                with self.assertRaisesRegex(ValueError, 'still references'):
                    self.module.apply(self.target, accept_existing=report['fingerprint'])
                self.assertEqual(receipt.read_bytes(), before)
                self.assertTrue(all((self.target / role).is_file() for role in roles))
        self.write(self.target, config, '# local role removed\n')
        self.apply_reviewed()
        self.assertFalse(any((self.target / role).exists() for role in roles))

    def test_keep_protects_the_backup_role_when_saving_local_changes(self):
        config = '.codex/config.toml'
        role = '.codex/agents/local.toml'
        self.write(self.target, config, '[agents.local]\nconfig_file = "agents/local.toml"\n')
        self.write(self.target, role, 'name = "local"\n')
        self.module.initialize_entry(self.target, self.entry, ['.codex'])
        self.module.apply(self.target, host_settings='keep')
        self.write(self.target, config, '# removed locally\n')
        with self.assertRaisesRegex(ValueError, 'still references'):
            self.module.save_generated(self.target, {}, [role])
        (self.target / role).unlink()
        with self.assertRaisesRegex(ValueError, 'still references'):
            self.module.reconcile(self.target, adopt_local=True)
        self.assertTrue((self.entry / 'files' / role).is_file())

    def test_host_settings_can_stay_local_across_restore_and_save(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import maintain

        settings = ['.codex/config.toml', '.codex/rules/setup-project-agents.rules', '.cursor/cli.json']
        for name in settings:
            self.write(self.target, name, 'source only')
        self.write(self.target, '.cursor/mcp.json', '{}')
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        for name in settings:
            (self.target / name).unlink()
        self.write(self.target, settings[0], 'local only')
        self.write(self.entry, 'files/.cursor/mcp.json', '{"new":true}')

        def run(command, *args):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(maintain.main([command, '--target', str(self.target), *args]), 0)
            return json.loads(out.getvalue())

        original = run('inspect')
        keep = run('inspect', '--host-settings', 'keep')
        self.assertEqual(keep['changes'], ['.cursor/mcp.json'])
        self.assertEqual(sorted(keep['excluded_paths']), sorted(settings))
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            self.module.apply(self.target, accept_existing=keep['fingerprint'])
        run('apply', '--host-settings', 'keep', '--accept-existing', keep['fingerprint'])
        self.assertEqual((self.target / '.cursor/mcp.json').read_text(), '{"new":true}')
        self.assertEqual((self.target / settings[0]).read_text(), 'local only')
        self.assertFalse(any((self.target / p).exists() for p in settings[1:]))
        receipt = json.loads((self.target / '.agents/project-config-sync.json').read_bytes())
        self.assertTrue(set(settings).isdisjoint(receipt['appliedPaths']))
        self.assertEqual(run('reconcile')['status'], 'in-sync')
        self.assertTrue(run('apply')['skipped'])
        self.assertNotEqual(keep['fingerprint'], original['fingerprint'])
        self.write(self.target, '.cursor/mcp.json', '{}')
        run('adopt', '--all')
        run('apply')
        run('adopt', '--file', '.codex')
        for name in settings:
            self.assertEqual((self.entry / 'files' / name).read_text(), 'source only')
        with self.assertRaisesRegex(ValueError, 'host settings'):
            self.module.adopt(self.target, [settings[0]])
        sync = run('inspect', '--host-settings', 'sync')
        self.assertEqual(sorted(sync['changes']), sorted(settings))
        run('apply', '--host-settings', 'sync', '--accept-existing', sync['fingerprint'])
        self.assertEqual((self.target / settings[0]).read_text(), 'source only')
        self.assertEqual(run('inspect')['changes'], [])

    def test_public_apply_refuses_differences_without_writes_and_accepts_reviewed_state(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from project_config import project_configuration_cli as cli
        import maintain
        import workflow
        self.initialize()
        self.write(self.target, '.agents/rules/personal.md', '# Keep local\n')
        receipt = self.target / '.agents/project-config-sync.json'
        previous = receipt.read_bytes()
        for run, prefix in ((maintain.main, []), (workflow.main, ['project-config'])):
            with self.subTest(prefix=prefix):
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(run([*prefix, 'inspect', '--target', str(self.target)]), 0)
                report = json.loads(output.getvalue())
                self.assertIn('-# Keep local', report['diffs']['.agents/rules/personal.md'])
                with mock.patch.object(cli, 'sync_git_exclusions') as exclusions:
                    with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
                        self.assertEqual(run([*prefix, 'apply', '--target', str(self.target)]), 2)
                    exclusions.assert_called_once()
                    self.assertEqual(exclusions.call_args[1], {'check_only': True})
                self.assertIn('choose keep local or use the configuration repository', errors.getvalue())
                self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Keep local\n')
                self.assertEqual(receipt.read_bytes(), previous)
        with mock.patch.object(cli, 'sync_git_exclusions', return_value=[]):
            with redirect_stdout(StringIO()):
                self.assertEqual(maintain.main(['apply', '--target', str(self.target),
                                               '--accept-existing', report['fingerprint']]), 0)
        self.assertEqual(self.module.inspect(self.target)['changes'], [])

    def test_source_cannot_export_unsafe_paths_or_its_own_receipt(self):
        self.initialize()
        for path in ('../escape', '.agents/project-config-sync.json', '.codegraph/state', '.git/config'):
            self.write(self.entry, 'manifest.json', json.dumps({'files': [path], 'directories': []}))
            with self.assertRaises(ValueError):
                self.module.inspect(self.target)

    def test_inspect_reports_non_object_receipt_without_replacing_it(self):
        from contextlib import redirect_stderr
        from io import StringIO
        import maintain

        self.initialize()
        receipt = self.target / self.module.STATE
        receipt.write_bytes(b'[]')
        with redirect_stderr(StringIO()) as errors:
            self.assertEqual(maintain.main(['inspect', '--target', str(self.target)]), 2)
        self.assertIn(f'{self.module.STATE} must contain an object', errors.getvalue())
        self.assertEqual(receipt.read_bytes(), b'[]')

    def test_invalid_receipt_is_refused_and_established_empty_scope_can_expand(self):
        self.initialize()
        self.write(self.target, '.agents/project-config-sync.json', '{}')
        with self.assertRaisesRegex(ValueError, 'record is invalid'):
            self.module.inspect(self.target)
        (self.target / '.agents/project-config-sync.json').unlink()
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[]}')
        self.module.apply(self.target)
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[".agents"]}')
        self.write(self.target, '.agents/rules/personal.md', '# Later target work\n')
        report = self.module.inspect(self.target)
        self.module.apply(self.target, accept_existing=report['fingerprint'])
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')

    def test_source_symlink_is_refused(self):
        self.initialize()
        path = self.entry / 'files/.agents/rules/personal.md'
        path.unlink()
        outside = self.root / 'outside'
        outside.write_text('private')
        try:
            path.symlink_to(outside)
        except OSError:
            self.skipTest('symlinks unavailable')
        with self.assertRaises(ValueError):
            self.module.inspect(self.target)

    def test_generated_outputs_reach_source_before_target(self):
        self.initialize()
        generated = {'.agents/rules/personal.md': b'# Generated replacement\n'}
        state_file = self.module.save_generated(self.target, generated, [])
        self.assertEqual((self.entry / 'files/.agents/rules/personal.md').read_bytes(), generated['.agents/rules/personal.md'])
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')
        self.assertEqual(state_file.path.as_posix(), '.agents/project-config-sync.json')

    def test_native_files_and_generated_sections_are_backed_up_without_parsing(self):
        content = b'{"mcpServers":{"custom":{"command":"private-tool","unknownOption":true}},"extra":42}\r\n'
        self.write(self.target, '.cursor/mcp.json', '')
        (self.target / '.cursor/mcp.json').write_bytes(content)
        self.write(self.target, '.agents/smartkit.lock.json', 'opaque lock: backup must not parse this')
        self.module.initialize_entry(self.target, self.entry, ['.cursor'])
        self.module.apply(self.target)
        self.assertEqual((self.entry / 'files/.cursor/mcp.json').read_bytes(), content)
        self.write(self.target, '.cursor/mcp.json', '{"local":"discard"}')
        self.apply_reviewed()
        self.assertEqual((self.target / '.cursor/mcp.json').read_bytes(), content)
        self.assertEqual((self.target / '.agents/smartkit.lock.json').read_text(),
                         'opaque lock: backup must not parse this')
        import maintain
        from project_config import project_configuration_cli as cli
        from contextlib import redirect_stdout
        from io import StringIO
        with mock.patch.object(cli, 'synchronize_project', side_effect=AssertionError('no rendering')):
            with redirect_stdout(StringIO()):
                self.assertEqual(maintain.main(['apply', '--target', str(self.target)]), 0)

    def test_directory_backup_restores_binary_files_and_removes_only_scoped_extras(self):
        self.write(self.target, '.agents/skills/example/SKILL.md', '# Example\n')
        asset = self.target / '.agents/skills/example/icon.bin'
        asset.write_bytes(b'\x00\xff\r\n')
        self.module.initialize_entry(self.target, self.entry, ['.agents'])
        self.module.apply(self.target)
        asset.write_bytes(b'local')
        self.write(self.target, '.agents/skills/local-only.txt', 'discard within scope')
        self.write(self.target, 'outside.txt', 'keep')
        self.apply_reviewed()
        self.assertEqual(asset.read_bytes(), b'\x00\xff\r\n')
        self.assertFalse((self.target / '.agents/skills/local-only.txt').exists())
        self.assertEqual((self.target / 'outside.txt').read_text(), 'keep')
        (self.entry / 'files/.agents/skills/example/icon.bin').unlink()
        self.apply_reviewed()
        self.assertFalse(asset.exists())

    def test_default_backup_restores_complete_openwiki_bundle(self):
        wiki = {
            'openwiki/quickstart.md': '# Quickstart\n',
            'openwiki/.claims/quickstart.json': '{"claims": []}\n',
            'openwiki/.page-manifest.json': '{"pages": []}\n',
            'openwiki/.last-update.json': '{"interrupted": false}\n',
            'openwiki/INSTRUCTIONS.md': 'Write documentation in English.\n',
            '.openwikiignore': 'private/\n',
        }
        for path, value in wiki.items():
            self.write(self.target, path, value)
        self.module.initialize_entry(self.target, self.entry, [])
        manifest = json.loads((self.entry / 'manifest.json').read_text())
        self.assertIn('openwiki', manifest['directories'])
        self.assertIn('.openwikiignore', manifest['files'])
        self.module.apply(self.target)
        for path in wiki:
            (self.target / path).unlink()
        self.write(self.target, 'business.dart', 'keep source\n')
        self.apply_reviewed()
        for path, value in wiki.items():
            self.assertEqual((self.target / path).read_text(), value)
            self.assertEqual((self.entry / 'files' / path).read_bytes(), (self.target / path).read_bytes())
        self.assertEqual((self.target / 'business.dart').read_text(), 'keep source\n')

    def test_openwiki_adoption_extends_existing_scope_and_preserves_active_run(self):
        self.initialize()
        self.write(self.target, 'openwiki/quickstart.md', '# First\n')
        self.write(self.target, 'openwiki/.claims/quickstart.json', '{"claims": []}\n')
        self.module.adopt(self.target, ['openwiki'])
        self.module.apply(self.target)
        self.write(self.target, 'openwiki/quickstart.md', '# Pending update\n')
        self.write(self.target, 'openwiki/.run.json', '{"phase": "writing"}\n')
        before = {path: path.read_bytes() for root in (self.target, self.entry)
                  for path in root.rglob('*') if path.is_file()}
        for operation in (lambda: self.module.adopt(self.target, ['openwiki']),
                          lambda: self.module.apply(self.target)):
            with self.assertRaisesRegex(ValueError, 'not a configuration backup path'):
                operation()
            self.assertEqual({path: path.read_bytes() for root in (self.target, self.entry)
                              for path in root.rglob('*') if path.is_file()}, before)
        (self.target / 'openwiki/.run.json').unlink()
        self.module.adopt(self.target, ['openwiki'])
        self.module.apply(self.target)
        self.assertEqual((self.entry / 'files/openwiki/quickstart.md').read_text(), '# Pending update\n')

    def test_source_fingerprint_skips_unchanged_writes_but_cannot_accept_local_drift(self):
        self.initialize()
        path = self.target / '.agents/rules/personal.md'
        state = self.target / '.agents/project-config-sync.json'
        before = (path.stat().st_mtime_ns, state.stat().st_mtime_ns, state.read_bytes())
        self.assertTrue(self.module.apply(self.target)['skipped'])
        self.assertEqual((path.stat().st_mtime_ns, state.stat().st_mtime_ns, state.read_bytes()), before)
        receipt = json.loads(state.read_bytes())
        self.assertEqual(set(receipt), {'binding', 'source', 'sourceFingerprint', 'sourceManifest',
                                       'appliedPaths', 'automatic'})
        self.assertEqual(receipt['appliedPaths'], ['.agents/config.json', '.agents/rules/personal.md'])
        self.write(self.target, '.agents/rules/personal.md', '# Drift\n')
        with self.assertRaisesRegex(ValueError, 'configuration conflict'):
            self.module.apply(self.target)
        self.assertEqual(path.read_text(), '# Drift\n')
        self.assertEqual(state.read_bytes(), before[2])
        self.assertFalse(self.apply_reviewed()['skipped'])
        self.assertEqual(path.read_text(), '# Personal\n')
        self.assertEqual(json.loads(state.read_bytes())['sourceFingerprint'], receipt['sourceFingerprint'])

    def test_receipt_changes_only_after_successful_apply(self):
        from project_config import project_configuration as configuration
        from project_config.transaction import TransactionError
        self.initialize()
        receipt = self.target / '.agents/project-config-sync.json'
        previous = receipt.read_bytes()
        self.write(self.entry, 'files/.agents/rules/personal.md', '# New source\n')
        report = self.module.inspect(self.target)
        apply_plan = configuration.apply_plan
        def with_late_source_change(root, plan, **kwargs):
            self.write(self.entry, 'files/.agents/rules/personal.md', '# Concurrent\n')
            return apply_plan(root, plan, **kwargs)
        with mock.patch.object(configuration, 'apply_plan', side_effect=with_late_source_change):
            with self.assertRaisesRegex(TransactionError, 'configuration changed'):
                self.module.apply(self.target, accept_existing=report['fingerprint'])
        self.assertEqual(receipt.read_bytes(), previous)
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')

    def test_versioned_manifests_are_rejected_without_changing_target(self):
        self.initialize()
        original = json.loads((self.entry / 'manifest.json').read_bytes())
        self.assertEqual(set(original), {'files', 'directories'})
        before = {path.relative_to(self.target): path.read_bytes()
                  for path in self.target.rglob('*') if path.is_file()}
        for manifest in ({**original, 'version': 2},
                         {'version': 1, 'files': original['files']}):
            with self.subTest(manifest=manifest):
                content = json.dumps(manifest)
                self.write(self.entry, 'manifest.json', content)
                with self.assertRaisesRegex(ValueError, 'invalid complete configuration backup manifest'):
                    self.module.apply(self.target)
                self.assertEqual((self.entry / 'manifest.json').read_text(), content)
                self.assertEqual({path.relative_to(self.target): path.read_bytes()
                                  for path in self.target.rglob('*') if path.is_file()}, before)

    def test_versioned_receipt_is_rejected_without_changing_files(self):
        self.initialize()
        receipt = self.target / '.agents/project-config-sync.json'
        state = json.loads(receipt.read_bytes())
        self.assertNotIn('version', state)
        state['version'] = 1
        content = json.dumps(state)
        receipt.write_text(content)
        self.write(self.entry, 'files/.agents/rules/personal.md', '# New source\n')
        with self.assertRaisesRegex(ValueError, 'record is invalid'):
            self.module.apply(self.target)
        self.assertEqual(receipt.read_text(), content)
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')

    def test_removed_field_selector_is_rejected_by_public_cli(self):
        from contextlib import redirect_stderr
        from io import StringIO
        import maintain
        self.initialize()
        before = (self.entry / 'manifest.json').read_bytes()
        with redirect_stderr(StringIO()) as errors:
            result = maintain.main(['adopt', '--target', str(self.target), '--field', 'skills'])
        self.assertEqual(result, 2)
        self.assertIn('unrecognized arguments: --field skills', errors.getvalue())
        self.assertEqual((self.entry / 'manifest.json').read_bytes(), before)

    def test_default_scope_and_local_automatic_preference(self):
        self.write(self.target, '.codex/config.toml', '# native file with custom content\r\n')
        self.write(self.target, '.agents/project-config-sync.json', 'not part of a backup')
        self.module.initialize_entry(self.target, self.entry, [])
        self.assertFalse((self.entry / 'files/.agents/project-config-sync.json').exists())
        (self.target / '.agents/project-config-sync.json').unlink()
        self.module.apply(self.target, automatic=True)
        receipt = json.loads((self.target / '.agents/project-config-sync.json').read_bytes())
        self.assertTrue(receipt['automatic'])
        self.assertTrue(self.module.apply(self.target)['skipped'])
        self.module.apply(self.target, automatic=False)
        self.assertFalse(json.loads((self.target / '.agents/project-config-sync.json').read_bytes())['automatic'])

    def test_first_binding_includes_the_new_complete_config_in_default_and_explicit_scope(self):
        from project_config import project_configuration_cli as cli
        import maintain
        from contextlib import redirect_stdout
        from io import StringIO
        for extra in ([], ['--file', '.agents']):
            with self.subTest(extra=extra):
                target = self.root / ('fresh-explicit' if extra else 'fresh-default')
                target.mkdir()
                checkout = self.root / ('repo-explicit' if extra else 'repo-default')
                checkout.mkdir()
                with mock.patch.object(cli.repository, 'checkout', return_value=checkout), \
                        mock.patch.object(cli.repository, 'open_checkout', return_value=checkout), \
                        mock.patch.object(cli, 'sync_git_exclusions', return_value=[]):
                    with redirect_stdout(StringIO()):
                        status = maintain.main(['bind', '--target', str(target), '--mode', 'repository',
                            '--repository', 'alice/config', '--branch', 'main', '--entry-directory', 'projects/app', '--initialize-entry', *extra])
                self.assertEqual(status, 0)
                source = checkout / 'projects/app'
                self.assertEqual((source / 'files/.agents/config.json').read_bytes(),
                                 (target / '.agents/config.json').read_bytes())
                self.assertIn('.agents', json.loads((source / 'manifest.json').read_bytes())['directories'])

    def test_directory_and_file_adoption_refresh_only_accepted_scope(self):
        self.initialize()
        self.write(self.target, '.cursor/mcp.json', '{"extra":true}\n')
        self.write(self.target, 'notes.txt', 'outside scope')
        self.module.adopt(self.target, ['.cursor'])
        self.module.apply(self.target)
        self.write(self.target, '.cursor/mcp.json', '{"extra":false}\n')
        self.module.adopt(self.target, [], all_paths=True)
        self.module.apply(self.target)
        self.assertEqual((self.entry / 'files/.cursor/mcp.json').read_bytes(),
                         (self.target / '.cursor/mcp.json').read_bytes())
        self.assertFalse((self.entry / 'files/notes.txt').exists())

    def test_full_setup_saves_generated_sources_and_freezes_source_drift(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from test_setup_cli import SetupCliTest
        import setup_project_agents
        self.initialize()
        helper = SetupCliTest()
        session = helper.private_session(self.root)
        with redirect_stdout(StringIO()):
            self.assertEqual(helper.prepare(self.target, session), 0)
        request = json.loads((session / 'request.json').read_text())
        self.assertIn('configuration_fingerprint', request)
        helper.write_generated_outputs(session)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(setup_project_agents.main(['finish', '--target', str(self.target),
                '--session', str(session)]), 0)
        self.assertEqual((self.entry / 'files/.agents/rules/constraints.md').read_bytes(),
                         (self.target / '.agents/rules/constraints.md').read_bytes())
        for item in request['generation_requests']:
            mirror = item['mirror']
            self.assertEqual((self.entry / 'files' / mirror).read_bytes(),
                             (self.target / mirror).read_bytes())
        self.assertEqual(self.module.inspect(self.target)['changes'], [])
        session = helper.private_session(self.root)
        with redirect_stdout(StringIO()):
            self.assertEqual(helper.prepare(self.target, session), 0)
        helper.write_generated_outputs(session)
        self.write(self.entry, 'files/.agents/rules/personal.md', '# Concurrent source edit\n')
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            self.assertEqual(setup_project_agents.main(['finish', '--target', str(self.target),
                '--session', str(session)]), 2)
        self.assertIn('configuration', errors.getvalue())
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')

    def final_update(self):
        config = json.loads((self.target / '.agents/config.json').read_bytes())
        config['setupVersion'] = '1.2.23'
        content = json.dumps(config).encode()
        return self.module.prepare_config_update(self.target, content)

    def final_files(self):
        return [self.target / '.agents/config.json', self.target / '.agents/project-config-sync.json',
                self.entry / 'files/.agents/config.json']

    def test_final_update_commits_matching_config_and_receipt_without_rewriting_scope(self):
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target, automatic=True)
        manifest = (self.entry / 'manifest.json').read_bytes()
        self.final_update().apply()
        target, receipt, source = self.final_files()
        self.assertEqual(target.read_bytes(), source.read_bytes())
        self.assertEqual(json.loads(target.read_bytes())['setupVersion'], '1.2.23')
        self.assertTrue(json.loads(receipt.read_bytes())['automatic'])
        scope, files = self.module.backup.read_backup(self.entry)
        self.assertEqual(json.loads(receipt.read_bytes())['sourceFingerprint'], self.module.backup.fingerprint(scope, files))
        self.assertEqual(self.module.inspect(self.target)['changes'], [])
        self.assertEqual((self.entry / 'manifest.json').read_bytes(), manifest)
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.final_files()}
        self.assertEqual(self.final_update().apply(), [])
        self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.final_files()}, before)

    def test_final_update_write_failures_restore_all_three_files(self):
        from project_config import transaction
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        before = {path: path.read_bytes() for path in self.final_files()}
        replace = transaction._replace
        for secure in dict.fromkeys((transaction._SECURE_DIR_FDS, False)):
            for failing_write in (1, 2, 3):
                with self.subTest(secure=secure, failing_write=failing_write):
                    calls = []
                    def fail(*args, **kwargs):
                        calls.append(args)
                        if len(calls) == failing_write:
                            raise OSError('injected final write failure')
                        return replace(*args, **kwargs)
                    with mock.patch.object(transaction, '_SECURE_DIR_FDS', secure), \
                            mock.patch.object(transaction, '_replace', side_effect=fail):
                        with self.assertRaisesRegex(transaction.TransactionError, 'injected final write failure'):
                            self.final_update().apply()
                    self.assertEqual({path: path.read_bytes() for path in self.final_files()}, before)

    def test_final_update_late_failure_or_interruption_compensates_source(self):
        from project_config.transaction import TransactionError
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        before = {path: path.read_bytes() for path in self.final_files()}
        apply_plan = self.module.apply_plan
        for failure in (ValueError('late validation failed'), KeyboardInterrupt('interrupted')):
            with self.subTest(failure=type(failure).__name__):
                def apply(root, plan, *, postcondition=None):
                    if root != self.target:
                        return apply_plan(root, plan, postcondition=postcondition)
                    def after_source():
                        postcondition()
                        raise failure
                    return apply_plan(root, plan, postcondition=after_source)
                with mock.patch.object(self.module, 'apply_plan', side_effect=apply):
                    with self.assertRaises(TransactionError) as caught:
                        self.final_update().apply()
                self.assertIs(caught.exception.original_error, failure)
                self.assertEqual(caught.exception.rollback_errors, ())
                self.assertEqual({path: path.read_bytes() for path in self.final_files()}, before)

    def test_final_update_compensation_preserves_concurrent_source_edit(self):
        from project_config.transaction import TransactionError
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        target, receipt, source = self.final_files()
        before = {path: path.read_bytes() for path in (target, receipt)}
        external = b'concurrent source content\n'
        apply_plan = self.module.apply_plan
        def apply(root, plan, *, postcondition=None):
            if root != self.target:
                return apply_plan(root, plan, postcondition=postcondition)
            def after_source():
                postcondition()
                source.write_bytes(external)
                raise ValueError('late validation failed')
            return apply_plan(root, plan, postcondition=after_source)
        with mock.patch.object(self.module, 'apply_plan', side_effect=apply):
            with self.assertRaisesRegex(TransactionError, 'late validation failed.*rollback failed') as caught:
                self.final_update().apply()
        self.assertTrue(caught.exception.rollback_errors)
        self.assertEqual(source.read_bytes(), external)
        self.assertEqual({path: path.read_bytes() for path in (target, receipt)}, before)

    def test_final_update_retains_nested_source_rollback_failure(self):
        from project_config.transaction import TransactionError
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        target, receipt, source = self.final_files()
        before = {path: path.read_bytes() for path in (target, receipt)}
        external = b'concurrent source content\n'
        apply_plan = self.module.apply_plan
        def apply(root, plan, *, postcondition=None):
            if root != self.entry:
                return apply_plan(root, plan, postcondition=postcondition)
            def source_failure():
                postcondition()
                source.write_bytes(external)
                raise ValueError('source validation failed')
            return apply_plan(root, plan, postcondition=source_failure)
        with mock.patch.object(self.module, 'apply_plan', side_effect=apply):
            with self.assertRaisesRegex(TransactionError, 'source validation failed.*rollback failed') as caught:
                self.final_update().apply()
        self.assertTrue(caught.exception.rollback_errors)
        self.assertEqual(source.read_bytes(), external)
        self.assertEqual({path: path.read_bytes() for path in (target, receipt)}, before)

    def test_final_update_preserves_backup_scope_without_selected_config(self):
        self.write(self.target, 'AGENTS.md', '# Instructions\n')
        self.module.initialize_entry(self.target, self.entry, ['AGENTS.md'])
        self.module.apply(self.target)
        manifest = (self.entry / 'manifest.json').read_bytes()
        self.final_update().apply()
        self.assertFalse((self.entry / 'files/.agents/config.json').exists())
        self.assertEqual((self.entry / 'manifest.json').read_bytes(), manifest)
        self.assertEqual(self.module.inspect(self.target)['changes'], [])

    def test_final_update_refuses_source_drift_without_adopting_it(self):
        from project_config.transaction import TransactionError
        self.write(self.target, '.agents/rules/personal.md', '# Personal\n')
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        before = {path: path.read_bytes() for path in self.final_files()}
        update = self.final_update()
        external = '# Changed after preparation\n'
        self.write(self.entry, 'files/.agents/rules/personal.md', external)
        with self.assertRaisesRegex(TransactionError, 'differs from its source'):
            update.apply()
        self.assertEqual({path: path.read_bytes() for path in self.final_files()}, before)
        self.assertEqual((self.entry / 'files/.agents/rules/personal.md').read_text(), external)
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')

    def test_full_setup_keeps_complete_config_and_native_snapshots_converged(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from test_setup_cli import SetupCliTest
        import setup_project_agents
        self.module.initialize_entry(self.target, self.entry, [])
        self.module.apply(self.target)
        helper = SetupCliTest()
        session = helper.private_session(self.root)
        with redirect_stdout(StringIO()):
            self.assertEqual(helper.prepare(self.target, session), 0)
            helper.write_generated_outputs(session)
            self.assertEqual(setup_project_agents.main(['finish', '--target', str(self.target),
                '--session', str(session)]), 0)
        self.assertEqual(self.module.inspect(self.target)['changes'], [])
        for relative in ('.agents/config.json', '.codex/config.toml', '.cursor/cli.json', 'AGENTS.md'):
            self.assertEqual((self.entry / 'files' / relative).read_bytes(), (self.target / relative).read_bytes())

    def test_full_setup_local_entry_stays_within_existing_repository_backup_scope(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from test_setup_cli import SetupCliTest
        import setup_project_agents
        config = {'maintenance': self.binding, 'setupVersion': '1.2.23', 'ruleEntry': 'AGENTS.local.md'}
        self.write(self.target, '.agents/config.json', json.dumps(config))
        shared = self.target / 'AGENTS.md'
        shared.write_bytes(b'# Shared route\r\n\r\nKeep the tracked project document.\r\n')
        self.write(self.target, 'AGENTS.local.md', '# Personal configuration\n')
        for relative in self.module.backup.DEFAULT_FILES:
            if relative in ('AGENTS.md', '.agents/config.json'):
                continue
            self.write(self.target, relative, '{}\n' if relative.endswith('.json') else '# Local context\n')
        for relative in self.module.backup.DEFAULT_DIRECTORIES:
            (self.target / relative).mkdir(parents=True, exist_ok=True)
        paths = [relative for relative in self.module.backup.DEFAULT_FILES if relative != 'AGENTS.md']
        paths.extend(self.module.backup.DEFAULT_DIRECTORIES)
        paths.append('AGENTS.local.md')
        self.module.initialize_entry(self.target, self.entry, paths)
        self.module.apply(self.target)
        scope = (self.entry / 'manifest.json').read_bytes()
        original = shared.read_bytes()
        helper = SetupCliTest()
        session = helper.private_session(self.root)
        with redirect_stdout(StringIO()):
            self.assertEqual(helper.prepare(self.target, session), 0)
        helper.write_generated_outputs(session)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as error:
            self.assertEqual(setup_project_agents.main(['finish', '--target', str(self.target),
                '--session', str(session)]), 0, error.getvalue())
        self.assertEqual((self.entry / 'manifest.json').read_bytes(), scope)
        self.assertFalse((self.entry / 'files/AGENTS.md').exists())
        self.assertEqual(shared.read_bytes(), original)
        self.assertEqual((self.entry / 'files/AGENTS.local.md').read_bytes(),
                         (self.target / 'AGENTS.local.md').read_bytes())
        self.assertIn(b'- `.agents/rules/constraints.md`', (self.target / 'AGENTS.local.md').read_bytes())
        self.assertEqual(self.module.inspect(self.target)['changes'], [])

    def test_full_setup_retains_source_and_rolls_back_target_on_late_source_drift(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from test_setup_cli import SetupCliTest
        import setup_project_agents
        self.initialize()
        before = {p.relative_to(self.target): p.read_bytes() for p in self.target.rglob('*') if p.is_file()}
        helper = SetupCliTest()
        session = helper.private_session(self.root)
        with redirect_stdout(StringIO()):
            self.assertEqual(helper.prepare(self.target, session), 0)
        helper.write_generated_outputs(session)
        original_apply = setup_project_agents.apply_plan
        def apply_after_source_edit(target, plan, **kwargs):
            self.write(self.entry, 'files/.agents/rules/constraints.md', '# Concurrent source edit\n')
            return original_apply(target, plan, **kwargs)
        with mock.patch.object(setup_project_agents, 'apply_plan', side_effect=apply_after_source_edit):
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
                self.assertEqual(setup_project_agents.main(['finish', '--target', str(self.target),
                    '--session', str(session)]), 2)
        self.assertIn('configuration', errors.getvalue())
        self.assertEqual({p.relative_to(self.target): p.read_bytes() for p in self.target.rglob('*') if p.is_file()}, before)
        self.assertEqual((self.entry / 'files/.agents/rules/constraints.md').read_text(), '# Concurrent source edit\n')

    def test_native_agent_adoption_saves_source_before_target_transaction(self):
        import adopt_project_agents as adoption
        from test_setup_adoption import AgentAdoptionTest
        self.initialize()
        helper = AgentAdoptionTest()
        helper.root, helper.target = self.root, self.target
        original = b'model = "project-pin"\nmodel_reasoning_effort = "high"\n'
        helper.native('codex', original)
        manifest = helper.manifest()
        original_apply = adoption.apply_plan
        def observed_apply(target, plan, **kwargs):
            self.assertEqual((self.entry / 'files/.agents/agents/local.codex.toml').read_bytes(), original)
            return original_apply(target, plan, **kwargs)
        with mock.patch.object(adoption, 'apply_plan', side_effect=observed_apply):
            adoption.apply(self.target, manifest)
        self.assertEqual(self.module.inspect(self.target)['changes'], [])

    def test_public_inspection_and_local_binding_preserve_config(self):
        import workflow
        from contextlib import redirect_stdout
        from io import StringIO
        self.write(self.target, '.agents/config.json', '{"setupVersion":"1.2.21","mcp":[]}')
        output = StringIO()
        with redirect_stdout(output):
            status = workflow.main(['project-config', 'inspect', '--target', str(self.target)])
        self.assertEqual(status, 0)
        self.assertTrue(json.loads(output.getvalue())['selection_required'])
        with redirect_stdout(StringIO()):
            self.assertEqual(workflow.main(['project-config', 'bind', '--mode', 'local', '--target', str(self.target)]), 0)
        config = json.loads((self.target / '.agents/config.json').read_text())
        self.assertEqual(config, {'setupVersion': '1.2.21', 'mcp': [], 'maintenance': {'mode': 'local'}})

    def test_repository_switch_refuses_unadopted_target_edits_and_keeps_receipt(self):
        import maintain
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        self.initialize()
        self.write(self.target, '.agents/rules/personal.md', '# Pending target edit\n')
        before = {str(path.relative_to(self.target)): path.read_bytes()
                  for path in self.target.rglob('*') if path.is_file()}
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            status = maintain.main(['bind', '--target', str(self.target), '--mode', 'local-only', '--replace-binding'])
        self.assertEqual(status, 2)
        self.assertIn('differs from its source', errors.getvalue())
        self.assertEqual(before, {str(path.relative_to(self.target)): path.read_bytes()
                                 for path in self.target.rglob('*') if path.is_file()})

    def test_repository_switch_to_machine_only_retires_receipt_and_keeps_both_sources(self):
        import maintain
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        self.initialize()
        source = {str(path.relative_to(self.entry)): path.read_bytes()
                  for path in self.entry.rglob('*') if path.is_file()}
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            status = maintain.main(['bind', '--target', str(self.target), '--mode', 'local-only', '--replace-binding'])
        self.assertEqual(status, 0, errors.getvalue())
        self.assertFalse((self.target / '.agents/project-config-sync.json').exists())
        self.assertEqual(self.module.inspect(self.target)['mode'], 'local-only')
        self.assertEqual((self.target / '.agents/rules/personal.md').read_text(), '# Personal\n')
        self.assertEqual(source, {str(path.relative_to(self.entry)): path.read_bytes()
                                  for path in self.entry.rglob('*') if path.is_file()})

    def test_kept_host_file_cannot_be_published_explicitly(self):
        import maintain
        from project_config import project_configuration_cli as cli
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        self.initialize()
        self.module.apply(self.target, host_settings='keep')
        self.write(self.root, 'projects/app/manifest.json', (self.entry / 'manifest.json').read_text())
        self.write(self.root, 'projects/app/files/.codex/config.toml', '# private')
        with mock.patch.object(cli, 'repository') as runtime, redirect_stderr(StringIO()) as errors, redirect_stdout(StringIO()):
            runtime.open_checkout.return_value = self.root
            result = maintain.main(['publish', '--target', str(self.target),
                '--path', 'projects/app/files/.codex/config.toml', '--message', 'Update'])
        self.assertEqual(result, 2)
        self.assertIn('preserved host settings', errors.getvalue())
        runtime.commit_scope.assert_not_called()

    def test_publish_failure_reports_retained_commit_and_preserves_local_application(self):
        import workflow
        from project_config import project_configuration_cli as cli
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        self.initialize()
        self.write(self.root, 'projects/app/manifest.json', (self.entry / 'manifest.json').read_text())
        commit = 'a' * 40
        runtime = mock.Mock()
        runtime.open_checkout.return_value = self.root
        runtime.commit_scope.return_value = commit
        runtime.publish.side_effect = OSError('remote unavailable')
        with mock.patch.object(cli, 'repository', runtime):
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
                result = workflow.main(['project-config', 'publish', '--target', str(self.target),
                    '--path', 'projects/app/manifest.json', '--message', 'Update source'])
        self.assertEqual(result, 2)
        self.assertIn(commit, errors.getvalue())
        self.assertIn('remote unavailable', errors.getvalue())
        runtime.commit_scope.assert_called_once_with(self.root, 'main', ['projects/app/manifest.json'], 'Update source')
        self.assertEqual(self.module.inspect(self.target)['changes'], [])

    def test_local_excludes_ignore_inherited_git_routing(self):
        import os
        import subprocess
        from project_config.project_configuration_cli import exclude_local
        subprocess.run(['git', '-C', str(self.target), 'init'], check=True, capture_output=True)
        unrelated = self.root / 'unrelated'
        unrelated.mkdir()
        subprocess.run(['git', '-C', str(unrelated), 'init'], check=True, capture_output=True)
        before = (unrelated / '.git/info/exclude').read_bytes()
        with mock.patch.dict(os.environ, {'GIT_DIR': str(unrelated / '.git'), 'GIT_WORK_TREE': str(unrelated)}):
            self.assertEqual(exclude_local(self.target, ['.agents/config.json']), [])
        self.assertIn('/.agents/config.json', (self.target / '.git/info/exclude').read_text())
        self.assertEqual((unrelated / '.git/info/exclude').read_bytes(), before)

    def test_subdirectory_excludes_are_scoped_and_reuse_existing_ignores(self):
        import subprocess
        from project_config.project_configuration_cli import exclude_local
        monorepo = self.root / 'monorepo'
        service = monorepo / 'services/app'
        sibling = monorepo / 'services/other'
        service.mkdir(parents=True)
        sibling.mkdir(parents=True)
        def git(*arguments):
            return subprocess.run(['git', '-C', str(monorepo), *arguments], capture_output=True, text=True, check=True)
        git('init')
        self.write(service, '.gitignore', '.agents/\n')
        self.write(service, '.agents/config.json', '{}')
        exclude = monorepo / '.git/info/exclude'
        before = exclude.read_bytes()
        self.assertEqual(exclude_local(service, ['.agents/config.json']), [])
        self.assertEqual(exclude.read_bytes(), before)
        self.assertEqual(exclude_local(service, ['AGENTS.md']), [])
        self.assertIn('/services/app/AGENTS.md', exclude.read_text())
        git('check-ignore', 'services/app/AGENTS.md')
        result = subprocess.run(['git', '-C', str(monorepo), 'check-ignore', 'services/other/AGENTS.md'], capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.write(service, 'tracked.md', 'business document')
        git('add', 'services/app/tracked.md')
        before = exclude.read_bytes()
        self.assertEqual(exclude_local(service, ['tracked.md']), ['tracked.md'])
        self.assertEqual(exclude.read_bytes(), before)

    def test_public_maintenance_round_trip_with_real_local_git(self):
        self.maintenance_round_trip('alice/config')

    def test_enterprise_maintenance_round_trip_with_real_local_git(self):
        self.maintenance_round_trip('https://enterprise.example/alice/config.git')

    def maintenance_round_trip(self, repository):
        from test_project_config_repository import RepositoryGitTests
        from test_setup_cli import SetupCliTest
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        import setup_project_agents
        import maintain
        fixture = RepositoryGitTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.resolve.stop()
        if repository.startswith('https://'):
            fixture.git(fixture.root, 'config', '--global', '--add', 'url.' + fixture.remote.as_uri() + '.insteadOf', repository)
        fixture.git(self.target, 'init', '--initial-branch=main')
        self.write(self.target, '.agents/config.json', '{}')
        self.write(self.target, '.agents/rules/personal.md', '# Imported\n')
        def command(*arguments):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = maintain.main([*arguments, '--target', str(self.target)])
            self.assertEqual(code, 0, err.getvalue())
            return json.loads(out.getvalue())
        result = command('bind', '--mode', 'repository', '--repository', repository, '--branch', 'main',
                         '--entry-directory', 'projects/app', '--initialize-entry', '--file', '.agents')
        entry = Path(result['source'])
        command('apply')
        helper = SetupCliTest()
        session = helper.private_session(self.root)
        with redirect_stdout(StringIO()):
            self.assertEqual(helper.prepare(self.target, session), 0)
            helper.write_generated_outputs(session)
            self.assertEqual(setup_project_agents.main(['finish', '--target', str(self.target),
                             '--session', str(session)]), 0)
        self.assertTrue(command('update')['localChanges'])
        selected = sorted(path.relative_to(entry.parent.parent).as_posix() for path in entry.rglob('*') if path.is_file())
        arguments = ['publish', '--message', 'Maintain personal project configuration']
        for path in selected:
            arguments.extend(['--path', path])
        published = command(*arguments)
        self.assertTrue(published['published'])
        self.assertEqual(fixture.git(fixture.remote, 'rev-parse', 'main'), published['commit'])
        self.assertEqual(command('inspect')['changes'], [])
        self.assertEqual(fixture.git(self.target, 'check-ignore', '.agents/rules/personal.md'), '.agents/rules/personal.md')
        command('update')


class MaintenanceModeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = self.root / 'services/app'
        self.target.mkdir(parents=True)
        self.git('init')
        self.exclude = self.root / '.git/info/exclude'
        self.write('.agents/config.json', '{}')
        self.write('.agents/rules/example.md', '# Project rule\n')
        self.write('AGENTS.md', '# Project\n')
        self.write('.gitignore', 'keep-local.txt\n')

    def git(self, *arguments, check=True):
        import subprocess
        return subprocess.run(['git', '-C', str(self.root), *arguments],
                              capture_output=True, text=True, check=check)

    def write(self, relative, content):
        path = self.target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def command(self, *arguments):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        import maintain
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = maintain.main([*arguments, '--target', str(self.target)])
        return code, json.loads(output.getvalue()) if output.getvalue() else {}, errors.getvalue()

    def bind(self, mode, *arguments):
        code, result, error = self.command('bind', '--mode', mode, *arguments)
        self.assertEqual(code, 0, error)
        return result

    def assert_ignored(self, relative, expected=True):
        result = self.git('check-ignore', '--quiet', '--', 'services/app/' + relative, check=False)
        self.assertEqual(result.returncode, 0 if expected else 1, result.stderr)

    def existing_project_ignore_source(self):
        import os
        import subprocess
        from project_config import repository
        from project_config import project_configuration as configuration

        source_home = tempfile.TemporaryDirectory()
        self.addCleanup(source_home.cleanup)
        home = Path(source_home.name)
        environment = mock.patch.dict(os.environ, {'XDG_DATA_HOME': str(home), 'LOCALAPPDATA': str(home),
                                                   'GIT_ALLOW_PROTOCOL': ''})
        environment.start()
        self.addCleanup(environment.stop)
        self.project_ignore_binding = {'mode': 'repository', 'repository': 'https://github.com/alice/config', 'branch': 'main',
                                       'entryDirectory': 'projects/app'}
        key = self.project_ignore_binding['repository']
        self.project_ignore_checkout = repository._checkout_path(key, 'main')
        checkout = self.project_ignore_checkout
        checkout.mkdir(parents=True)

        def git(*arguments):
            return subprocess.check_output(['git', '-C', str(checkout), *arguments], text=True, stderr=subprocess.PIPE)

        git('init', '--initial-branch=main')
        git('remote', 'add', 'origin', 'https://github.com/alice/config.git')
        (checkout / '.git/smartkit-project-config.json').write_text(json.dumps({
            'repository': 'https://github.com/alice/config.git', 'branch': 'main',
        }), encoding='utf-8')
        self.project_ignore_entry = checkout / 'projects/app'
        self.project_ignore_entry.mkdir(parents=True)
        document = {'maintenance': self.project_ignore_binding, 'setupVersion': '1.2.35'}
        (self.target / '.agents/config.json').write_bytes(configuration._json(document))
        configuration.initialize_entry(self.target, self.project_ignore_entry, ['.agents', 'AGENTS.md'])
        (checkout / 'projects/another-project.txt').write_text('Unrelated private work\n', encoding='utf-8')
        git('add', 'projects/app')
        git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Existing source')
        self.write('.agents/config.json', '{"maintenance":{"mode":"local-only"},"setupVersion":"1.2.35"}')
        self.write('.gitignore', '/.agents/\n/AGENTS.md\n')
        (self.root / '.gitignore').write_text('# Parent business rules\n', encoding='utf-8')
        other = self.root / 'services/other/keep.txt'
        other.parent.mkdir()
        other.write_text('Other project\n', encoding='utf-8')
        self.git('add', '.gitignore', 'services/app/.gitignore', 'services/other/keep.txt')
        return self.project_ignore_entry

    def project_ignore_bind_arguments(self, *extra):
        return ('bind', '--project-gitignore', '--replace-binding', '--mode', 'repository',
                '--repository', 'alice/config', '--branch', 'main', '--entry-directory', 'projects/app', *extra)

    def project_ignore_bind_subprocess(self, *extra):
        import subprocess
        command = ROOT / 'skills/maintain-project-config/scripts/maintain.py'
        return subprocess.run([sys.executable, '-B', str(command), *self.project_ignore_bind_arguments(*extra),
                               '--target', str(self.target)], capture_output=True, text=True)

    def project_ignore_bytes(self):
        return {path: path.read_bytes() for root in (self.root, self.project_ignore_checkout)
                for path in root.rglob('*') if path.is_file()}

    def test_keep_retains_private_settings_when_the_backup_scope_shrinks(self):
        from project_config import project_configuration as configuration
        entry = self.existing_project_ignore_source()
        (self.target / '.agents/config.json').write_bytes((entry / 'files/.agents/config.json').read_bytes())
        hosts = ['.codex/config.toml', '.codex/rules/setup-project-agents.rules', '.cursor/cli.json']
        for path in hosts:
            self.write(path, 'local')
        manifest = entry / 'manifest.json'
        original = json.loads(manifest.read_bytes())
        manifest.write_text(json.dumps({**original, 'directories': ['.agents', '.codex', '.cursor']}))
        code, _, error = self.command('apply', '--host-settings', 'keep')
        self.assertEqual(code, 0, error)
        for path in hosts:
            self.assert_ignored(path)
        manifest.write_text(json.dumps(original))
        self.assertEqual(configuration.reconcile(self.target)['status'], 'in-sync')
        for _ in range(2):
            code, _, error = self.command('apply')
            self.assertEqual(code, 0, error)
            for path in hosts:
                self.assertEqual((self.target / path).read_text(), 'local')
                self.assert_ignored(path)
            self.assert_ignored('.codex/other.toml', False)
            self.assert_ignored('.cursor/other.json', False)

    def test_bind_and_apply_leave_legacy_peers_alone_when_exclusions_already_match(self):
        import os
        from project_config import project_configuration_cli as cli
        from project_config import repository

        self.existing_project_ignore_source()
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Base')
        cli.exclude_local(self.target, ['.agents/', 'AGENTS.md'], replace=True)
        original = self.exclude.read_bytes()
        config = self.target / '.agents/config.json'
        config.unlink()
        old = self.project_ignore_checkout.parent / 'old'
        peer = old.parent / 'consumer'
        for root in (old, peer):
            self.git('worktree', 'add', '--detach', str(root))
            (root / 'services/app/.agents').mkdir()
        source = old / 'services/app/.agents/config.json'
        source.write_text(json.dumps({'maintenance': self.project_ignore_binding}))
        link = peer / 'services/app/.agents/config.json'
        try:
            link.symlink_to(source)
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        trace = old.parent / 'bind.trace'
        with mock.patch.dict(os.environ, {'GIT_TRACE': str(trace)}), \
                mock.patch.object(repository, 'checkout', return_value=self.project_ignore_checkout):
            result = self.bind('repository', '--repository', 'alice/config', '--branch', 'main',
                               '--entry-directory', 'projects/app')
            self.assertTrue(result['bound'])
            self.assertEqual(json.loads(config.read_bytes())['maintenance'], self.project_ignore_binding)
            code, report, error = self.command('inspect')
            self.assertEqual(code, 0, error)
            code, _, error = self.command('apply', '--accept-existing', report['fingerprint'])
            self.assertEqual(code, 0, error)
            self.assertEqual(self.command('reconcile')[1]['status'], 'in-sync')
        self.assertNotIn('worktree list', trace.read_text())
        self.assertEqual(self.exclude.read_bytes(), original)
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), source.resolve())

        # Removing shared protection still needs peer validation, before the binding changes.
        before = config.read_bytes()
        code, _, error = self.command('bind', '--mode', 'local', '--replace-binding')
        self.assertEqual(code, 2)
        self.assertIn('cannot verify linked worktree configuration', error)
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual(self.exclude.read_bytes(), original)

    def test_rule_check_is_local_even_when_the_backup_is_unavailable(self):
        from project_config import repository
        self.write('.agents/config.json', json.dumps({'maintenance': {
            'mode': 'repository', 'repository': 'alice/config', 'branch': 'main', 'entryDirectory': 'app',
        }}))
        original = (self.target / 'AGENTS.md').read_bytes()
        with mock.patch.object(repository, 'open_checkout', side_effect=ValueError('backup unavailable')):
            code, report, error = self.command('sync-project-rules', '--check')
            self.assertEqual(code, 1, error)
            self.assertEqual(report['changed_paths'], ['AGENTS.md'])
            code, _, error = self.command('sync-project-rules')
            self.assertEqual(code, 2)
            self.assertIn('backup unavailable', error)
        self.assertEqual((self.target / 'AGENTS.md').read_bytes(), original)

    def test_project_gitignore_binds_only_target_without_retiring_parent_wiki_receipt(self):
        from project_state.config_backup import WIKI_SYNC_PATH
        self.existing_project_ignore_source()
        wiki = self.root / WIKI_SYNC_PATH
        wiki.parent.mkdir(exist_ok=True)
        wiki.write_text(json.dumps({'binding': self.project_ignore_binding, 'source': 'previous OpenWiki source',
                                    'sourceFingerprint': None, 'appliedPaths': [], 'automatic': False}),
                        encoding='utf-8')
        before = self.project_ignore_bytes()
        result = self.project_ignore_bind_subprocess()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)['bound'])
        current = json.loads((self.target / '.agents/config.json').read_text(encoding='utf-8'))
        self.assertEqual(current['maintenance'], self.project_ignore_binding)
        self.assertEqual(current['setupVersion'], '1.2.35')
        before.pop(self.target / '.agents/config.json')
        after = self.project_ignore_bytes()
        after.pop(self.target / '.agents/config.json')
        self.assertEqual(after, before)
        self.assertFalse((self.target / '.agents/project-config-sync.json').exists())

    def test_project_gitignore_bind_rejects_nonproject_rules_negation_and_tracked_files(self):
        self.existing_project_ignore_source()
        rules = self.target / '.gitignore'
        for name, policy in (('missing', ''), ('parent', ''), ('global', ''), ('negation', '/.agents/\n!/AGENTS.md\n')):
            with self.subTest(name=name):
                rules.write_text(policy, encoding='utf-8')
                if name == 'parent':
                    (self.root / '.gitignore').write_text('/services/app/.agents/\n/services/app/AGENTS.md\n', encoding='utf-8')
                elif name == 'global':
                    global_rules = self.root / 'global-ignore'
                    global_rules.write_text('services/app/.agents/\nservices/app/AGENTS.md\n', encoding='utf-8')
                    self.git('config', 'core.excludesFile', str(global_rules))
                before = self.project_ignore_bytes()
                result = self.project_ignore_bind_subprocess()
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('project .gitignore lacks effective coverage', result.stderr)
                self.assertEqual(self.project_ignore_bytes(), before)
        rules.write_text('/.agents/\n/AGENTS.md\n', encoding='utf-8')
        self.git('add', '-f', 'services/app/.agents/rules/example.md')
        before = self.project_ignore_bytes()
        result = self.project_ignore_bind_subprocess()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('tracked configuration paths', result.stderr)
        self.assertEqual(self.project_ignore_bytes(), before)

    def test_project_gitignore_commands_ignore_linked_configs_without_writing_shared_state(self):
        import os
        from project_state.config_backup import WIKI_SYNC_PATH
        self.existing_project_ignore_source()
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Fixture')
        wiki = self.root / WIKI_SYNC_PATH
        wiki.parent.mkdir(exist_ok=True)
        wiki.write_bytes(b'{"fixture":"unrelated parent Wiki receipt"}\n')
        legacy = dict(self.project_ignore_binding)
        legacy['entry'] = legacy.pop('entryDirectory')
        peers = {}
        for label, data in (
                ('legacy', json.dumps({'maintenance': legacy}).encode('utf-8')),
                ('malformed', b'{not JSON\n'),
                ('linked', b'')):
            worktree = self.project_ignore_checkout.parent / label
            self.git('worktree', 'add', '--detach', str(worktree), 'HEAD')
            peer = worktree / 'services/app/.agents/config.json'
            peer.parent.mkdir()
            if label == 'linked':
                destination = worktree / 'outside-configuration.json'
                destination.write_bytes(b'# Unrelated file\n')
                try:
                    peer.symlink_to(destination)
                except (OSError, NotImplementedError):
                    # Other peer shapes must still be exercised without symlink privileges.
                    peer.write_bytes(data)
                peers[destination] = (False, destination.read_bytes())
            else:
                peer.write_bytes(data)
            peers[peer] = ((True, os.readlink(peer)) if peer.is_symlink()
                           else (False, peer.read_bytes()))

        before = self.project_ignore_bytes()
        from project_config import repository
        ordinary_bind = [arg for arg in self.project_ignore_bind_arguments() if arg != '--project-gitignore']
        with mock.patch.object(repository, 'checkout', return_value=self.project_ignore_checkout):
            code, _, error = self.command(*ordinary_bind)
        self.assertEqual(code, 2, error)
        self.assertIn('cannot verify linked worktree configuration', error)
        self.assertEqual(self.project_ignore_bytes(), before)

        trace = self.project_ignore_checkout.parent / 'git-current-workspace.trace'
        with mock.patch.dict(os.environ, {'GIT_TRACE': str(trace)}):
            result = self.project_ignore_bind_subprocess()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)['bound'])
            receipt = self.target / '.agents/project-config-sync.json'
            self.assertFalse(receipt.exists())

            code, report, error = self.command('inspect', '--project-gitignore')
            self.assertEqual(code, 0, error)
            self.assertEqual(report['changes'], [])
            code, result, error = self.command('apply', '--project-gitignore')
            self.assertEqual(code, 0, error)
            self.assertEqual(result['changed_paths'], ['.agents/project-config-sync.json'])
        git_trace = trace.read_text(encoding='utf-8')
        self.assertIn('check-ignore', git_trace)
        self.assertNotIn('worktree list', git_trace)

        saved = json.loads(receipt.read_bytes())
        self.assertEqual(saved['binding'], self.project_ignore_binding)
        self.assertEqual(saved['sourceFingerprint'], report['source_fingerprint'])
        self.assertFalse(saved['automatic'])
        code, _, error = self.command('apply')
        self.assertEqual(code, 2, error)
        self.assertIn('cannot verify linked worktree configuration', error)

        before.pop(self.target / '.agents/config.json')
        after = self.project_ignore_bytes()
        after.pop(self.target / '.agents/config.json')
        after.pop(receipt)
        self.assertEqual(after, before)
        for path, expected in peers.items():
            actual = ((True, os.readlink(path)) if path.is_symlink()
                      else (False, path.read_bytes()))
            self.assertEqual(actual, expected)

    def test_project_gitignore_bind_refuses_legacy_source_and_existing_receipt(self):
        entry = self.existing_project_ignore_source()
        saved = entry / 'files/.agents/config.json'
        current = json.loads(saved.read_text(encoding='utf-8'))
        del current['maintenance']['entryDirectory']
        current['maintenance']['entry'] = 'app'
        saved.write_text(json.dumps(current), encoding='utf-8')
        before = self.project_ignore_bytes()
        result = self.project_ignore_bind_subprocess()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('complete repository binding', result.stderr)
        self.assertEqual(self.project_ignore_bytes(), before)
        current['maintenance'] = self.project_ignore_binding
        saved.write_text(json.dumps(current), encoding='utf-8')
        self.write('.agents/project-config-sync.json', '{}')
        before = self.project_ignore_bytes()
        result = self.project_ignore_bind_subprocess()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('existing synchronization receipt', result.stderr)
        self.assertEqual(self.project_ignore_bytes(), before)

    def test_project_gitignore_bind_does_not_create_import_or_switch_other_modes(self):
        self.existing_project_ignore_source()
        before = self.project_ignore_bytes()
        for flag in ('--create-repository', '--initialize-entry'):
            with self.subTest(flag=flag):
                result = self.project_ignore_bind_subprocess(flag)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('existing entry', result.stderr)
                self.assertEqual(self.project_ignore_bytes(), before)
        self.write('.agents/config.json', '{"maintenance":{"mode":"local"}}')
        before = self.project_ignore_bytes()
        result = self.project_ignore_bind_subprocess()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('local-only to repository switch', result.stderr)
        self.assertEqual(self.project_ignore_bytes(), before)

    def test_project_gitignore_bind_rolls_back_after_rules_or_source_drift(self):
        from project_config import project_configuration_cli as cli
        entry = self.existing_project_ignore_source()
        for changed in (self.target / '.gitignore', entry / 'files/.agents/rules/example.md'):
            with self.subTest(changed=changed.name):
                before = self.project_ignore_bytes()
                real_apply = cli.apply_plan

                def drift(target, plan, *, postcondition):
                    def postcondition_after_drift():
                        changed.write_bytes(before[changed] + b'\n# Concurrent change\n')
                        postcondition()
                    return real_apply(target, plan, postcondition=postcondition_after_drift)

                with mock.patch.object(cli, 'apply_plan', side_effect=drift):
                    rc, _, err = self.command(*self.project_ignore_bind_arguments())
                self.assertEqual(rc, 2, err)
                self.assertIn('changed during binding', err)
                after = self.project_ignore_bytes()
                self.assertEqual(after.pop(changed), before[changed] + b'\n# Concurrent change\n')
                self.assertEqual(after, {path: data for path, data in before.items() if path != changed})
                changed.write_bytes(before[changed])

    def test_shared_and_machine_only_are_complete_choices_without_repository_access(self):
        from project_config import project_configuration_cli as cli
        original = self.exclude.read_bytes()
        with mock.patch.object(cli.repository, 'checkout', side_effect=AssertionError('unexpected repository access')):
            self.bind('local')
            self.assertEqual(self.exclude.read_bytes(), original)
            self.assert_ignored('.agents/config.json', False)
            self.bind('local-only', '--replace-binding')
            code, result, error = self.command('inspect')
        self.assertEqual(code, 0, error)
        self.assertEqual(result['mode'], 'local-only')
        self.assertFalse(result['selection_required'])
        self.assert_ignored('.agents/config.json')
        self.assert_ignored('AGENTS.md')
        self.write('.agents/skills/later/references/support.md', 'Future support\n')
        self.assert_ignored('.agents/skills/later/references/support.md')
        self.assertEqual((self.target / '.gitignore').read_text(), 'keep-local.txt\n')
        self.assertEqual(self.git('check-ignore', '--quiet', 'services/other/.agents/config.json', check=False).returncode, 1)

    def test_tracked_configuration_is_reported_and_index_is_preserved(self):
        self.git('add', 'services/app/.agents/rules/example.md')
        before = (self.root / '.git/index').read_bytes()
        result = self.bind('local-only')
        self.assertEqual(result['tracked_paths'], ['.agents/rules/example.md'])
        self.assertEqual((self.root / '.git/index').read_bytes(), before)
        self.assert_ignored('.agents/rules/example.md', False)
        self.write('.agents/rules/new.md', '# New local rule\n')
        self.assert_ignored('.agents/rules/new.md')

    def test_switch_to_shared_removes_only_owned_excludes_and_is_repeatable(self):
        before = self.exclude.read_bytes() + b'\n/services/app/keep-local.txt\n'
        self.exclude.write_bytes(before)
        self.bind('local-only')
        private = self.exclude.read_bytes()
        self.bind('local-only')
        self.assertEqual(self.exclude.read_bytes(), private)
        self.bind('local', '--replace-binding')
        self.assertEqual(self.exclude.read_bytes(), before)
        self.assert_ignored('.agents/config.json', False)
        self.assert_ignored('AGENTS.md', False)
        self.assert_ignored('keep-local.txt')

    def test_wiki_uses_the_recorded_personal_or_shared_git_treatment(self):
        for path in ('openwiki/quickstart.md', 'openwiki/.claims/page.json', '.openwikiignore'):
            self.write(path, 'example\n')
        self.bind('local-only')
        for path in ('openwiki/quickstart.md', 'openwiki/.claims/page.json', '.openwikiignore'):
            self.assert_ignored(path)
        self.bind('local', '--replace-binding')
        for path in ('openwiki/quickstart.md', 'openwiki/.claims/page.json', '.openwikiignore'):
            self.assert_ignored(path, False)

    def test_nested_wiki_uses_inherited_git_treatment_at_the_root(self):
        self.bind('local-only')
        (self.root / 'AGENTS.md').write_text('# Tracked root instructions\n')
        self.git('add', 'AGENTS.md')
        index = (self.root / '.git/index').read_bytes()
        code, result, error = self.command('wiki', 'prepare')
        self.assertEqual(code, 0, error)
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['mode'], 'local-only')
        self.assertEqual(Path(result['wiki_root']), self.root.resolve())
        self.assertEqual(result['tracked_paths'], ['AGENTS.md'])
        self.assertEqual(self.git('check-ignore', '--quiet', 'openwiki/quickstart.md', check=False).returncode, 0)
        self.assertEqual(self.git('check-ignore', '--quiet', 'other/openwiki/quickstart.md', check=False).returncode, 1)
        self.assertEqual((self.root / '.git/index').read_bytes(), index)
        self.assertFalse((self.root / '.agents/config.json').exists())
        self.bind('local', '--replace-binding')
        self.assertEqual(self.git('check-ignore', '--quiet', 'openwiki/quickstart.md', check=False).returncode, 1)

    def test_nested_wiki_protects_shared_exclusions_even_without_a_project_block(self):
        self.existing_project_ignore_source()
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Base')
        peer = self.project_ignore_checkout.parent / 'peer'
        self.git('worktree', 'add', '--detach', str(peer), 'HEAD')
        other = peer / 'services/app/.agents/config.json'
        other.parent.mkdir()
        config = self.target / '.agents/config.json'
        other.write_bytes(config.read_bytes())
        code, _, error = self.command('wiki', 'prepare')
        self.assertEqual(code, 0, error)
        original = self.exclude.read_bytes()
        self.assertIn(b'/openwiki/', original)
        self.assertNotIn(b'/services/app/', original)

        code, _, error = self.command('bind', '--mode', 'local', '--replace-binding')
        self.assertEqual(code, 2, error)
        self.assertIn('different configuration ownership', error)
        self.assertEqual(config.read_bytes(), other.read_bytes())
        self.assertEqual(self.exclude.read_bytes(), original)

        self.write('.agents/config.json', '{"maintenance":{"mode":"local"}}')
        code, _, error = self.command('wiki', 'prepare')
        self.assertEqual(code, 2, error)
        self.assertIn('different configuration ownership', error)
        self.assertEqual(self.exclude.read_bytes(), original)

    def test_nested_wiki_respects_the_peer_root_owner_and_ignore_rules(self):
        self.existing_project_ignore_source()
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Base')
        peer = self.project_ignore_checkout.parent / 'peer'
        self.git('worktree', 'add', '--detach', str(peer), 'HEAD')
        root_config = peer / '.agents/config.json'
        root_config.parent.mkdir()
        root_config.write_text('{"maintenance":{"mode":"local"}}')
        (peer / 'openwiki').mkdir()
        (peer / 'openwiki/new.md').write_text('Shared Wiki page')
        original = self.exclude.read_bytes()
        code, _, error = self.command('wiki', 'prepare')
        self.assertEqual(code, 2, error)
        self.assertIn('different configuration ownership', error)
        self.assertEqual(self.exclude.read_bytes(), original)
        self.assertEqual(self.git('-C', str(peer), 'check-ignore', 'openwiki/new.md', check=False).returncode, 1)

        root_config.write_text('{}')
        (peer / '.gitignore').write_text('!/openwiki/new.md\n')
        code, _, error = self.command('wiki', 'prepare')
        self.assertEqual(code, 2, error)
        self.assertIn('explicitly includes', error)
        self.assertEqual(self.exclude.read_bytes(), original)

        root_config.write_text('{"maintenance":{"mode":"local-only"}}')
        nested = peer / 'services/app/.agents/config.json'
        nested.parent.mkdir()
        nested.write_text('{"maintenance":{"mode":"local"}}')
        (peer / '.gitignore').write_text('')
        code, _, error = self.command('wiki', 'prepare')
        self.assertEqual(code, 0, error)
        self.assertEqual(self.git('-C', str(peer), 'check-ignore', 'openwiki/new.md').returncode, 0)

    def test_nested_wiki_preserves_independently_bound_git_root(self):
        self.bind('local-only')
        root_config = self.root / '.agents/config.json'
        root_config.parent.mkdir()
        root_config.write_text('{"maintenance":{"mode":"local"}}\n')
        before = self.exclude.read_bytes()
        code, _, error = self.command('wiki', 'prepare')
        self.assertEqual(code, 2)
        self.assertIn('Git root already owns', error)
        self.assertEqual(self.exclude.read_bytes(), before)

    def test_nested_wiki_repository_backup_publishes_and_restores_at_git_root(self):
        from test_project_config_repository import RepositoryGitTests

        fixture = RepositoryGitTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)

        def command(*args):
            code, result, error = self.command(*args)
            self.assertEqual(code, 0, error)
            return result

        result = self.bind('repository', '--repository', 'alice/config', '--branch', 'main', '--entry-directory', 'projects/app', '--initialize-entry')
        entry = Path(result['source'])
        command('apply')
        command('publish', '--path', 'projects/app/manifest.json', '--path', 'projects/app/files/AGENTS.md',
                '--path', 'projects/app/files/.agents/config.json', '--path', 'projects/app/files/.agents/rules/example.md',
                '--message', 'Set up nested configuration')
        command('update')
        self.assertEqual(command('wiki', 'prepare')['status'], 'ready')
        root_wiki = self.root / 'openwiki'
        root_wiki.mkdir()
        (root_wiki / 'quickstart.md').write_text('# Root wiki\n')
        (self.root / 'AGENTS.md').write_text('# Root instructions\n')
        (self.root / 'business.txt').write_text('Preserve\n')
        self.assertEqual(self.command('wiki', 'save', '--file', 'business.txt')[0], 2)
        (root_wiki / '.run.json').write_text('{}')
        self.assertEqual(self.command('wiki', 'save')[0], 2)
        (root_wiki / '.run.json').unlink()
        plan = command('wiki', 'save', '--file', 'AGENTS.md')
        self.assertEqual(plan['status'], 'planned')
        self.assertFalse((entry / 'wiki').exists())
        (root_wiki / 'quickstart.md').write_text('# Changed after review\n')
        save = ['wiki', 'save', '--file', 'AGENTS.md', '--accept-plan', plan['plan_fingerprint']]
        code, _, error = self.command(*save)
        self.assertEqual(code, 2)
        self.assertIn('reviewed adoption plan changed', error)
        self.assertFalse((entry / 'wiki').exists())
        (root_wiki / 'quickstart.md').write_text('# Root wiki\n')
        saved = command(*save)
        self.assertEqual(saved['source_changes'], plan['source_changes'])
        self.assertEqual((entry / 'files/AGENTS.md').read_text(), '# Project\n')
        self.assertEqual((entry / 'wiki/files/AGENTS.md').read_text(), '# Root instructions\n')
        self.assertFalse((self.root / '.agents/config.json').exists())
        self.assertFalse((self.target / 'openwiki').exists())
        source_page = entry / 'wiki/files/openwiki/quickstart.md'
        source_page.write_text('# Independent backup edit\n')
        code, _, error = self.command('wiki', 'save')
        self.assertEqual(code, 2)
        self.assertIn('backup changed since its last application', error)
        self.assertEqual(source_page.read_text(), '# Independent backup edit\n')
        source_page.write_text('# Root wiki\n')
        self.assertEqual(set(saved['source_changes']), {
            'projects/app/wiki/manifest.json', 'projects/app/wiki/files/AGENTS.md',
            'projects/app/wiki/files/openwiki/quickstart.md',
        })
        scope = ['--message', 'Back up OpenWiki']
        for path in saved['source_changes']:
            scope.extend(['--path', path])
        self.assertEqual(self.command('publish', *scope)[0], 2)
        plan_path = self.root / 'publication-plan.json'
        plan_path.write_text(json.dumps(plan), encoding='utf-8')
        target_page = root_wiki / 'quickstart.md'
        for path in (source_page, target_page):
            path.write_text('# Changed after saving\n')
        publish = ['wiki', 'publish', '--plan', str(plan_path), '--message', 'Back up OpenWiki']
        code, _, error = self.command(*publish)
        self.assertEqual(code, 2)
        self.assertIn('publication file changed after adoption was reviewed', error)
        for path in (source_page, target_page):
            path.write_text('# Root wiki\n')
        published = command(*publish)
        self.assertEqual(fixture.git(fixture.remote, 'rev-parse', 'main'), published['commit'])
        self.assertEqual(self.command('publish', '--commit', published['commit'])[0], 2)
        self.assertTrue(command('wiki', 'publish', '--plan', str(plan_path), '--commit', published['commit'])['published'])
        (root_wiki / 'quickstart.md').unlink()
        report = command('wiki', 'prepare')
        self.assertEqual(report['status'], 'needs-choice')
        self.assertEqual(report['changes'], ['openwiki/quickstart.md'])
        self.assertFalse((root_wiki / 'quickstart.md').exists())
        self.assertEqual(self.command('wiki', 'prepare', '--accept-existing', '')[0], 2)
        self.assertEqual(command('wiki', 'prepare', '--accept-existing', report['fingerprint'])['status'], 'ready')
        self.assertEqual((root_wiki / 'quickstart.md').read_text(), '# Root wiki\n')
        self.assertEqual((self.root / 'business.txt').read_text(), 'Preserve\n')
        self.assertEqual(command('inspect')['changes'], [])
        # A historically saved short spelling and a canonical Wiki receipt are the same owner.
        target_config = self.target / '.agents/config.json'
        raw = json.loads(target_config.read_bytes())
        raw['maintenance']['repository'] = 'alice/config'
        target_config.write_text(json.dumps(raw), encoding='utf-8')
        source_config = entry / 'files/.agents/config.json'
        source_config.write_bytes(target_config.read_bytes())
        command('apply', '--accept-existing', command('inspect')['fingerprint'])
        wiki_path = self.root / '.agents/openwiki-config-sync.json'
        self.assertEqual(json.loads(wiki_path.read_bytes())['binding']['repository'],
                         'https://github.com/alice/config')
        new_binding = self.bind('repository', '--repository', 'alice/config', '--branch', 'main',
                                '--entry-directory', 'projects/app-next', '--initialize-entry', '--replace-binding')
        self.assertFalse((self.root / '.agents/openwiki-config-sync.json').exists())
        self.assertEqual((root_wiki / 'quickstart.md').read_text(), '# Root wiki\n')
        self.assertEqual((entry / 'wiki/files/openwiki/quickstart.md').read_text(), '# Root wiki\n')
        self.assertEqual(Path(command('wiki', 'prepare')['source']), Path(new_binding['source']) / 'wiki')

    def test_nested_wiki_save_accepts_optional_ignore_deletion(self):
        from test_project_config_repository import RepositoryGitTests

        fixture = RepositoryGitTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)

        def command(*args):
            code, result, error = self.command(*args)
            self.assertEqual(code, 0, error)
            return result

        result = self.bind('repository', '--repository', 'alice/config', '--branch', 'main', '--entry-directory', 'projects/app', '--initialize-entry')
        entry = Path(result['source']) / 'wiki'
        command('apply')
        command('wiki', 'prepare')
        (self.root / 'openwiki').mkdir()
        (self.root / 'openwiki/quickstart.md').write_text('# Wiki\n')
        ignore = self.root / '.openwikiignore'
        ignore.write_text('private/\n')
        plan = command('wiki', 'save')
        command('wiki', 'save', '--accept-plan', plan['plan_fingerprint'])
        ignore.unlink()
        plan = command('wiki', 'save')
        self.assertEqual(plan['status'], 'planned')
        self.assertIsNone(plan['source_changes']['projects/app/wiki/files/.openwikiignore'])
        self.assertTrue((entry / 'files/.openwikiignore').exists())
        saved = command('wiki', 'save', '--accept-plan', plan['plan_fingerprint'])
        self.assertEqual(saved['status'], 'saved')
        self.assertFalse(ignore.exists())
        self.assertFalse((entry / 'files/.openwikiignore').exists())
        self.assertNotIn('.openwikiignore', json.loads((entry / 'manifest.json').read_text())['files'])
        self.assertEqual(command('wiki', 'prepare')['status'], 'ready')
        self.assertFalse(ignore.exists())

    def test_unapproved_switch_and_edited_exclude_block_refuse_before_binding_changes(self):
        self.bind('local-only')
        before = (self.target / '.agents/config.json').read_bytes()
        excluded = self.exclude.read_bytes()
        code, _, error = self.command('bind', '--mode', 'local')
        self.assertEqual(code, 2)
        self.assertIn('--replace-binding', error)
        self.assertEqual(self.exclude.read_bytes(), excluded)
        self.exclude.write_bytes(excluded.replace(b'/services/app/AGENTS.md', b'/services/app/other.md'))
        edited = self.exclude.read_bytes()
        code, _, error = self.command('bind', '--mode', 'local', '--replace-binding')
        self.assertEqual(code, 2)
        self.assertIn('block was edited', error)
        self.assertEqual((self.target / '.agents/config.json').read_bytes(), before)
        self.assertEqual(self.exclude.read_bytes(), edited)

    def test_read_only_routes_leave_excludes_unchanged_and_rule_sync_restores_them(self):
        self.bind('local-only')
        self.exclude.write_text('# User ignore\n', encoding='utf-8')
        before = self.exclude.read_bytes()
        code, _, error = self.command('inspect')
        self.assertEqual(code, 0, error)
        code, _, error = self.command('sync-project-rules', '--check')
        self.assertIn(code, (0, 1), error)
        self.assertEqual(self.exclude.read_bytes(), before)
        code, _, error = self.command('sync-project-rules')
        self.assertEqual(code, 0, error)
        self.assert_ignored('AGENTS.md')
        self.assert_ignored('.agents/config.json')
        self.assertTrue(self.exclude.read_bytes().startswith(before))

    def test_machine_only_rejects_repository_arguments_without_writes(self):
        before = (self.target / '.agents/config.json').read_bytes()
        excluded = self.exclude.read_bytes()
        code, _, error = self.command('bind', '--mode', 'local-only', '--repository', 'user/config')
        self.assertEqual(code, 2)
        self.assertIn('do not accept repository arguments', error)
        self.assertEqual((self.target / '.agents/config.json').read_bytes(), before)
        self.assertEqual(self.exclude.read_bytes(), excluded)

    def test_exclusion_check_failure_is_reported_without_writing(self):
        from project_config import project_configuration_cli as cli
        self.bind('local-only')
        before = self.exclude.read_bytes()
        with mock.patch.object(cli, 'sync_git_exclusions', side_effect=OSError('exclude is read-only')):
            code, _, error = self.command('sync-project-rules')
        self.assertEqual(code, 2)
        self.assertIn('exclude is read-only', error)
        self.assertEqual(self.exclude.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
