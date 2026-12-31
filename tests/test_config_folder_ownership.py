from __future__ import annotations

import argparse
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'runtime'), str(ROOT / 'skills/maintain-project-config/scripts')]

from project_config import project_configuration as config
from project_config import project_configuration_cli as cli
from project_state import config_backup as backup
from project_state.catalog import load_catalog


class ConfigFolderOwnershipTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / 'project'
        self.target = self.repo / 'services/app'
        self.target.mkdir(parents=True)
        self.entry = self.root / 'entry'
        self.entry.mkdir()
        self.git('init', '--quiet')
        self.binding = {'mode': 'repository', 'repository': 'user/config',
                        'branch': 'main', 'entryDirectory': 'app'}
        self.write(self.target, '.agents/config.json', json.dumps({'maintenance': self.binding}))
        patcher = mock.patch.object(config, 'entry_root', return_value=self.entry)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def write(root, relative, content):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        return path

    def git(self, *args, check=True):
        return subprocess.run(['git', '-C', str(self.repo), *args], capture_output=True,
                              check=check, text=True)

    def ignored(self, relative):
        return self.git('check-ignore', '--quiet', '--', relative, check=False).returncode == 0

    def test_directory_backup_restore_and_ignore_share_scope(self):
        for path in ('AGENTS.md', '.agents/rules/project.md', '.cursor/cli.json', '.cursor/rules/base.md',
                     '.github/agents/agent.md', '.github/instructions/rule.instructions.md',
                     '.github/workflows/build.yml', 'main.go'):
            self.write(self.target, path, path)
        lock = self.write(self.target, '.agents/smartkit.lock.json', 'keep local')
        wiki_receipt = self.write(self.target, '.agents/openwiki-config-sync.json', 'keep local')
        config.initialize_entry(self.target, self.entry, [])
        manifest, files = backup.read_backup(self.entry)
        self.assertEqual(manifest, {'files': ['AGENTS.md'],
                                   'directories': ['.agents', '.cursor', '.github/agents', '.github/instructions']})
        self.assertNotIn('.agents/smartkit.lock.json', files)
        self.assertNotIn('.agents/openwiki-config-sync.json', files)
        self.assertNotIn('.github/workflows/build.yml', files)

        # Replace the old generated ignore block without touching manual rules or the index.
        exclude = self.repo / '.git/info/exclude'
        exclude.write_text('/manual-ignore\n', encoding='utf-8')
        cli.exclude_local(self.target, ['.cursor/cli.json'])
        self.git('add', 'services/app/.cursor/rules/base.md')
        index = (self.repo / '.git/index').read_bytes()
        self.assertEqual(cli.sync_git_exclusions(self.target, load_catalog(ROOT)), ['.cursor/rules/base.md'])
        patterns = exclude.read_text(encoding='utf-8')
        self.assertIn('/manual-ignore\n', patterns)
        self.assertIn('/services/app/.cursor/\n', patterns)
        self.assertNotIn('/services/app/.cursor/cli.json\n', patterns)
        cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        self.assertEqual(exclude.read_text(encoding='utf-8'), patterns)
        self.assertEqual((self.repo / '.git/index').read_bytes(), index)
        self.assertFalse(self.ignored('services/app/.cursor/rules/base.md'))
        self.assertFalse(self.ignored('services/other/.cursor/new.md'))
        self.assertFalse(self.ignored('services/app/.github/workflows/build.yml'))
        self.assertTrue(self.ignored('services/app/.github/instructions/later.instructions.md'))
        self.assertFalse(self.ignored('services/app/main.go'))
        self.assertFalse(self.ignored('AGENTS.md'))
        self.assertTrue(self.ignored('services/app/AGENTS.md'))

        config.apply(self.target)
        extra = self.write(self.target, '.cursor/new.md', 'new under existing owner')
        self.assertTrue(self.ignored('services/app/.cursor/new.md'))
        config.adopt(self.target, [], all_paths=True)
        config.apply(self.target)
        self.assertIn('.cursor/new.md', backup.read_backup(self.entry)[1])
        extra.unlink()
        selected = config.inspect(self.target)['fingerprint']
        config.apply(self.target, accept_existing=selected)
        self.assertEqual(extra.read_text(encoding='utf-8'), 'new under existing owner')
        self.assertEqual(lock.read_text(encoding='utf-8'), 'keep local')
        self.assertEqual(wiki_receipt.read_text(encoding='utf-8'), 'keep local')

    def test_rejects_symlink_and_overlap(self):
        self.write(self.target, '.cursor/rule.md', 'a rule')
        link = self.target / '.cursor/link.md'
        try:
            link.symlink_to(self.root / 'outside')
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        with self.assertRaisesRegex(ValueError, 'select complete configuration directories'):
            backup.selected_manifest(self.target, ['.cursor/rule.md'])
        with self.assertRaisesRegex(ValueError, 'symlink'):
            backup.collect(self.target, {'files': [], 'directories': ['.cursor']})
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            backup.manifest_paths({'files': ['.Cursor/rule.md'], 'directories': ['.cursor']})
        with self.assertRaisesRegex(ValueError, 'not a configuration directory'):
            backup.scope_manifest([], ['.github'])

    def linked_tree(self):
        self.git('-c', 'user.name=Synthetic', '-c', 'user.email=test@example.invalid',
                 'commit', '--allow-empty', '-qm', 'fixture')
        peer = self.root / 'peer'
        self.git('worktree', 'add', '--detach', str(peer))
        return peer

    def test_partial_snapshot_keeps_local_state_private(self):
        self.write(self.target, 'AGENTS.md', 'personal')
        config.initialize_entry(self.target, self.entry, ['AGENTS.md'])
        cli.exclude_local(self.target, ['.agents/'])
        config.apply(self.target)
        cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        for path in (config.CONFIG, *backup.LOCAL_STATE):
            self.assertTrue(self.ignored('services/app/' + str(path)), path)
        self.assertFalse(self.ignored('services/app/.agents/unselected.md'))
        self.assertEqual(set(backup.read_backup(self.entry)[1]), {'AGENTS.md'})

    def test_peer_cannot_drop_exclusions_for_kept_settings(self):
        peer = self.linked_tree() / 'services/app'
        self.write(peer, '.agents/config.json', json.dumps({'maintenance': self.binding}))
        self.write(peer, '.cursor/cli.json', 'private')
        config.initialize_entry(peer, self.entry, ['.agents', '.cursor'])
        config.apply(peer, host_settings='keep')
        catalog = load_catalog(ROOT)
        cli.sync_git_exclusions(peer, catalog)
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[".agents"]}')
        with self.assertRaisesRegex(ValueError, 'linked worktree.*host settings'):
            cli.sync_git_exclusions(self.target, catalog)
        self.git('-C', str(peer), 'check-ignore', '--quiet', '.cursor/cli.json')
        cli.sync_git_exclusions(peer, catalog)
        self.assertTrue(self.ignored('services/app/.cursor/cli.json'))
        self.assertFalse(self.ignored('services/app/.cursor/other.json'))

    def test_retired_directory_cannot_mask_a_peer_inclusion_of_private_settings(self):
        peer = self.linked_tree() / 'services/app'
        self.write(peer, '.agents/config.json', json.dumps({'maintenance': self.binding}))
        for project in (self.target, peer):
            self.write(project, '.cursor/cli.json', 'private')
        config.initialize_entry(self.target, self.entry, ['.agents', '.cursor'])
        config.apply(self.target, host_settings='keep')
        catalog = load_catalog(ROOT)
        cli.sync_git_exclusions(self.target, catalog)
        exclude = self.repo / '.git/info/exclude'
        before = exclude.read_bytes()
        self.write(self.entry, 'manifest.json', '{"files":[],"directories":[".agents"]}')
        for project in (self.target, peer):
            with self.subTest(project=project):
                rule = self.write(project, '.gitignore', '!/.cursor/cli.json\n')
                with self.assertRaisesRegex(ValueError, 'explicitly includes'):
                    cli.sync_git_exclusions(self.target, catalog)
                self.assertEqual(exclude.read_bytes(), before)
                rule.unlink()

    def test_tracked_file_does_not_unprotect_linked_tree(self):
        peer = self.linked_tree() / 'services/app'
        self.write(peer, '.agents/config.json', json.dumps({'maintenance': self.binding}))
        for project in (peer, self.target):
            self.write(project, 'AGENTS.md', 'personal')
        config.initialize_entry(self.target, self.entry, ['AGENTS.md'])
        catalog = load_catalog(ROOT)
        cli.sync_git_exclusions(peer, catalog)
        self.git('add', '-f', 'services/app/AGENTS.md')
        self.assertEqual(cli.sync_git_exclusions(self.target, catalog), ['AGENTS.md'])
        self.git('-C', str(peer), 'check-ignore', '--quiet', 'AGENTS.md')
        self.assertFalse(self.ignored('services/app/AGENTS.md'))

    def test_explicit_inclusion_of_child_blocks_directory_exclusion(self):
        self.write(self.target, '.cursor/cli.json', '{}')
        config.initialize_entry(self.target, self.entry, ['.cursor'])
        self.write(self.target, '.cursor/rules/base.md', 'private')
        exclude = self.repo / '.git/info/exclude'
        before = exclude.read_bytes()
        for child in ('cli.json', 'rules/'):
            with self.subTest(child=child):
                self.write(self.target, '.gitignore', f'!/.cursor/{child}\n')
                with self.assertRaisesRegex(ValueError, 'explicitly includes configuration path.*cursor/'):
                    cli.sync_git_exclusions(self.target, load_catalog(ROOT))
                self.assertEqual(exclude.read_bytes(), before)

    def test_ordinary_saves_refuse_inclusions_before_changing_the_backup(self):
        self.write(self.target, 'AGENTS.md', 'original')
        config.initialize_entry(self.target, self.entry, ['AGENTS.md'])
        config.apply(self.target)
        self.write(self.target, '.cursor/cli.json', '{}')
        self.write(self.target, '.gitignore', '!/.cursor/\n')
        parser = argparse.ArgumentParser()
        cli.add_arguments(parser)
        before = backup.read_backup(self.entry)
        exclude = self.repo / '.git/info/exclude'
        original = exclude.read_bytes()

        def refused(command, *options):
            args = parser.parse_args([command, '--target', str(self.target), *options])
            with redirect_stderr(io.StringIO()) as error, redirect_stdout(io.StringIO()):
                self.assertEqual(cli.run(args), 2)
            self.assertIn('explicitly includes configuration path', error.getvalue())
            self.assertEqual(backup.read_backup(self.entry), before)
            self.assertFalse((self.entry / 'files/.cursor').exists())
            self.assertEqual(exclude.read_bytes(), original)

        refused('adopt', '--file', '.cursor')
        self.write(self.target, '.gitignore', '!/AGENTS.md\n')
        self.write(self.target, 'AGENTS.md', 'edited')
        plan = config.reconcile(self.target, adopt_local=True)
        refused('reconcile', '--adopt-local', '--accept-plan', plan['plan_fingerprint'])

    def test_peer_inclusion_blocks_shared_exclusions_and_adoption(self):
        peer = self.linked_tree() / 'services/app'
        self.write(peer, '.agents/config.json', json.dumps({'maintenance': self.binding}))
        self.write(peer, '.gitignore', '!/.cursor/\n')
        self.write(self.target, '.cursor/cli.json', '{}')
        config.initialize_entry(self.target, self.entry, ['.cursor'])
        exclude = self.repo / '.git/info/exclude'
        before = exclude.read_bytes()
        with self.assertRaisesRegex(ValueError, 'explicitly includes configuration path'):
            cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        self.assertFalse((peer / '.cursor').exists())
        self.write(peer, '.cursor/cli.json', '{}')
        self.write(self.target, '.cursor/cli.json', 'edited')
        parser = argparse.ArgumentParser()
        cli.add_arguments(parser)
        args = parser.parse_args(['adopt', '--target', str(self.target), '--file', '.cursor'])
        with redirect_stderr(io.StringIO()) as error:
            self.assertEqual(cli.run(args), 2)
        self.assertIn('explicitly includes configuration path', error.getvalue())
        self.assertEqual(backup.read_backup(self.entry)[1]['.cursor/cli.json'], b'{}')
        self.assertEqual(exclude.read_bytes(), before)

        # The current branch's .gitignore cannot protect another worktree.
        (peer / '.gitignore').unlink()
        self.write(self.target, '.gitignore', '/.cursor/\n')
        cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        self.git('-C', str(peer), 'check-ignore', '--quiet', '.cursor/cli.json')

    def test_first_root_wiki_save_protects_new_scope(self):
        peer = self.linked_tree()
        for root in (peer, self.repo):
            self.write(root, '.agents/config.json', json.dumps({'maintenance': self.binding}))
        config.initialize_entry(self.repo, self.entry, ['.agents'])
        parser = argparse.ArgumentParser()
        cli.add_arguments(parser)

        def wiki(phase, *options):
            args = parser.parse_args(['wiki', phase, '--target', str(self.repo), *options])
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.run(args), 0)
            return json.loads(output.getvalue())

        wiki('prepare')
        self.write(self.repo, 'openwiki/index.md', 'new')
        self.write(self.repo, '.openwikiignore', 'foo')
        plan = wiki('save')
        rule = self.write(self.repo, '.gitignore', '!/openwiki/index.md\n')
        before = backup.read_backup(self.entry)
        args = parser.parse_args(['wiki', 'save', '--target', str(self.repo), '--accept-plan', plan['plan_fingerprint']])
        with redirect_stderr(io.StringIO()) as error:
            self.assertEqual(cli.run(args), 2)
        self.assertIn('explicitly includes configuration path', error.getvalue())
        self.assertEqual(backup.read_backup(self.entry), before)
        rule.unlink()
        self.assertEqual(wiki('save', '--accept-plan', plan['plan_fingerprint'])['status'], 'saved')
        self.assertTrue(self.ignored('openwiki/index.md'))
        self.assertTrue(self.ignored('.openwikiignore'))

    def test_linked_tree_cannot_apply_conflicting_ignore_policy(self):
        peer = self.linked_tree()
        self.write(peer, 'services/app/.agents/config.json', '{"maintenance":{"mode":"local"}}')
        config.initialize_entry(self.target, self.entry, [])
        exclude = self.repo / '.git/info/exclude'
        before = exclude.read_bytes()
        with self.assertRaisesRegex(ValueError, 'linked worktree has different configuration ownership'):
            cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        self.assertEqual(exclude.read_bytes(), before)

    def test_linked_personal_trees_require_identical_scope_before_writing(self):
        peer = self.linked_tree()
        rel = peer / 'services/app'
        self.write(rel, '.agents/config.json', json.dumps({'maintenance': {**self.binding, 'entryDirectory': 'other'}}))
        self.write(self.target, '.cursor/cli.json', '{}')
        self.write(rel, '.codex/config.toml', '')
        other = self.root / 'other-backup'
        other.mkdir()
        config.initialize_entry(self.target, self.entry, ['.cursor'])
        config.initialize_entry(rel, other, ['.codex'])
        catalog = load_catalog(ROOT)
        self.assertEqual(cli.sync_git_exclusions(self.target, catalog), [])
        exclude = self.repo / '.git/info/exclude'
        before = exclude.read_bytes()
        with mock.patch.object(config, 'entry_root', side_effect=lambda path: self.entry if path == self.target else other):
            with self.assertRaisesRegex(ValueError, 'linked worktree has different configuration scope'):
                cli.sync_git_exclusions(rel, catalog)
            self.assertEqual(exclude.read_bytes(), before)
            self.assertTrue(self.ignored('services/app/.cursor/cli.json'))
            self.write(other, 'manifest.json', json.dumps({'files': [], 'directories': ['.cursor']}))
            self.assertEqual(cli.sync_git_exclusions(rel, catalog), [])
            self.assertEqual(exclude.read_bytes(), before)

    def test_unreadable_linked_binding_cannot_replace_shared_exclusions(self):
        peer = self.linked_tree()
        peer_config = peer / 'services/app/.agents/config.json'
        peer_config.parent.mkdir(parents=True)
        try:
            peer_config.symlink_to(peer_config.with_name('missing.json'))
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        self.write(self.target, '.codex/config.toml', '')
        config.initialize_entry(self.target, self.entry, ['.codex'])
        cli.exclude_local(self.target, ['.cursor/'], replace=True)
        exclude = self.repo / '.git/info/exclude'
        before = exclude.read_bytes()
        with self.assertRaisesRegex(ValueError, 'cannot verify linked worktree configuration.*symlink'):
            cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        self.assertEqual(exclude.read_bytes(), before)
        peer_config.unlink()
        self.assertEqual(cli.sync_git_exclusions(self.target, load_catalog(ROOT)), [])
        self.assertIn('/services/app/.codex/\n', exclude.read_text(encoding='utf-8'))

    def test_git_ignore_refuses_negative_rule_and_symlink_without_writing(self):
        self.write(self.target, '.cursor/cli.json', '{}')
        config.initialize_entry(self.target, self.entry, ['.cursor'])
        exclude = self.repo / '.git/info/exclude'
        before = exclude.read_bytes()
        rules = self.write(self.target, '.gitignore', '!/.cursor/\n')
        with self.assertRaisesRegex(ValueError, 'existing Git rule explicitly includes configuration path'):
            cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        self.assertEqual(exclude.read_bytes(), before)
        self.assertEqual(rules.read_text(encoding='utf-8'), '!/.cursor/\n')
        self.assertFalse(self.ignored('services/app/.cursor/cli.json'))
        rules.unlink()
        directory = self.target / '.cursor'
        outside = self.root / 'outside-config'
        directory.rename(outside)
        try:
            directory.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            cli.sync_git_exclusions(self.target, load_catalog(ROOT))
        self.assertEqual(exclude.read_bytes(), before)

    def test_apply_refuses_git_ignore_conflict_before_restoring_or_recording_receipt(self):
        original = self.write(self.target, '.cursor/cli.json', 'original')
        config.initialize_entry(self.target, self.entry, ['.cursor'])
        config.apply(self.target)
        self.write(self.entry, 'files/.cursor/cli.json', 'restored')
        self.write(self.target, '.gitignore', '!/.cursor/\n')
        receipt = self.target / backup.SYNC_PATH
        exclude = self.repo / '.git/info/exclude'
        before = {path: path.read_bytes() for path in (original, receipt, exclude)}
        fingerprint = config.inspect(self.target)['fingerprint']
        parser = argparse.ArgumentParser()
        cli.add_arguments(parser)
        args = parser.parse_args(['apply', '--target', str(self.target), '--accept-existing', fingerprint])
        with redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(cli.run(args), 2)
        self.assertIn('existing Git rule explicitly includes configuration path', stderr.getvalue())
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_apply_rolls_back_when_git_can_only_match_a_new_directory_after_restore(self):
        original = self.write(self.target, '.cursor/cli.json', 'original')
        config.initialize_entry(self.target, self.entry, ['.cursor'])
        config.apply(self.target)
        self.write(self.target, '.gitignore', '!/.cursor/\n')
        original.unlink()
        original.parent.rmdir()
        receipt = self.target / backup.SYNC_PATH
        exclude = self.repo / '.git/info/exclude'
        binding_file = self.target / config.CONFIG
        prior = {path: path.read_bytes() for path in (receipt, exclude, binding_file)}
        fingerprint = config.inspect(self.target)['fingerprint']
        parser = argparse.ArgumentParser()
        cli.add_arguments(parser)
        args = parser.parse_args(['apply', '--target', str(self.target), '--accept-existing', fingerprint])
        with redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(cli.run(args), 2)
        self.assertIn('existing Git rule explicitly includes configuration path', stderr.getvalue())
        self.assertFalse(original.parent.exists())
        self.assertEqual({path: path.read_bytes() for path in prior}, prior)

    def test_migration_previews_complete_scope_and_refuses_raced_bytes(self):
        selected = self.write(self.target, '.cursor/cli.json', 'previous')
        self.write(self.entry, 'manifest.json', json.dumps({'files': ['.cursor/cli.json'], 'directories': []}))
        self.write(self.entry, 'files/.cursor/cli.json', 'previous')
        added = self.write(self.target, '.cursor/rules/new.md', 'new')
        migrate = runpy.run_path(str(ROOT / 'skills/setup-project-agents/references/migrations/1_3_0.py'))['migrate_folders']
        with self.assertRaisesRegex(ValueError, 'migrate this backup'):
            config.inspect(self.target)
        plan = migrate(self.target, None)
        self.assertEqual(plan['scope'], {'files': [], 'directories': ['.cursor']})
        self.assertEqual(plan['added_to_scope'], ['.cursor/rules/new.md'])
        self.assertFalse((self.entry / 'files/.cursor/rules/new.md').exists())
        added.write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'preview no longer matches'):
            migrate(self.target, plan['fingerprint'])
        selected.write_text('different', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'local and backed-up configuration differ'):
            migrate(self.target, None)
        selected.write_text('previous', encoding='utf-8')
        plan = migrate(self.target, None)
        self.assertEqual(migrate(self.target, plan['fingerprint'])['status'], 'migrated')
        self.assertEqual(config.inspect(self.target)['changes'], [])
        self.assertEqual(migrate(self.target, None)['status'], 'already-migrated')
