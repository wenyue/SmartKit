from __future__ import annotations

import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'runtime'), str(ROOT / 'skills/maintain-project-config/scripts')]

from project_config import project_configuration as config
from project_config import transaction
from project_state import config_backup as backup

MIGRATIONS = ROOT / 'skills/setup-project-agents/references/migrations'
LOCK = '.agents/smartkit.lock.json'


class ConfigLockMigrationTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / 'project'
        self.entry = Path(temp.name) / 'checkout/app'
        for root in (self.target, self.entry / 'files'):
            (root / '.agents').mkdir(parents=True)
        self.binding = {'mode': 'repository', 'repository': 'user/config',
                        'branch': 'main', 'entryDirectory': 'app'}
        self.config = self.target / config.CONFIG
        self.config.write_bytes(config._json({'maintenance': self.binding}))
        self.local_lock = self.target / LOCK
        self.local_lock.write_bytes(b'project state')
        self.stored_lock = self.entry / 'files' / LOCK
        self.stored_lock.write_bytes(b'original backup')
        self.manifest = self.entry / 'manifest.json'
        self.receipt = self.target / backup.SYNC_PATH
        self.record_snapshot(self.binding)
        patcher = mock.patch.object(config, 'entry_root', return_value=self.entry)
        patcher.start()
        self.addCleanup(patcher.stop)
        migration = runpy.run_path(str(MIGRATIONS / '1_3_0.py'))
        self.migrate = migration['migrate_folders']
        self.bind = migration['migrate_binding']

    def record_snapshot(self, binding: dict) -> None:
        files = {LOCK: self.stored_lock.read_bytes(), str(config.CONFIG): self.config.read_bytes()}
        (self.entry / 'files' / config.CONFIG).write_bytes(files[str(config.CONFIG)])
        manifest = {'files': sorted(files), 'directories': []}
        self.manifest.write_bytes(config._json(manifest))
        self.receipt.write_bytes(config._json({
            'binding': binding, 'source': str(self.entry), 'automatic': True,
            'sourceFingerprint': backup.fingerprint(manifest, files),
            'sourceManifest': manifest, 'appliedPaths': sorted(files),
        }))

    def test_only_migration_accepts_old_lock_and_keeps_both_copies(self) -> None:
        for read, args in ((backup.read_backup, (self.entry,)), (backup.read_receipt, (self.target, self.binding))):
            with self.assertRaisesRegex(ValueError, 'not a configuration backup path'):
                read(*args)
        original = self.receipt.read_bytes()
        plan = self.migrate(self.target, None)
        self.assertEqual(plan['removed_from_scope'], [LOCK])
        self.assertEqual(plan['target_paths'], [str(backup.SYNC_PATH)])
        self.assertEqual(plan['paths'], ['manifest.json'])
        self.assertEqual(self.receipt.read_bytes(), original)
        self.stored_lock.write_bytes(b'changed backup')
        with self.assertRaisesRegex(ValueError, 'preview no longer matches'):
            self.migrate(self.target, plan['fingerprint'])
        plan = self.migrate(self.target, None)
        self.assertEqual(self.migrate(self.target, plan['fingerprint'])['status'], 'migrated')
        state = backup.read_receipt(self.target, self.binding)
        self.assertEqual(state['sourceFingerprint'], json.loads(original)['sourceFingerprint'])
        self.assertEqual(state['appliedPaths'], [str(config.CONFIG)])
        self.assertEqual(state['sourceManifest'], {'files': [str(config.CONFIG)], 'directories': []})
        self.assertTrue(state['automatic'])
        self.assertEqual(config.inspect(self.target)['changes'], [])
        self.assertTrue(config.apply(self.target)['applied'])
        self.assertTrue(config.apply(self.target)['skipped'])
        self.assertEqual(self.migrate(self.target, None)['status'], 'already-migrated')
        self.assertEqual(self.local_lock.read_bytes(), b'project state')
        self.assertEqual(self.stored_lock.read_bytes(), b'changed backup')

    def test_lock_alone_does_not_select_other_project_files_or_create_a_receipt(self) -> None:
        self.manifest.write_bytes(config._json({'files': [LOCK], 'directories': []}))
        self.receipt.unlink()
        (self.target / '.agents/private.md').write_bytes(b'keep local')
        plan = self.migrate(self.target, None)
        self.assertEqual(plan['scope'], {'files': [], 'directories': []})
        self.assertEqual(plan['target_paths'], [])
        self.migrate(self.target, plan['fingerprint'])
        self.assertFalse(self.receipt.exists())
        self.assertFalse((self.entry / 'files/.agents/private.md').exists())
        self.assertEqual(config.inspect(self.target)['changes'], [])

    def test_current_backup_needs_only_receipt_cleanup_and_preserves_edits(self) -> None:
        current = config._json({'files': [], 'directories': ['.agents']})
        self.manifest.write_bytes(current)
        (self.target / '.agents/local.md').write_bytes(b'local')
        plan = self.migrate(self.target, None)
        self.assertEqual(plan['paths'], [])
        receipt = json.loads(self.receipt.read_bytes())
        receipt['automatic'] = False
        self.receipt.write_bytes(config._json(receipt))
        with self.assertRaisesRegex(ValueError, 'preview no longer matches'):
            self.migrate(self.target, plan['fingerprint'])
        plan = self.migrate(self.target, None)
        self.migrate(self.target, plan['fingerprint'])
        self.assertFalse(backup.read_receipt(self.target, self.binding)['automatic'])
        self.assertEqual(self.manifest.read_bytes(), current)
        self.assertEqual(config.inspect(self.target)['changes'], ['.agents/local.md'])
        self.assertFalse((self.entry / 'files/.agents/local.md').exists())

    def test_interrupted_receipt_update_resumes_without_reapplying_backup(self) -> None:
        original = self.receipt.read_bytes()
        plan = self.migrate(self.target, None)
        replace = transaction._replace

        def refuse_receipt(src, dest, **kwargs):
            if Path(dest).name == self.receipt.name:
                raise PermissionError('receipt is read-only')
            replace(src, dest, **kwargs)

        with mock.patch.object(transaction, '_replace', side_effect=refuse_receipt):
            with self.assertRaisesRegex(ValueError, 'backup migrated but receipt update failed'):
                self.migrate(self.target, plan['fingerprint'])
        self.assertEqual(self.receipt.read_bytes(), original)
        self.assertNotIn(LOCK, backup.read_backup(self.entry)[1])
        retry = self.migrate(self.target, None)
        self.assertEqual(retry['paths'], [])
        self.migrate(self.target, retry['fingerprint'])
        self.assertEqual(config.inspect(self.target)['changes'], [])

    def test_migration_rejects_unrelated_receipt_errors_before_writing(self) -> None:
        original = self.manifest.read_bytes()
        receipt = json.loads(self.receipt.read_bytes())
        receipt['appliedPaths'].append(str(backup.WIKI_SYNC_PATH))
        self.receipt.write_bytes(config._json(receipt))
        with self.assertRaisesRegex(ValueError, 'openwiki-config-sync'):
            self.migrate(self.target, None)
        self.assertEqual(self.manifest.read_bytes(), original)

    def test_binding_upgrade_still_proves_original_lock_before_folder_migration(self) -> None:
        old = dict(self.binding)
        old['entry'] = old.pop('entryDirectory')
        self.config.write_bytes(config._json({'maintenance': old}))
        self.record_snapshot(old)
        current = {**self.binding, 'repository': 'https://github.com/user/config'}
        (self.entry / 'files' / config.CONFIG).write_bytes(config._json({'maintenance': current}))
        with mock.patch.object(config.repository, 'open_checkout', return_value=self.entry.parent):
            plan = self.bind(self.target, 'app', None, git_root=None)
            self.stored_lock.write_bytes(b'edited')
            with self.assertRaisesRegex(ValueError, 'agreed baseline'):
                self.bind(self.target, 'app', plan['fingerprint'], git_root=None)
            self.stored_lock.write_bytes(b'original backup')
            self.bind(self.target, 'app', plan['fingerprint'], git_root=None)
            self.assertEqual(self.bind(self.target, 'app', None, git_root=None)['status'], 'already-migrated')
        with self.assertRaisesRegex(ValueError, 'migration preview no longer matches'):
            self.migrate(self.target, plan['fingerprint'])
        plan = self.migrate(self.target, None)
        self.migrate(self.target, plan['fingerprint'])
        self.assertEqual(config.inspect(self.target)['changes'], [])
        self.assertEqual(self.local_lock.read_bytes(), b'project state')
