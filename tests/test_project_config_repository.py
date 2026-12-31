"""Exercise project configuration Git operations with local disposable remotes."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import re
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/maintain-project-config/scripts'))
sys.path.insert(0, str(ROOT / 'skills/setup-project-agents/scripts'))
from project_config import repository
from project_config import project_configuration as configuration
from project_config import project_configuration_cli as cli
from project_config.catalog import parse_maintenance


class RepositoryValidationTests(unittest.TestCase):
    def test_entry_directory_is_required_and_independent_of_project_identity(self):
        baseline = {'mode': 'repository', 'repository': 'alice/config', 'branch': 'main'}
        with self.assertRaises(ValueError):
            parse_maintenance(baseline)
        schema = json.loads((ROOT / 'setup-assets/catalog/project-config.schema.json').read_text())
        pattern = schema['properties']['maintenance']['oneOf'][1]['properties']['entryDirectory']['pattern']
        for path in ('app', 'configs/app', 'projects/other'):
            binding = dict(baseline, entryDirectory=path)
            with self.subTest(path=path):
                self.assertIsNotNone(re.fullmatch(pattern, path))
                self.assertEqual(configuration.binding_document(parse_maintenance(binding)), dict(binding, repository='https://github.com/alice/config'))
                self.assertEqual(configuration.entry_prefix(parse_maintenance(binding)).as_posix(), path)
        for path in (None, '', '/app', '../app', 'dirs//app', 'dirs/.git/app', 'NUL'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                parse_maintenance(dict(baseline, entryDirectory=path))
        with self.assertRaises(ValueError):
            parse_maintenance({'mode': 'local-only', 'entryDirectory': 'app'})

    def test_validates_identifiers_and_persistent_storage(self):
        self.assertEqual(repository.validate_repository('alice/project-config'), 'alice/project-config')
        self.assertEqual(repository.validate_branch('config/main'), 'config/main')
        for value in ('alice/config.git', '-alice/config', 'a/b/c', None):
            with self.subTest(repository=value), self.assertRaises(ValueError):
                repository.validate_repository(value)
        for value in ('--help', 'main\n', 'a..b', '@{-1}', '', None):
            with self.subTest(branch=value), self.assertRaises(ValueError):
                repository.validate_branch(value)
        if os.name != 'nt':
            with mock.patch.dict(os.environ, XDG_DATA_HOME='relative-cache'):
                self.assertEqual(repository.state_root(),
                                 Path.home() / '.local' / 'share' / 'smartkit' / 'project-config')

    def test_windows_uses_lowercase_smartkit_for_project_repositories(self):
        local = Path.home() / 'local-data'
        with mock.patch.object(repository, 'os') as platform:
            platform.name = 'nt'
            platform.environ = {'LOCALAPPDATA': str(local)}
            self.assertEqual(str(repository.state_root()), str(local / 'smartkit' / 'project-config'))
            platform.environ.clear()
            self.assertEqual(str(repository.state_root()),
                             str(Path.home() / 'AppData' / 'Local' / 'smartkit' / 'project-config'))

    def test_https_repository_identity_preserves_legacy_storage_and_separates_hosts(self):
        schema = json.loads((ROOT / 'setup-assets/catalog/project-config.schema.json').read_text())
        pattern = schema['properties']['maintenance']['oneOf'][1]['properties']['repository']['pattern']
        for value, expected in (
            ('https://github.com/alice/config.git', 'alice/config'),
            ('https://enterprise.example/alice/config.git', 'https://enterprise.example/alice/config'),
            ('https://ENTERPRISE.example/alice/config', 'https://enterprise.example/alice/config'),
        ):
            with self.subTest(repository=value):
                self.assertEqual(repository.validate_repository(value), expected)
                self.assertEqual(repository.validate_repository(expected), expected)
                self.assertIsNotNone(re.fullmatch(pattern, value))
        legacy = hashlib.sha256(b'alice/config\0main').hexdigest()[:32]
        self.assertEqual(repository._checkout_path('alice/config', 'main').name, legacy)
        self.assertEqual(repository._checkout_path('https://github.com/alice/config.git', 'main').name, legacy)
        self.assertNotEqual(repository._checkout_path('https://enterprise.example/alice/config', 'main').name, legacy)
        for value in ('https://token@enterprise.example/alice/config',
                      'https://enterprise.example:443/alice/config',
                      'https://enterprise.example/alice/config?token=secret',
                      'https://enterprise.example/alice/config#fragment',
                      'https://enterprise.example/alice/config/extra',
                      'https://-enterprise.example/alice/config',
                      'https://enterprise..example/alice/config',
                      'https://enterprise.example/alice/../config',
                      'http://enterprise.example/alice/config',
                      'ssh://git@enterprise.example/alice/config',
                      'https://enterprise.example/alice/config.git.git', 'alice/config.git'):
            with self.subTest(repository=value):
                with self.assertRaises(ValueError):
                    repository.validate_repository(value)
                self.assertIsNone(re.fullmatch(pattern, value))


class RepositoryGitTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.remote = self.root / 'remote.git'
        self.author = self.root / 'author'
        self.config = self.root / 'gitconfig'
        self.environment = mock.patch.dict(os.environ, {
            'XDG_DATA_HOME': str(self.root), 'LOCALAPPDATA': str(self.root),
            'GIT_CONFIG_GLOBAL': str(self.config),
            'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_AUTHOR_NAME': 'Test User', 'GIT_AUTHOR_EMAIL': 'test@example.com',
            'GIT_COMMITTER_NAME': 'Test User', 'GIT_COMMITTER_EMAIL': 'test@example.com',
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.git(self.root, 'config', '--global', 'url.' + self.remote.as_uri() + '.insteadOf', 'https://github.com/alice/config.git')
        self.git(self.root, 'init', '--bare', '--initial-branch=main', str(self.remote))
        self.git(self.root, 'clone', str(self.remote), str(self.author))
        (self.author / 'selected.txt').write_text('initial\n')
        (self.author / 'unrelated.txt').write_text('initial\n')
        self.git(self.author, 'add', '.')
        self.git(self.author, 'commit', '-m', 'initial')
        self.git(self.author, 'push', 'origin', 'main')
        self.private = True
        self.exists = True
        self.created = False
        self.owner = 'alice'
        self.github_hosts = []
        original_run = subprocess.run

        def run(arguments, **kwargs):
            if arguments[0] != 'gh':
                return original_run(arguments, **kwargs)
            self.github_hosts.append(kwargs['env']['GH_HOST'])
            if list(arguments[:3]) == ['gh', 'api', 'user']:
                return subprocess.CompletedProcess(arguments, 0, json.dumps({'login': 'alice'}), '')
            if list(arguments[:2]) == ['gh', 'api']:
                if not self.exists:
                    return subprocess.CompletedProcess(arguments, 1, '', 'HTTP 404')
                return subprocess.CompletedProcess(arguments, 0, json.dumps({
                    'private': self.private, 'owner': {'login': self.owner, 'type': 'User'},
                    'full_name': self.owner + '/config',
                }), '')
            if list(arguments[:3]) == ['gh', 'repo', 'create']:
                self.exists = True
                self.assertEqual(arguments[-1], '--private')
                self.created = True
                return subprocess.CompletedProcess(arguments, 0, '', '')
            if list(arguments[:3]) == ['gh', 'repo', 'clone']:
                url = 'https://' + kwargs['env']['GH_HOST'] + '/alice/config.git'
                return original_run(['git', 'clone', '--no-checkout', url, arguments[4]], **kwargs)
            raise AssertionError(arguments)

        patcher = mock.patch.object(subprocess, 'run', side_effect=run)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, path, *args):
        return subprocess.run(['git', '-C', str(path), *args], check=True, capture_output=True, text=True).stdout.strip()

    def connect(self):
        return repository.checkout('alice/config', 'main')

    def run_maintenance(self, target, *args, status=0):
        parser = argparse.ArgumentParser()
        cli.add_arguments(parser)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.run(parser.parse_args([*args, '--target', str(target)]))
        self.assertEqual(code, status, err.getvalue())
        return err.getvalue() if code else json.loads(out.getvalue())

    def project_gitignore_fixture(self):
        checkout = self.connect()
        entry = checkout / 'app'
        project = self.root / 'application'
        target = project / 'services/app'
        target.mkdir(parents=True)
        self.git(project, 'init')
        self.git(project, 'commit', '--allow-empty', '-m', 'Synthetic project')
        binding = {'mode': 'repository', 'repository': 'https://github.com/alice/config',
                   'branch': 'main', 'entryDirectory': 'app'}
        documents = {'.agents/config.json': configuration._json({'maintenance': binding}),
                     '.cursor/cli.json': b'{}\n', 'AGENTS.md': b'# Agent instructions\n'}
        (entry / 'files').mkdir(parents=True)
        (entry / 'manifest.json').write_bytes(configuration._json({
            'files': ['AGENTS.md'], 'directories': ['.agents', '.cursor'],
        }))
        for relative, content in documents.items():
            for root in (target, entry / 'files'):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        return project, target

    def run_project_gitignore_cli(self, target, command, *, status=0, options=()):
        tool = ROOT / 'skills/maintain-project-config/scripts/maintain.py'
        result = subprocess.run([sys.executable, str(tool), command, '--target', str(target),
                                 '--project-gitignore', *options],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr if status else json.loads(result.stdout)

    def test_project_gitignore_cli_preserves_rules_and_is_idempotent(self):
        project, target = self.project_gitignore_fixture()
        rules = target / '.gitignore'
        rules.write_bytes(b'# Project-local tools\n.agents/\n/.cursor/\n/AGENTS.md\n')
        exclude = project / '.git/info/exclude'
        exclude.write_bytes(b'# Existing parent rules\n/services/app/openwiki/\n')
        before = rules.read_bytes(), exclude.read_bytes()
        self.assertEqual(self.run_project_gitignore_cli(target, 'inspect')['changes'], [])
        receipt = target / '.agents/project-config-sync.json'
        self.assertFalse(receipt.exists())
        first = self.run_project_gitignore_cli(target, 'apply')
        self.assertEqual(first['changed_paths'], ['.agents/project-config-sync.json'])
        first_receipt = receipt.read_bytes(), receipt.stat().st_ino, receipt.stat().st_mtime_ns
        self.assertTrue(self.run_project_gitignore_cli(target, 'apply')['skipped'])
        self.assertEqual((receipt.read_bytes(), receipt.stat().st_ino, receipt.stat().st_mtime_ns), first_receipt)
        self.assertEqual((rules.read_bytes(), exclude.read_bytes()), before)

    def test_project_gitignore_cli_rejects_parent_global_and_legacy_masking(self):
        project, target = self.project_gitignore_fixture()
        (project / '.gitignore').write_text('/services/app/AGENTS.md\n', encoding='utf-8')
        excludes = self.root / 'global-excludes'
        excludes.write_text('/services/app/.cursor/\n', encoding='utf-8')
        self.git(project, 'config', 'core.excludesFile', str(excludes))
        exclude = project / '.git/info/exclude'
        exclude.write_text('/services/app/.agents/\n', encoding='utf-8')
        rules = target / '.gitignore'
        rules.write_bytes(b'# Unrelated\n/cache/\n')
        before = rules.read_bytes(), exclude.read_bytes()
        for phase in ('inspect', 'apply'):
            error = self.run_project_gitignore_cli(target, phase, status=2)
            self.assertIn('effective coverage', error)
            for path in ('.agents/', '.cursor/', 'AGENTS.md'):
                self.assertIn(path, error)
        self.assertEqual((rules.read_bytes(), exclude.read_bytes()), before)
        self.assertFalse((target / '.agents/project-config-sync.json').exists())
        rules.write_bytes(b'/services/app/.agents/\n/services/app/.cursor/\n/services/app/AGENTS.md\n')
        self.git(project, 'config', 'core.excludesFile', 'services/app/.gitignore')
        exclude.write_bytes(b'')
        (project / '.gitignore').unlink()
        self.assertIn('services/app/.gitignore:2:', self.git(
            project, 'check-ignore', '-v', '--no-index', '--', 'services/app/.cursor/cli.json'))
        self.assertIn('.cursor/', self.run_project_gitignore_cli(target, 'apply', status=2))
        self.assertFalse((target / '.agents/project-config-sync.json').exists())

    def test_project_gitignore_cli_checks_rules_and_tracked_paths_only_in_the_target(self):
        project, target = self.project_gitignore_fixture()
        rules = '/.agents/\n/.cursor/\n/AGENTS.md\n'
        (target / '.gitignore').write_text(rules, encoding='utf-8')
        peer = self.root / 'linked-project'
        self.git(project, 'worktree', 'add', '--detach', str(peer))
        linked_target = peer / 'services/app'
        (linked_target / '.agents').mkdir(parents=True)
        (linked_target / '.agents/config.json').write_bytes((target / '.agents/config.json').read_bytes())
        linked_ignore = linked_target / '.gitignore'
        shared = project / '.git/info/exclude'
        shared.write_text('/services/app/.cursor/\n', encoding='utf-8')
        before = shared.read_bytes()
        receipt = '.agents/project-config-sync.json'
        for value in ('/.agents/\n/AGENTS.md\n', rules + '!/.cursor/\n'):
            linked_ignore.write_text(value, encoding='utf-8')
            self.assertEqual(self.run_project_gitignore_cli(target, 'inspect')['changes'], [])
            self.run_project_gitignore_cli(target, 'apply')
            error = self.run_project_gitignore_cli(linked_target, 'apply', status=2)
            self.assertIn(str(linked_target), error)
            self.assertIn('.cursor/', error)
            self.assertEqual(linked_ignore.read_text(encoding='utf-8'), value)
            self.assertEqual(shared.read_bytes(), before)
            self.assertTrue((target / receipt).is_file())
            self.assertFalse((linked_target / receipt).exists())

        linked_ignore.write_text(rules, encoding='utf-8')
        self.git(project, 'add', '-f', 'services/app/.cursor/cli.json')
        prior_receipt = (target / receipt).read_bytes()
        self.assertIn('tracked configuration paths', self.run_project_gitignore_cli(target, 'apply', status=2))
        self.assertEqual(shared.read_bytes(), before)
        self.assertEqual((target / receipt).read_bytes(), prior_receipt)

    def test_project_gitignore_cli_does_not_restore_unreviewed_differences_or_links(self):
        project, target = self.project_gitignore_fixture()
        (target / '.gitignore').write_text('/.agents/\n/.cursor/\n/AGENTS.md\n', encoding='utf-8')
        (target / '.cursor/cli.json').write_text('local', encoding='utf-8')
        self.assertIn('accept the exact', self.run_project_gitignore_cli(target, 'apply', status=2))
        reviewed = self.run_project_gitignore_cli(target, 'inspect')
        self.run_project_gitignore_cli(target, 'apply', options=('--accept-existing', reviewed['fingerprint']))
        self.assertEqual((target / '.cursor/cli.json').read_bytes(), b'{}\n')
        try:
            (target / '.cursor/link').symlink_to(self.root / 'out-of-scope')
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        self.assertIn('symlink', self.run_project_gitignore_cli(target, 'apply', status=2))

    def test_project_gitignore_cli_preserves_relinquished_paths_and_its_own_ignore_file(self):
        project, target = self.project_gitignore_fixture()
        ignore = target / '.gitignore'
        ignore.write_bytes(b'/.agents/\n/.cursor/\n/AGENTS.md\n/.gitignore\n')
        self.run_project_gitignore_cli(target, 'apply')
        receipt = target / '.agents/project-config-sync.json'
        protected = receipt.read_bytes(), ignore.read_bytes(), (target / '.cursor/cli.json').read_bytes()
        entry = self.connect() / 'app'
        manifest = entry / 'manifest.json'
        manifest.write_bytes(configuration._json({'files': ['AGENTS.md'], 'directories': ['.agents']}))
        error = self.run_project_gitignore_cli(target, 'apply', status=2)
        self.assertIn('previous configuration scope', error)
        self.assertIn('.cursor/cli.json', error)
        manifest.write_bytes(configuration._json({
            'files': ['.gitignore', 'AGENTS.md'], 'directories': ['.agents', '.cursor'],
        }))
        (entry / 'files/.gitignore').write_bytes(b'changed source ignore\n')
        self.assertIn('must remain outside', self.run_project_gitignore_cli(target, 'apply', status=2))
        self.assertEqual((receipt.read_bytes(), ignore.read_bytes(), (target / '.cursor/cli.json').read_bytes()),
                         protected)

    def test_project_gitignore_cli_checks_whole_absent_directories_like_git(self):
        project, target = self.project_gitignore_fixture()
        manifest = self.connect() / 'app/manifest.json'
        manifest.write_bytes(configuration._json({
            'files': ['AGENTS.md'], 'directories': ['.agents', '.cursor', '.vscode'],
        }))
        rules = target / '.gitignore'
        existing = b'/.agents/\n/.cursor/\n/AGENTS.md\n'
        rules.write_bytes(existing + b'/.vscode/*\n')
        err = self.run_project_gitignore_cli(target, 'apply', status=2)
        self.assertIn('.vscode/', err)
        self.assertFalse((target / '.agents/project-config-sync.json').exists())
        existing += b'/.vsco*/\n'
        rules.write_bytes(existing)
        self.run_project_gitignore_cli(target, 'apply')
        self.assertEqual(rules.read_bytes(), existing)
        self.assertFalse((target / '.vscode').exists())

    def test_project_gitignore_cli_refuses_new_local_file_under_retired_empty_scope(self):
        project, target = self.project_gitignore_fixture()
        entry = self.connect() / 'app'
        (entry / 'files/.cursor/cli.json').unlink()
        (target / '.cursor/cli.json').unlink()
        rules = target / '.gitignore'
        rules.write_bytes(b'/.agents/\n/.cursor/\n/AGENTS.md\n')
        self.run_project_gitignore_cli(target, 'apply')
        receipt = target / '.agents/project-config-sync.json'
        recorded = json.loads(receipt.read_bytes())
        self.assertIn('.cursor', recorded['sourceManifest']['directories'])
        self.assertFalse(any(path.startswith('.cursor/') for path in recorded['appliedPaths']))
        note = target / '.cursor/note.md'
        note.write_bytes(b'local only; keep exactly\n')
        (entry / 'manifest.json').write_bytes(configuration._json({
            'files': ['AGENTS.md'], 'directories': ['.agents'],
        }))
        exclude = project / '.git/info/exclude'
        protected = [p.read_bytes() for p in (rules, exclude, receipt, note)]
        ordinary = self.run_maintenance(target, 'inspect')
        self.assertIn('.cursor/note.md', ordinary['changes'])
        for phase, options in (('inspect', ()), ('apply', ('--accept-existing', ordinary['fingerprint']))):
            error = self.run_project_gitignore_cli(target, phase, status=2, options=options)
            self.assertIn('.cursor/note.md', error)
            self.assertIn('previous configuration scope', error)
        self.assertEqual([p.read_bytes() for p in (rules, exclude, receipt, note)], protected)

    def test_primary_maintains_repository_while_nested_worktree_consumes_links(self):
        project = self.root / 'project'
        target = project / 'services/app'
        (target / '.agents').mkdir(parents=True)
        (target / '.cursor').mkdir()
        (target / '.cursor/cli.json').write_text('{}', encoding='utf-8')
        (target / 'AGENTS.md').write_text('# Instructions', encoding='utf-8')
        self.git(project, 'init')
        self.git(project, 'commit', '--allow-empty', '-m', 'Synthetic project')
        config = '.agents/config.json'
        (target / config).write_text('{"maintenance":{"mode":"local-only"}}', encoding='utf-8')
        peer = self.root / 'task'
        self.git(project, 'worktree', 'add', '--detach', str(peer))
        consumer = peer / 'services/app'
        consumer.mkdir(parents=True)
        prepare = ROOT / 'skills/create-worktree/scripts/prepare_configuration.py'
        result = subprocess.run(
            [sys.executable, '-B', str(prepare), 'prepare', '--source', str(target), '--target', str(consumer),
             '--path', config, '--path', 'AGENTS.md', '--path', '.cursor'],
            capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)['paths'], {config: 'link', 'AGENTS.md': 'link', '.cursor': 'link'})
        origin = Path(self.git(peer, 'rev-parse', '--absolute-git-dir')) / 'smartkit-worktree-configuration.json'
        before = origin.read_bytes(), self.git(peer, 'ls-files', '--stage')

        self.run_maintenance(target, 'bind', '--mode', 'repository', '--repository', 'alice/config',
                             '--branch', 'main', '--entry-directory', 'app', '--replace-binding',
                             '--initialize-entry', '--file', 'AGENTS.md', '--file', '.cursor')
        self.assertEqual(json.loads((consumer / config).read_bytes())['maintenance']['mode'], 'repository')
        maintain = ROOT / 'skills/maintain-project-config/scripts/maintain.py'
        applied = subprocess.run([sys.executable, '-B', str(maintain), 'apply', '--target', str(target)],
                                 cwd=consumer, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(applied.stdout)['tracked_paths'], [])

        # A separate fallback copy retains its own binding while the shared scope expands.
        fallback = self.root / 'fallback'
        self.git(project, 'worktree', 'add', '--detach', str(fallback))
        copy = fallback / 'services/app'
        copy.mkdir(parents=True)
        subprocess.run([sys.executable, '-B', str(prepare), 'prepare', '--source', str(target),
                        '--target', str(copy), '--path', config, '--copy'], capture_output=True, check=True)
        copied_config = (copy / config).read_bytes()
        self.run_maintenance(target, 'adopt', '--file', '.agents')
        self.run_maintenance(target, 'apply')
        (target / 'AGENTS.md').write_text('# Root update\n', encoding='utf-8')
        plan = self.run_maintenance(target, 'reconcile', '--adopt-local')
        self.run_maintenance(target, 'reconcile', '--adopt-local', '--accept-plan', plan['plan_fingerprint'])
        self.run_maintenance(target, 'apply')
        self.run_maintenance(target, 'publish', '--message', 'Save primary configuration',
                             '--path', 'app/manifest.json', '--path', 'app/files/AGENTS.md',
                             '--path', 'app/files/.cursor/cli.json', '--path', 'app/files/.agents/config.json')
        self.assertEqual(self.git(self.remote, 'show', 'main:app/files/AGENTS.md'), '# Root update')
        self.assertEqual((consumer / 'AGENTS.md').read_text(encoding='utf-8'), '# Root update\n')
        self.assertEqual(self.run_maintenance(target, 'reconcile')['status'], 'in-sync')
        for name in (config, 'AGENTS.md', '.cursor'):
            self.assertTrue((consumer / name).is_symlink())
            self.assertTrue(self.git(consumer, 'check-ignore', '--', name))
        self.assertEqual((origin.read_bytes(), self.git(peer, 'ls-files', '--stage')), before)
        self.assertFalse((consumer / '.agents/project-config-sync.json').exists())
        self.assertFalse((copy / config).is_symlink())
        self.assertEqual((copy / config).read_bytes(), copied_config)
        self.assertFalse((copy / '.agents/project-config-sync.json').exists())

    def test_explicit_entry_cli_refresh_review_restore_and_publish_use_one_directory(self):
        self.check_entry_round_trip()

    def test_public_repository_uses_the_same_commands_as_private(self):
        self.private = False
        self.check_entry_round_trip()

    def check_entry_round_trip(self):
        source = self.author / 'app'
        rules = source / 'files/.agents/rules'
        rules.mkdir(parents=True)
        rule = rules / 'project.md'
        rule.write_text('# First version\n', encoding='utf-8')
        (source / 'manifest.json').write_bytes(configuration._json({
            'files': [], 'directories': ['.agents'],
        }))
        (source / 'files/.agents/config.json').write_bytes(configuration._json({'maintenance': {
            'mode': 'repository', 'repository': 'https://github.com/alice/config', 'branch': 'main',
            'entryDirectory': 'app',
        }}))
        old_layout = self.author / 'projects/app'
        old_layout.mkdir(parents=True)
        (old_layout / 'manifest.json').write_text('{"files": [], "directories": []}', encoding='utf-8')
        self.git(self.author, 'add', 'app', 'projects/app')
        self.git(self.author, 'commit', '-m', 'Root layout')
        self.git(self.author, 'push', 'origin', 'main')
        target = self.root / 'target'
        self.git(self.root, 'init', str(target))
        args = ('--mode', 'repository', '--repository', 'alice/config', '--branch', 'main')
        bound = self.run_maintenance(target, 'bind', *args, '--entry-directory', 'app')
        same = self.run_maintenance(target, 'bind', '--mode', 'repository', '--repository',
                                    'https://github.com/alice/config.git', '--branch', 'main',
                                    '--entry-directory', 'app')
        self.assertEqual(same['source'], bound['source'])
        self.assertEqual(configuration.binding(target).repository, 'https://github.com/alice/config')
        managed = Path(bound['source'])
        self.assertEqual(managed, self.connect() / 'app')
        before_apply = self.run_maintenance(target, 'inspect')
        self.run_maintenance(target, 'apply', '--accept-existing', before_apply['fingerprint'])
        local = target / '.agents/rules/project.md'
        self.assertEqual(local.read_text(encoding='utf-8'), '# First version\n')
        independent = target / 'user-notes.txt'
        independent.write_text('not part of the backup\n', encoding='utf-8')
        receipt_path = target / '.agents/project-config-sync.json'
        original_receipt = receipt_path.read_bytes()
        self.assertEqual(json.loads(original_receipt)['binding']['entryDirectory'], 'app')

        rule.write_text('# Remote version\n', encoding='utf-8')
        self.git(self.author, 'commit', '-am', 'Refresh explicit entry')
        self.git(self.author, 'push', 'origin', 'main')
        local.write_text('# User change\n', encoding='utf-8')
        self.assertTrue(self.run_maintenance(target, 'update')['updated'])
        reviewed = self.run_maintenance(target, 'inspect')
        self.assertEqual(reviewed['conflicts'], ['.agents/rules/project.md'])
        self.assertIn('conflict', self.run_maintenance(target, 'apply', status=2))
        self.assertEqual(local.read_text(encoding='utf-8'), '# User change\n')
        self.assertEqual(receipt_path.read_bytes(), original_receipt)
        self.run_maintenance(target, 'apply', '--accept-existing', reviewed['fingerprint'])
        self.assertEqual(local.read_text(encoding='utf-8'), '# Remote version\n')

        local.write_text('# Accepted new version\n', encoding='utf-8')
        reviewed = self.run_maintenance(target, 'reconcile', '--adopt-local')
        path = 'app/files/.agents/rules/project.md'
        self.assertEqual(set(reviewed['source_changes']), {path})
        self.run_maintenance(target, 'reconcile', '--adopt-local', '--accept-plan', reviewed['plan_fingerprint'])
        self.run_maintenance(target, 'apply')
        self.assertIn('must stay inside', self.run_maintenance(target, 'publish', '--path', 'unrelated.txt',
                                                               '--message', 'Wrong scope', status=2))
        published = self.run_maintenance(target, 'publish', '--path', path, '--message', 'Update explicit entry')
        self.assertTrue(published['published'])
        self.assertEqual(self.git(self.remote, 'show', f'main:{path}'), '# Accepted new version')
        self.assertEqual(self.git(self.remote, 'show', 'main:unrelated.txt'), 'initial')
        self.assertEqual(independent.read_text(encoding='utf-8'), 'not part of the backup\n')
        self.assertFalse(self.run_maintenance(target, 'inspect')['changes'])
        self.assertFalse((managed.parent / 'projects/app/files').exists())

    def test_explicit_entry_preserves_target_when_missing_conflicting_or_unbound(self):
        checkout = self.connect()
        target = self.root / 'business'
        self.git(self.root, 'init', str(target))
        args = ('--mode', 'repository', '--repository', 'alice/config', '--branch', 'main',
                '--entry-directory', 'settings/app')
        candidate = checkout / 'settings/app'
        self.assertIn('maintenance entryDirectory', self.run_maintenance(target, 'bind', *args[:-2], status=2))
        with self.assertRaisesRegex(ValueError, 'regular manifest'):
            configuration.resolve_entry(checkout, parse_maintenance({
                'mode': 'repository', 'repository': 'alice/config', 'branch': 'main',
                'entryDirectory': 'settings/app'}))
        self.assertIn('regular manifest', self.run_maintenance(target, 'bind', *args, status=2))
        self.assertIn('regular manifest', self.run_maintenance(
            target, 'bind', *args, '--file', '.agents/config.json', status=2))
        self.assertFalse(candidate.exists())
        self.assertFalse((target / '.agents/config.json').exists())
        candidate.mkdir(parents=True)
        manifest = '{"files": [], "directories": []}'
        (candidate / 'manifest.json').write_text(manifest, encoding='utf-8')
        (candidate / 'manifest.json').write_text(
            '{"files": [], "directories": [".agents"]}', encoding='utf-8')
        managed_config = candidate / 'files/.agents/config.json'
        managed_config.parent.mkdir(parents=True)
        managed_config.write_text('{"maintenance":{"mode":"local"}}', encoding='utf-8')
        self.assertIn('selected maintenance binding', self.run_maintenance(target, 'bind', *args, status=2))
        self.assertFalse((target / '.agents/config.json').exists())
        self.assertFalse((target / '.agents/project-config-sync.json').exists())
        (candidate / 'manifest.json').write_text(manifest, encoding='utf-8')
        (candidate.parent / '.git').mkdir()
        self.assertIn('bound checkout', self.run_maintenance(target, 'bind', *args, status=2))
        if os.name != 'nt':
            (checkout / 'linked').symlink_to(candidate, target_is_directory=True)
            self.assertIn('symlink', self.run_maintenance(target, 'bind', *args[:-1], 'linked', status=2))

    def test_migrate_binding_requires_review_and_keeps_agreed_scope(self):
        checkout = self.connect()
        git_root = self.root / 'migration-root'
        self.git(self.root, 'init', str(git_root))
        target = git_root / 'nested'
        config_path = target / '.agents/config.json'
        config_path.parent.mkdir(parents=True)
        old = {'mode': 'repository', 'repository': 'alice/config', 'branch': 'main', 'entry': 'arbitrary'}
        config_path.write_bytes(configuration._json({'maintenance': old}))
        source = checkout / 'new-directory'
        source.mkdir()
        manifest = {'files': [], 'directories': []}
        (source / 'manifest.json').write_bytes(configuration._json(manifest))
        receipt = target / configuration.STATE
        receipt.write_bytes(configuration._json({
            'binding': old, 'source': str(checkout / 'old-directory'),
            'sourceManifest': manifest, 'sourceFingerprint': configuration.backup.fingerprint(manifest, {}),
            'appliedPaths': [], 'automatic': False,
        }))
        import workflow
        def migrate(*options, status=0):
            out, err = io.StringIO(), io.StringIO()
            args = ['upgrade', '--target', str(target), '--migration-entry-directory', 'new-directory']
            with mock.patch.object(workflow, 'project_setup_version', return_value=workflow.SetupVersion('1.2.34')), \
                    mock.patch.object(workflow, '_require_matt_context'), redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(workflow.main([*args, *options]), status, err.getvalue())
            return err.getvalue() if status else json.loads(out.getvalue())
        before = (config_path.read_bytes(), receipt.read_bytes())
        wiki = git_root / configuration.backup.WIKI_SYNC_PATH
        wiki.parent.mkdir()
        wiki.write_text('{}', encoding='utf-8')
        self.assertIn('independent OpenWiki receipt', migrate(status=2))
        self.assertEqual(wiki.read_text(encoding='utf-8'), '{}')
        owner = {'mode': 'repository', 'repository': 'alice/config', 'branch': 'main',
                 'entryDirectory': 'other-project'}
        (git_root / configuration.CONFIG).write_bytes(configuration._json({'maintenance': owner}))
        owner_dir = checkout / 'other-project'
        owner_dir.mkdir()
        (owner_dir / 'manifest.json').write_bytes(configuration._json(manifest))
        wiki.write_bytes(configuration._json({
            'binding': owner, 'source': str(owner_dir / 'wiki'),
            'sourceManifest': manifest, 'sourceFingerprint': configuration.backup.fingerprint(manifest, {}),
            'appliedPaths': [], 'automatic': False,
        }))
        other_before = wiki.read_bytes()
        preview = migrate()
        self.assertEqual(preview['status'], 'preview')
        self.assertIn('preview no longer matches', migrate(
            '--accept-migration-plan', 'incorrect', status=2))
        self.assertEqual((config_path.read_bytes(), receipt.read_bytes()), before)
        self.assertEqual(migrate('--accept-migration-plan', preview['fingerprint'])['status'], 'migrated')
        selected = json.loads(config_path.read_bytes())['maintenance']
        self.assertNotIn('entry', selected)
        self.assertEqual(json.loads(receipt.read_bytes())['binding'], selected)
        self.assertEqual(migrate()['status'], 'already-migrated')
        self.assertEqual(wiki.read_bytes(), other_before)

    def test_checkout_reuses_verified_private_personal_repository_and_refuses_drift(self):
        path = self.connect()
        self.assertEqual((path / 'selected.txt').read_text(), 'initial\n')
        self.assertEqual(self.connect(), path)
        self.assertEqual(repository.open_checkout('alice/config', 'main'), path)
        self.git(path, 'remote', 'set-url', 'origin', 'https://github.com/other/config.git')
        with self.assertRaises(ValueError):
            repository.open_checkout('alice/config', 'main')
        self.git(path, 'remote', 'set-url', 'origin', 'https://github.com/alice/config.git')
        self.git(path, 'checkout', '-b', 'other')
        with self.assertRaises(ValueError):
            repository.open_checkout('alice/config', 'main')

    def test_commit_scope_ignores_inherited_foreign_index_location(self):
        path = self.connect()
        foreign_index = self.author / '.git' / 'index'
        before = foreign_index.read_bytes()
        (path / 'selected.txt').write_text('selected change\n')
        with mock.patch.dict(os.environ, {'GIT_INDEX_FILE': str(foreign_index)}):
            repository.commit_scope(path, 'main', ['selected.txt'], 'selected change')
        self.assertEqual(foreign_index.read_bytes(), before)
        self.assertEqual(self.git(path, 'status', '--porcelain'), '')

    def test_commit_scope_preserves_unrelated_staged_and_unstaged_work(self):
        path = self.connect()
        (path / 'unrelated.txt').write_text('staged work\n')
        self.git(path, 'add', 'unrelated.txt')
        (path / 'unrelated.txt').write_text('unstaged work\n')
        (path / 'selected.txt').write_text('selected change\n')
        (path / 'new.txt').write_text('new selection\n')
        commit = repository.commit_scope(path, 'main', ['selected.txt', 'new.txt'], 'selected change')
        self.assertEqual(self.git(path, 'show', commit + ':selected.txt'), 'selected change')
        self.assertEqual(self.git(path, 'show', commit + ':unrelated.txt'), 'initial')
        self.assertEqual(self.git(path, 'show', ':unrelated.txt'), 'staged work')
        self.assertEqual((path / 'unrelated.txt').read_text(), 'unstaged work\n')
        self.assertEqual(self.git(path, 'diff', '--cached', '--name-only'), 'unrelated.txt')

    def test_commit_scope_rejects_ambiguous_index_unsafe_paths_and_hook_expansion(self):
        path = self.connect()
        (path / 'selected.txt').write_text('already staged\n')
        self.git(path, 'add', 'selected.txt')
        head = self.git(path, 'rev-parse', 'HEAD')
        with self.assertRaises(ValueError):
            repository.commit_scope(path, 'main', ['selected.txt'], 'ambiguous')
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), head)
        for candidate in ('../escape', '.git/config', ':(glob)*', 'selected.txt/../unrelated.txt'):
            with self.subTest(path=candidate), self.assertRaises(ValueError):
                repository.commit_scope(path, 'main', [candidate], 'unsafe')
        if os.name != 'nt':
            (path / 'link').symlink_to(self.root, target_is_directory=True)
            with self.assertRaises(ValueError):
                repository.commit_scope(path, 'main', ['link/escape'], 'unsafe')
        self.git(path, 'commit', '-m', 'user staged work')
        (path / 'selected.txt').write_text('intended\n')
        hook = path / '.git' / 'hooks' / 'pre-commit'
        hook.write_text('#!/bin/sh\nprintf hook > unrelated.txt\ngit add -- unrelated.txt\n')
        hook.chmod(0o755)
        with self.assertRaisesRegex(ValueError, 'scope'):
            repository.commit_scope(path, 'main', ['selected.txt'], 'hook expansion')
        self.assertEqual(self.git(path, 'show', 'HEAD:unrelated.txt'), 'hook')
        self.assertEqual((path / 'selected.txt').read_text(), 'intended\n')

    def test_empty_created_repository_accepts_first_scoped_commit_and_publish(self):
        empty = self.root / 'empty.git'
        self.git(self.root, 'init', '--bare', '--initial-branch=main', str(empty))
        self.git(self.root, 'config', '--global', '--unset-all', 'url.' + self.remote.as_uri() + '.insteadOf')
        self.git(self.root, 'config', '--global', 'url.' + empty.as_uri() + '.insteadOf', 'https://github.com/alice/config.git')
        self.exists = False
        with self.assertRaises(OSError):
            self.connect()
        self.assertFalse(self.created)
        path = repository.checkout('alice/config', 'main', create=True)
        self.assertTrue(self.created)
        self.assertEqual(repository.update(path, 'main'), {'commit': '', 'remoteCommit': '', 'updated': False, 'localChanges': False})
        (path / 'selected.txt').write_bytes(b'initial \xff bytes\n')
        (path / 'unrelated.txt').write_text('unrelated staged\n')
        self.git(path, 'add', 'unrelated.txt')
        index_before = (path / '.git' / 'index').read_bytes()
        self.assertEqual(repository.update(path, 'main'), {
            'commit': '', 'remoteCommit': '', 'updated': False, 'localChanges': True,
        })
        self.assertEqual((path / '.git' / 'index').read_bytes(), index_before)
        commit = repository.commit_scope(path, 'main', ['selected.txt'], 'initial configuration')
        self.assertEqual(self.git(path, 'ls-tree', '--name-only', commit), 'selected.txt')
        self.assertEqual(self.git(path, 'diff', '--cached', '--name-only'), 'unrelated.txt')
        self.assertTrue(repository.publish(path, 'main', commit)['published'])
        self.assertEqual(self.git(empty, 'rev-parse', 'main'), commit)

    def test_publish_refuses_selected_files_changed_after_commit(self):
        path = self.connect()
        (path / 'selected.txt').write_text('owned change\n')
        commit = repository.commit_scope(path, 'main', ['selected.txt'], 'owned change')
        (path / 'selected.txt').write_text('not committed\n')
        with self.assertRaisesRegex(ValueError, 'uncommitted'):
            repository.publish(path, 'main', commit)
        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), self.git(self.author, 'rev-parse', 'HEAD'))
        self.assertEqual((path / 'selected.txt').read_text(), 'not committed\n')

    def test_portable_scope_rejects_windows_reserved_and_aliased_paths(self):
        path = self.connect()
        for candidate in ('NUL', 'folder/CON.txt', 'bad?.txt', '.git./config', 'trailing. ', 'name*'):
            with self.subTest(path=candidate), self.assertRaises(ValueError):
                repository.commit_scope(path, 'main', [candidate], 'unsafe')

    def test_publish_refuses_unknown_outgoing_commits(self):
        path = self.connect()
        remote_before = self.git(self.remote, 'rev-parse', 'main')
        (path / 'selected.txt').write_text('unrelated local commit\n')
        self.git(path, 'commit', '-am', 'unrelated local commit')
        (path / 'selected.txt').write_text('owned change\n')
        commit = repository.commit_scope(path, 'main', ['selected.txt'], 'owned change')
        with self.assertRaisesRegex(ValueError, 'outgoing'):
            repository.publish(path, 'main', commit)
        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), remote_before)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), commit)

    def test_publish_refuses_earlier_receipted_commits_outside_this_request(self):
        path = self.connect()
        remote_before = self.git(self.remote, 'rev-parse', 'main')
        alpha = 'projects/alpha/config.json'
        beta = 'projects/beta/config.json'
        (path / alpha).parent.mkdir(parents=True)
        (path / beta).parent.mkdir(parents=True)
        (path / alpha).write_text('{"entry": "alpha"}\n')
        first = repository.commit_scope(path, 'main', [alpha], 'earlier alpha request')
        self.assertEqual(repository.update(path, 'main')['commit'], first)
        (path / beta).write_text('{"entry": "beta"}\n')
        second = repository.commit_scope(path, 'main', [beta], 'current beta request')
        with self.assertRaises(ValueError) as refused:
            repository.publish(path, 'main', second)
        self.assertIn(first, str(refused.exception))
        self.assertIn(alpha, str(refused.exception))
        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), remote_before)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), second)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD^'), first)
        self.assertEqual(self.git(path, 'status', '--porcelain'), '')

        (path / beta).write_text('{"entry": "beta", "changed": true}\n')
        third = repository.commit_scope(path, 'main', [beta], 'later beta request')
        with self.assertRaises(ValueError) as refused:
            repository.publish(path, 'main', third)
        self.assertIn(first, str(refused.exception))
        self.assertIn(second, str(refused.exception))
        self.assertIn(alpha, str(refused.exception))
        self.assertIn(beta, str(refused.exception))
        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), remote_before)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD^'), second)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD^^'), first)

    def test_publish_verifies_remote_and_retries_preserved_scope_commit(self):
        path = self.connect()
        (path / 'selected.txt').write_text('owned change\n')
        commit = repository.commit_scope(path, 'main', ['selected.txt'], 'owned change')
        hook = self.remote / 'hooks' / 'pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        with self.assertRaises(OSError):
            repository.publish(path, 'main', commit)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), commit)
        hook.unlink()
        result = repository.publish(path, 'main', commit)
        self.assertTrue(result['published'])
        self.assertEqual(result['remoteCommit'], commit)
        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), commit)
        self.assertTrue(repository.publish(path, 'main', commit)['published'])

    def test_publish_preserves_commit_when_remote_advances_during_push(self):
        path = self.connect()
        (path / 'selected.txt').write_text('owned change\n')
        commit = repository.commit_scope(path, 'main', ['selected.txt'], 'owned change')
        (self.author / 'unrelated.txt').write_text('concurrent update\n')
        self.git(self.author, 'commit', '-am', 'concurrent update')
        concurrent = self.git(self.author, 'rev-parse', 'HEAD')
        hook = path / '.git' / 'hooks' / 'pre-push'
        hook.write_text('#!/bin/sh\nunset GIT_DIR GIT_WORK_TREE\ngit -C "' + self.author.as_posix() + '" push origin main\n')
        hook.chmod(0o755)
        with self.assertRaises(OSError):
            repository.publish(path, 'main', commit)
        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), concurrent)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), commit)
        self.assertEqual((path / 'selected.txt').read_text(), 'owned change\n')

    def test_update_fast_forwards_and_preserves_dirty_or_diverged_work(self):
        path = self.connect()
        (self.author / 'selected.txt').write_text('remote update\n')
        self.git(self.author, 'commit', '-am', 'remote update')
        self.git(self.author, 'push', 'origin', 'main')
        result = repository.update(path, 'main')
        self.assertTrue(result['updated'])
        self.assertEqual((path / 'selected.txt').read_text(), 'remote update\n')
        (path / 'unrelated.txt').write_text('local work\n')
        before = self.git(path, 'status', '--porcelain')
        current = repository.update(path, 'main')
        self.assertTrue(current['localChanges'])
        self.assertFalse(current['updated'])
        self.assertEqual(self.git(path, 'status', '--porcelain'), before)
        self.assertEqual((path / 'unrelated.txt').read_text(), 'local work\n')
        self.git(path, 'commit', '-am', 'local change')
        local = self.git(path, 'rev-parse', 'HEAD')
        (self.author / 'selected.txt').write_text('remote divergence\n')
        self.git(self.author, 'commit', '-am', 'remote divergence')
        self.git(self.author, 'push', 'origin', 'main')
        with self.assertRaises(ValueError):
            repository.update(path, 'main')
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), local)
        self.assertEqual((path / 'unrelated.txt').read_text(), 'local work\n')

    def test_update_preserves_dirty_index_and_files_when_remote_needs_no_advance(self):
        path = self.connect()
        remote = self.git(self.remote, 'rev-parse', 'main')
        (path / 'selected.txt').write_bytes(b'staged \xff bytes\n')
        self.git(path, 'add', 'selected.txt')
        (path / 'selected.txt').write_bytes(b'unstaged \xfe bytes\n')
        (path / 'untracked.txt').write_bytes(b'untracked \x00 bytes\n')
        os.utime(path / 'unrelated.txt', (1, 1))
        index_before = (path / '.git' / 'index').read_bytes()
        files_before = {name: ((path / name).read_bytes(), (path / name).stat().st_mode, (path / name).stat().st_mtime_ns)
                        for name in ('selected.txt', 'unrelated.txt', 'untracked.txt')}
        result = repository.update(path, 'main')
        self.assertEqual(result, {'commit': remote, 'remoteCommit': remote, 'updated': False, 'localChanges': True})
        self.assertEqual((path / '.git' / 'index').read_bytes(), index_before)
        self.assertEqual({name: ((path / name).read_bytes(), (path / name).stat().st_mode, (path / name).stat().st_mtime_ns)
                          for name in files_before}, files_before)

        self.git(path, 'commit', '-am', 'local pending commit')
        head = self.git(path, 'rev-parse', 'HEAD')
        index_before = (path / '.git' / 'index').read_bytes()
        result = repository.update(path, 'main')
        self.assertEqual(result, {'commit': head, 'remoteCommit': remote, 'updated': False, 'localChanges': True})
        self.assertEqual((path / '.git' / 'index').read_bytes(), index_before)
        self.assertEqual({name: ((path / name).read_bytes(), (path / name).stat().st_mode, (path / name).stat().st_mtime_ns)
                          for name in files_before}, files_before)

    def test_update_fast_forwards_past_independent_local_changes(self):
        path = self.connect()
        self.git(path, 'config', 'merge.autoStash', 'true')
        (path / 'unrelated.txt').write_text('staged\n')
        self.git(path, 'add', 'unrelated.txt')
        (path / 'unrelated.txt').write_text('unstaged\n')
        (path / 'draft.txt').write_text('untracked\n')
        (path / '.git/info/exclude').write_text('ignored.txt\n')
        (path / 'ignored.txt').write_text('ignored\n')
        (self.author / 'selected.txt').write_text('remote update\n')
        self.git(self.author, 'commit', '-am', 'remote update')
        self.git(self.author, 'push', 'origin', 'main')
        remote = self.git(self.author, 'rev-parse', 'HEAD')

        self.assertEqual(repository.update(path, 'main'), {
            'commit': remote, 'remoteCommit': remote, 'updated': True, 'localChanges': True,
        })
        self.assertEqual((path / 'selected.txt').read_text(), 'remote update\n')
        self.assertEqual(self.git(path, 'show', ':unrelated.txt'), 'staged')
        self.assertEqual((path / 'unrelated.txt').read_text(), 'unstaged\n')
        self.assertEqual((path / 'draft.txt').read_text(), 'untracked\n')
        self.assertEqual((path / 'ignored.txt').read_text(), 'ignored\n')

    def test_update_preserves_ignored_files_on_first_fetch(self):
        empty = self.root / 'empty.git'
        self.git(self.root, 'init', '--bare', '--initial-branch=main', str(empty))
        self.git(self.root, 'config', '--global', '--unset-all', 'url.' + self.remote.as_uri() + '.insteadOf')
        self.git(self.root, 'config', '--global', 'url.' + empty.as_uri() + '.insteadOf', 'https://github.com/alice/config.git')
        path = self.connect()
        (path / '.git/info/exclude').write_text('selected.txt\n')
        (path / 'selected.txt').mkdir()
        draft = path / 'selected.txt/draft'
        draft.write_text('local\n')
        self.git(self.author, 'push', str(empty), 'main')
        with self.assertRaisesRegex(ValueError, 'local changes'):
            repository.update(path, 'main')
        self.assertEqual(draft.read_text(), 'local\n')
        self.assertEqual(self.git(path, 'branch', '--list'), '')

    def test_update_preserves_staged_work_even_when_it_matches_the_remote(self):
        path = self.connect()
        head = self.git(path, 'rev-parse', 'HEAD')
        (path / 'selected.txt').write_bytes(b'staged \xff bytes\n')
        self.git(path, 'add', 'selected.txt')
        (path / 'selected.txt').write_bytes(b'unstaged \xfe bytes\n')
        (path / 'untracked.txt').write_bytes(b'untracked \x00 bytes\n')
        os.utime(path / 'unrelated.txt', (1, 1))
        index_before = (path / '.git' / 'index').read_bytes()
        files_before = {name: ((path / name).read_bytes(), (path / name).stat().st_mode, (path / name).stat().st_mtime_ns)
                        for name in ('selected.txt', 'unrelated.txt', 'untracked.txt')}
        (self.author / 'selected.txt').write_bytes(b'staged \xff bytes\n')
        self.git(self.author, 'commit', '-am', 'remote update')
        self.git(self.author, 'push', 'origin', 'main')
        remote = self.git(self.remote, 'rev-parse', 'main')
        with self.assertRaisesRegex(ValueError, 'local changes'):
            repository.update(path, 'main')
        self.assertEqual(self.git(path, 'rev-parse', 'FETCH_HEAD'), remote)
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), head)
        self.assertEqual((path / '.git' / 'index').read_bytes(), index_before)
        self.assertEqual({name: ((path / name).read_bytes(), (path / name).stat().st_mode, (path / name).stat().st_mtime_ns)
                          for name in files_before}, files_before)

        self.git(path, 'commit', '-am', 'local diverged commit')
        head = self.git(path, 'rev-parse', 'HEAD')
        index_before = (path / '.git' / 'index').read_bytes()
        with self.assertRaisesRegex(ValueError, 'local changes'):
            repository.update(path, 'main')
        self.assertEqual(self.git(path, 'rev-parse', 'HEAD'), head)
        self.assertEqual((path / '.git' / 'index').read_bytes(), index_before)
        self.assertEqual({name: ((path / name).read_bytes(), (path / name).stat().st_mode, (path / name).stat().st_mtime_ns)
                          for name in files_before}, files_before)

    def test_checkout_rejects_missing_branch_without_using_default_branch(self):
        with self.assertRaisesRegex(ValueError, 'branch'):
            repository.checkout('alice/config', 'missing')
        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), self.git(self.author, 'rev-parse', 'HEAD'))

    def test_checkout_pins_github_host_even_when_gh_defaults_to_enterprise(self):
        original_run = subprocess.run

        def check_host(arguments, **kwargs):
            if arguments[0] == 'gh':
                self.assertEqual(kwargs['env']['GH_HOST'], 'github.com')
            return original_run(arguments, **kwargs)

        with mock.patch.dict(os.environ, {'GH_HOST': 'enterprise.example'}):
            with mock.patch.object(subprocess, 'run', side_effect=check_host):
                self.connect()

    def test_enterprise_checkout_update_publish_and_host_drift_guards(self):
        host = 'enterprise.example'
        url = 'https://' + host + '/alice/config.git'
        self.git(self.root, 'config', '--global', '--add', 'url.' + self.remote.as_uri() + '.insteadOf', url)
        public = self.connect()
        original_run = subprocess.run

        def selected_host(arguments, **kwargs):
            if arguments[0] == 'gh':
                self.assertEqual(kwargs['env']['GH_HOST'], host)
            if arguments[0] == 'git' and any(value in arguments for value in ('fetch', 'push', 'ls-remote')):
                self.assertIn('credential.https://' + host + '.helper=!gh auth git-credential', arguments)
            return original_run(arguments, **kwargs)

        with mock.patch.dict(os.environ, {'GH_HOST': 'github.com'}), \
                mock.patch.object(subprocess, 'run', side_effect=selected_host):
            path = repository.checkout(url, 'main')
            self.assertNotEqual(path, public)
            self.assertEqual(repository.checkout(url, 'main'), path)
            (path / 'selected.txt').write_text('enterprise change\n')
            commit = repository.commit_scope(path, 'main', ['selected.txt'], 'enterprise change')
            self.assertTrue(repository.publish(path, 'main', commit)['published'])
            self.assertEqual(repository.update(path, 'main')['commit'], commit)

        self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), commit)
        for origin in (url, 'git@' + host + ':alice/config.git', 'ssh://git@' + host + '/alice/config'):
            self.git(path, 'remote', 'set-url', 'origin', origin)
            with mock.patch.object(repository, '_personal_repository', side_effect=AssertionError('must remain offline')):
                self.assertEqual(repository.open_checkout(url, 'main'), path)
        self.git(path, 'remote', 'set-url', 'origin', 'https://github.com/alice/config.git')
        with mock.patch.object(repository, '_fetch', side_effect=AssertionError('must refuse before fetching')):
            with self.assertRaisesRegex(ValueError, 'origin changed'):
                repository.update(path, 'main')
        self.assertEqual(repository.open_checkout('alice/config', 'main'), public)

    def test_enterprise_creation_and_owner_checks_use_selected_host(self):
        url = 'https://enterprise.example/alice/config.git'
        self.git(self.root, 'config', '--global', '--add', 'url.' + self.remote.as_uri() + '.insteadOf', url)
        self.exists = False
        with self.assertRaises(OSError):
            repository.checkout(url, 'main')
        self.assertFalse(self.created)
        path = repository.checkout(url, 'main', create=True)
        self.assertTrue(self.created)
        self.private = False
        self.assertEqual(repository.checkout(url, 'main'), path)
        self.owner = 'other'
        with self.assertRaises(ValueError):
            repository.checkout(url, 'main')
        self.assertEqual(set(self.github_hosts), {'enterprise.example'})

    def test_open_checkout_needs_no_github_access(self):
        path = self.connect()
        original_run = subprocess.run

        def offline(arguments, **kwargs):
            if arguments[0] == 'gh':
                raise AssertionError('read-only checkout must not contact GitHub')
            return original_run(arguments, **kwargs)

        with mock.patch.object(subprocess, 'run', side_effect=offline):
            self.assertEqual(repository.open_checkout('alice/config', 'main'), path)

    def test_publish_does_not_trust_success_without_remote_reachability(self):
        path = self.connect()
        (path / 'selected.txt').write_text('owned change\n')
        commit = repository.commit_scope(path, 'main', ['selected.txt'], 'owned change')
        original_run = subprocess.run

        def false_success(arguments, **kwargs):
            if arguments[0] == 'git' and 'push' in arguments:
                return subprocess.CompletedProcess(arguments, 0, 'claimed success', '')
            return original_run(arguments, **kwargs)

        with mock.patch.object(subprocess, 'run', side_effect=false_success):
            with self.assertRaisesRegex(ValueError, 'not verified'):
                repository.publish(path, 'main', commit)
        self.assertNotEqual(self.git(self.remote, 'rev-parse', 'main'), commit)

    def test_checkout_rejects_other_owned_repository_regardless_of_visibility(self):
        self.owner = 'other'
        for private in (True, False):
            self.private = private
            with self.subTest(private=private), self.assertRaises(ValueError):
                self.connect()


if __name__ == '__main__':
    unittest.main()
