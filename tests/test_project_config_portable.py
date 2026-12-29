from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/maintain-project-config/scripts'))

from project_config import portable
from project_config.project_rules import synchronize_project_rules
from project_config.discovery import discover_project_skills
from project_state.catalog import load_catalog


NAME = 'demo/portable'
ENTRY = PurePosixPath('projects/web')
RULE = '.agents/rules/navigation.md'
OTHER = '.agents/rules/local.md'
SKILL = '.agents/skills/manual-help/SKILL.md'
INERT = '.agents/portable-docs/skills/manual-help/SKILL.md'
CONFIG = '.agents/config.json'


class PortableConfigTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.source, self.checkout, self.target = (self.root / name for name in ('source', 'public', 'web'))
        for path in (self.source, self.checkout, self.target):
            path.mkdir()
            self.git(path, 'init', '-q')
        self.git(self.checkout, 'remote', 'add', 'origin', 'https://github.com/' + NAME + '.git')
        self.write(self.source, RULE, '# Navigation\nUse the current tab.\n')
        self.write(self.source, SKILL, '---\nname: manual-help\ndescription: Help\n---\n# Manual reference\n')
        self.write(self.target, OTHER, '# Local rule\nKeep existing project guidance.\n')
        self.write(self.target, CONFIG, '{"maintenance":{"mode":"local"}}\n')
        self.write(self.target, 'AGENTS.md', '# Agent entry\n\n## Independent section\nKeep me.\n')
        synchronize_project_rules(ROOT, self.target, check_only=False)
        self.original_run = portable.repository._run
        github = mock.patch.object(portable.repository, '_run', side_effect=self.github)
        github.start()
        self.addCleanup(github.stop)

    def github(self, args, **kwargs):
        if args[0] == 'git':
            return self.original_run(args, **kwargs)
        return subprocess.CompletedProcess(args, 0, self.github_response(args), '')

    def github_response(self, args):
        endpoint = args[-1]
        self.assertEqual(args[:2], ('gh', 'api'))
        if endpoint == 'user':
            return json.dumps({'login': 'demo'})
        if endpoint == 'repos/' + NAME:
            return json.dumps({'full_name': NAME, 'private': False, 'visibility': 'public',
                               'owner': {'type': 'User', 'login': 'demo'}})
        prefix = 'repos/' + NAME + '/git/commits/'
        self.assertTrue(endpoint.startswith(prefix))
        commit = endpoint[len(prefix):]
        tree = self.git(self.checkout, 'rev-parse', commit + '^{tree}').strip()
        return json.dumps({'sha': commit, 'tree': {'sha': tree}})

    def git(self, root, *args):
        return subprocess.check_output(('git', '-C', str(root), *args), stderr=subprocess.PIPE).decode()

    def write(self, root, path, content):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding='utf-8')

    def export(self, paths=None, acceptance=None):
        return portable.export(self.source, self.checkout, NAME, ENTRY,
                               [RULE, SKILL] if paths is None else paths, acceptance)

    def commit(self):
        self.git(self.checkout, 'add', '--', ENTRY.as_posix())
        self.git(self.checkout, '-c', 'user.name=Synthetic', '-c', 'user.email=synthetic@example.invalid',
                 'commit', '-qm', 'Review portable entry')
        return self.git(self.checkout, 'rev-parse', 'HEAD').strip()

    def publish_fixture(self, paths=None):
        report = self.export(paths)
        self.export(paths, report['fingerprint'])
        return self.commit()

    def import_(self, commit, previous=None, acceptance=None):
        return portable.import_bundle(ROOT, self.target, self.checkout, NAME, ENTRY,
                                      commit, previous, acceptance)

    def test_real_git_export_and_import_preview_roundtrip(self):
        report = self.export()
        self.assertFalse((self.checkout / ENTRY).exists())
        self.assertFalse(report['applied'])
        self.assertIn(str(ENTRY / INERT), {change['path'] for change in report['changes']})
        self.export(acceptance=report['fingerprint'])
        commit = self.commit()
        manifest = json.loads((self.checkout / ENTRY / 'portable.json').read_bytes())
        self.assertEqual({x['path'] for x in manifest['files']}, {RULE, INERT})
        self.assertFalse((self.checkout / ENTRY / SKILL).exists())
        self.assertNotIn('description:', (self.checkout / ENTRY / INERT).read_text())
        preview = self.import_(commit)
        self.assertFalse((self.target / RULE).exists())
        self.assertIn('AGENTS.md', {change['path'] for change in preview['changes']})
        self.import_(commit, acceptance=preview['fingerprint'])
        self.assertEqual((self.target / RULE).read_bytes(), (self.source / RULE).read_bytes().replace(b'\r\n', b'\n'))
        self.assertIn(RULE, (self.target / 'AGENTS.md').read_text())
        self.assertIn(OTHER, (self.target / 'AGENTS.md').read_text())
        self.assertIn('Keep me.', (self.target / 'AGENTS.md').read_text())
        self.assertFalse((self.target / SKILL).exists())
        self.assertEqual(discover_project_skills(self.target, load_catalog(ROOT)), ())
        self.assertEqual(synchronize_project_rules(ROOT, self.target, check_only=True).check, 'clean')
        repeated = self.import_(commit)
        self.assertTrue(all(change['change'] == 'unchanged' for change in repeated['changes']))
        self.import_(commit, acceptance=repeated['fingerprint'])

    def test_update_and_delete_require_prior_commit_and_exact_review(self):
        initial = self.publish_fixture()
        report = self.import_(initial)
        self.import_(initial, acceptance=report['fingerprint'])
        self.write(self.source, RULE, '# Updated\n')
        new = self.publish_fixture([RULE])
        with self.assertRaises(ValueError):
            self.import_(new)
        preview = self.import_(new, initial)
        self.assertEqual((self.target / INERT).read_text(), '# Manual reference')
        with self.assertRaises(ValueError):
            self.import_(new, initial, '0' * 64)
        self.import_(new, initial, preview['fingerprint'])
        self.assertFalse((self.target / INERT).exists())
        self.assertTrue(all(change['change'] == 'unchanged'
                            for change in self.export([RULE])['changes']))
        self.assertEqual((self.target / RULE).read_text(), '# Updated\n')
        rollback = self.import_(initial, new)
        self.import_(initial, new, rollback['fingerprint'])
        self.assertTrue((self.target / INERT).is_file())
        self.assertIn('Use the current tab.', (self.target / RULE).read_text())

    def test_export_rejects_scope_before_reading_any_selected_content(self):
        with mock.patch.object(portable, '_regular') as read:
            with self.assertRaises(ValueError):
                self.export([RULE, CONFIG])
            read.assert_not_called()
        self.assertFalse((self.checkout / ENTRY).exists())

    def test_source_change_invalidates_review(self):
        preview = self.export()
        self.write(self.source, RULE, '# Changed\n')
        with self.assertRaisesRegex(ValueError, 'plan changed'):
            self.export(acceptance=preview['fingerprint'])
        self.assertFalse((self.checkout / ENTRY).exists())

    def test_existing_target_local_change_is_preserved(self):
        commit = self.publish_fixture()
        self.write(self.target, RULE, '# Local change\n')
        with self.assertRaisesRegex(ValueError, 'local file or change'):
            self.import_(commit)
        self.assertEqual((self.target / RULE).read_text(), '# Local change\n')

    def test_index_and_config_drift_invalidates_review(self):
        commit = self.publish_fixture()
        preview = self.import_(commit)
        self.write(self.target, 'AGENTS.md', '# New owner section\n')
        with self.assertRaisesRegex(ValueError, 'plan changed'):
            self.import_(commit, acceptance=preview['fingerprint'])
        self.assertFalse((self.target / RULE).exists())
        self.assertEqual((self.target / 'AGENTS.md').read_text(), '# New owner section\n')

    def test_private_maintenance_mode_remains_excluded(self):
        commit = self.publish_fixture()
        self.write(self.target, CONFIG, json.dumps({'maintenance': {
            'mode': 'repository', 'repository': 'demo/private', 'branch': 'main', 'entryDirectory': 'web'}}))
        with self.assertRaisesRegex(ValueError, 'local or local-only'):
            self.import_(commit)
        self.assertFalse((self.target / RULE).exists())

    def test_local_only_does_not_change_git_exclusions(self):
        commit = self.publish_fixture()
        self.write(self.target, CONFIG, '{"maintenance":{"mode":"local-only"}}')
        with self.assertRaisesRegex(ValueError, 'excluded'):
            self.import_(commit)
        self.write(self.target, '.gitignore', '/.agents/\n/AGENTS.md\n')
        preview = self.import_(commit)
        self.import_(commit, acceptance=preview['fingerprint'])
        self.assertEqual((self.target / '.gitignore').read_text(), '/.agents/\n/AGENTS.md\n')

    def test_exact_public_identity_and_pinned_commit_required(self):
        commit = self.publish_fixture()
        original = portable.repository._run.side_effect
        def wrong_public(args, **kwargs):
            if args[-1] == 'repos/' + NAME:
                data = json.loads(original(args, **kwargs).stdout)
                data['private'] = True
                return subprocess.CompletedProcess(args, 0, json.dumps(data), '')
            return original(args, **kwargs)
        with mock.patch.object(portable.repository, '_run', side_effect=wrong_public):
            with self.assertRaisesRegex(ValueError, 'public personal'):
                self.import_(commit)
        with self.assertRaisesRegex(ValueError, 'full commit'):
            self.import_('HEAD')
        self.assertFalse((self.target / RULE).exists())

    def test_unknown_manifest_scope_stops_before_import(self):
        commit = self.publish_fixture()
        self.write(self.checkout / ENTRY, 'unexpected.md', 'Unexpected file')
        changed = self.commit()
        with self.assertRaises(ValueError):
            self.import_(changed)
        self.assertFalse((self.target / RULE).exists())

    @unittest.skipIf(os.name == 'nt', 'executable bit is unavailable')
    def test_nonregular_or_executable_source_refused(self):
        (self.source / RULE).chmod(0o755)
        with self.assertRaisesRegex(ValueError, 'non-executable'):
            self.export([RULE])
        self.assertFalse((self.checkout / ENTRY).exists())

    def test_explicit_empty_scope_and_deletion(self):
        initial = self.publish_fixture([RULE])
        preview = self.import_(initial)
        self.import_(initial, acceptance=preview['fingerprint'])
        empty = self.publish_fixture([])
        plan = self.import_(empty, initial)
        self.import_(empty, initial, plan['fingerprint'])
        self.assertFalse((self.target / RULE).exists())
        self.assertNotIn(RULE, (self.target / 'AGENTS.md').read_text())
        self.assertIn(OTHER, (self.target / 'AGENTS.md').read_text())

    def test_consumer_does_not_need_publisher_identity(self):
        commit = self.publish_fixture()
        original = portable.repository._run.side_effect
        def other_reader(args, **kwargs):
            if args == ('gh', 'api', 'user'):
                return subprocess.CompletedProcess(args, 0, '{"login":"another-reader"}', '')
            return original(args, **kwargs)
        with mock.patch.object(portable.repository, '_run', side_effect=other_reader):
            with self.assertRaisesRegex(ValueError, 'authenticated repository owner'):
                self.export([RULE])
            report = self.import_(commit)
            self.import_(commit, acceptance=report['fingerprint'])
        self.assertTrue((self.target / RULE).is_file())

    def test_selected_entry_and_unrelated_configuration_are_preserved(self):
        commit = self.publish_fixture([RULE])
        self.write(self.target, CONFIG, '{"maintenance":{"mode":"local"},"ruleEntry":"AGENTS.local.md","mcp":[]}')
        self.write(self.target, 'AGENTS.local.md', '# Local instructions\n')
        self.write(self.target, '.codex/config.toml', '# Dedicated local configuration\n')
        protected = {path: (self.target / path).read_bytes()
                     for path in (CONFIG, 'AGENTS.md', '.codex/config.toml', OTHER)}
        plan = self.import_(commit)
        self.assertIn('AGENTS.local.md', {item['path'] for item in plan['changes']})
        self.import_(commit, acceptance=plan['fingerprint'])
        for path, original in protected.items():
            self.assertEqual((self.target / path).read_bytes(), original)
        self.assertIn(RULE, (self.target / 'AGENTS.local.md').read_text())

    def test_failed_index_postcondition_restores_transaction(self):
        from project_config.transaction import TransactionError
        commit = self.publish_fixture([RULE])
        preview = self.import_(commit)
        initial = (self.target / 'AGENTS.md').read_bytes()
        original = portable._plan_project_rule_sync
        def failure(*args, **kwargs):
            if not kwargs:
                raise ValueError('synthetic postcondition refusal')
            return original(*args, **kwargs)
        with mock.patch.object(portable, '_plan_project_rule_sync', side_effect=failure):
            with self.assertRaises(TransactionError):
                self.import_(commit, acceptance=preview['fingerprint'])
        self.assertFalse((self.target / RULE).exists())
        self.assertEqual((self.target / 'AGENTS.md').read_bytes(), initial)

    def test_overlapping_roots_and_unscoped_entry_refused(self):
        with self.assertRaisesRegex(ValueError, 'must be separate'):
            portable.export(self.checkout / '..' / 'public', self.checkout,
                            NAME, ENTRY, [], None)
        with self.assertRaisesRegex(ValueError, 'project-slug'):
            portable.export(self.source, self.checkout, NAME,
                            PurePosixPath('not-an-entry'), [], None)
        self.assertFalse((self.checkout / ENTRY).exists())

    def test_git_tree_limits_stop_before_blob_reads(self):
        commit = self.publish_fixture([RULE])
        with mock.patch.object(portable, 'MAX_TREE_BYTES', 8), mock.patch.object(portable, '_blob') as blob:
            with self.assertRaisesRegex(ValueError, 'metadata size limit'):
                self.import_(commit)
            blob.assert_not_called()
        for number in range(portable.MAX_FILES):
            self.write(self.checkout / ENTRY, f'.agents/portable-docs/reference-{number}.md', '# Reference')
        oversized = self.commit()
        with mock.patch.object(portable, '_blob') as blob:
            with self.assertRaisesRegex(ValueError, 'file count'):
                self.import_(oversized)
            blob.assert_not_called()
        self.assertFalse((self.target / RULE).exists())

    def test_clean_crlf_export_checkout_stops_with_lf_remedy(self):
        self.publish_fixture([RULE])
        converted = self.root / 'converted'
        subprocess.run(('git', 'clone', '-q', '-c', 'core.autocrlf=true',
                        str(self.checkout), str(converted)), check=True, capture_output=True)
        self.git(converted, 'remote', 'set-url', 'origin', 'https://github.com/' + NAME + '.git')
        file = converted / ENTRY / RULE
        before = file.read_bytes()
        self.assertIn(b'\r\n', before)
        self.assertEqual(self.git(converted, 'status', '--porcelain'), '')
        with self.assertRaisesRegex(ValueError, 'clean LF checkout'):
            portable.export(self.source, converted, NAME, ENTRY, [RULE], None)
        self.assertEqual(file.read_bytes(), before)
        self.assertEqual(self.git(converted, 'status', '--porcelain'), '')

    def test_source_and_target_links_are_rejected(self):
        self.write(self.source, 'reference.md', '# Synthetic reference\n')
        source_file = self.source / RULE
        source_file.unlink()
        try:
            source_file.symlink_to(self.source / 'reference.md')
        except (OSError, NotImplementedError):
            self.skipTest('local symlink creation is unavailable')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.export([RULE])
        self.assertFalse((self.checkout / ENTRY).exists())
        source_file.unlink()
        self.write(self.source, RULE, '# Reviewed navigation\n')
        commit = self.publish_fixture([RULE])
        self.write(self.target, 'reference.md', '# Protected local reference\n')
        target_file = self.target / RULE
        target_file.symlink_to(self.target / 'reference.md')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.import_(commit)
        self.assertTrue(target_file.is_symlink())
        self.assertEqual((self.target / 'reference.md').read_text(), '# Protected local reference\n')

    def test_git_entry_mode_and_manifest_digest_refusals(self):
        self.publish_fixture([RULE])
        path = str(ENTRY / RULE)
        self.git(self.checkout, 'update-index', '--chmod=+x', '--', path)
        self.git(self.checkout, '-c', 'user.name=Synthetic', '-c', 'user.email=synthetic@example.invalid',
                 'commit', '-qm', 'Synthetic executable mode')
        nonportable = self.git(self.checkout, 'rev-parse', 'HEAD').strip()
        self.assertIn('100755 blob', self.git(self.checkout, 'ls-tree', '-r', nonportable, '--', path))
        with self.assertRaisesRegex(ValueError, 'unsupported Git object'):
            self.import_(nonportable)
        self.git(self.checkout, 'update-index', '--chmod=-x', '--', path)
        manifest_path = self.checkout / ENTRY / 'portable.json'
        manifest = json.loads(manifest_path.read_text())
        manifest['files'][0]['sha256'] = '0' * 64
        manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
        self.git(self.checkout, 'add', '--', str(ENTRY / 'portable.json'))
        self.git(self.checkout, '-c', 'user.name=Synthetic', '-c', 'user.email=synthetic@example.invalid',
                 'commit', '-qm', 'Synthetic incorrect digest')
        wrong_hash = self.git(self.checkout, 'rev-parse', 'HEAD').strip()
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            self.import_(wrong_hash)
        self.assertFalse((self.target / RULE).exists())

    def test_cli_selection_and_reviewed_four_phases(self):
        from maintain import main

        def invoke(arguments, expected=0):
            output, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(main(arguments), expected)
            return json.loads(output.getvalue()) if expected == 0 else None

        common = ['--checkout', str(self.checkout), '--repository', NAME, '--entry-directory', str(ENTRY)]
        export = ['portable', 'export', '--target', str(self.source), *common]
        invoke(export, 2)
        invoke([*export, '--file', RULE, '--empty'], 2)
        empty_preview = invoke([*export, '--empty'])
        self.assertEqual(empty_preview['portable_contents'], {})
        self.assertFalse((self.checkout / ENTRY).exists())
        export += ['--file', RULE, '--file', SKILL]
        preview = invoke(export)
        self.assertFalse((self.checkout / ENTRY).exists())
        self.assertTrue(invoke([*export, '--accept-plan', preview['fingerprint']])['applied'])
        commit = self.commit()
        imports = ['portable', 'import', '--target', str(self.target), *common, '--commit', commit]
        preview = invoke(imports)
        self.assertFalse((self.target / RULE).exists())
        self.assertTrue(invoke([*imports, '--accept-plan', preview['fingerprint']])['applied'])
        self.assertTrue((self.target / RULE).is_file())
        self.assertTrue((self.target / INERT).is_file())
        self.assertFalse((self.target / SKILL).exists())

    def test_private_backup_check_unchanged(self):
        with self.assertRaisesRegex(ValueError, 'private'):
            portable.repository._personal_repository(NAME, create=False)


if __name__ == '__main__':
    unittest.main()
