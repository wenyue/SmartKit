"""Exercise the release job against real first-parent Git history."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDES = Path('skills/setup-project-agents/references/migrations')


class AdvancePluginVersionTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for folder in ('.claude-plugin', '.codex-plugin', '.cursor-plugin', '.qoder-plugin',
                       '.github/plugin', 'setup-assets/catalog', 'runtime/project_state'):
            shutil.copytree(ROOT / folder, self.root / folder)
        # Keep unpublished guides from the developer's checkout out of the baseline.
        (self.root / GUIDES).mkdir(parents=True)
        for suffix in ('.md', '.zh-CN.md', '.py'):
            relative = GUIDES / ('1_2_35' + suffix)
            shutil.copyfile(ROOT / relative, self.root / relative)
        for name in ('advance_plugin_version.py', 'sync_plugin_version.py'):
            (self.root / 'scripts').mkdir(exist_ok=True)
            shutil.copyfile(ROOT / 'scripts' / name, self.root / 'scripts' / name)
        shutil.copyfile(ROOT / 'skills/registry.json', self.root / 'skills/registry.json')
        for entry in ROOT.glob('skills/rule-*/SKILL.md'):
            target = self.root / entry.relative_to(ROOT)
            target.parent.mkdir(parents=True)
            shutil.copyfile(entry, target)
        self.version = self.root / 'VERSION'
        shutil.copyfile(ROOT / 'VERSION', self.version)
        self.major, self.minor, self.patch = map(int, self.version.read_text().split('.'))
        self.git('init', '-q', '-b', 'master')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.org')
        self.commit()

    def git(self, *args: str) -> str:
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def commit(self) -> None:
        self.git('add', '.')
        self.git('commit', '--allow-empty', '-qm', 'Change')

    def prepare(self, *args: str, base: str = 'HEAD^1', success: bool = True) -> str:
        result = subprocess.run(
            [sys.executable, '-B', 'scripts/advance_plugin_version.py', base, *args],
            cwd=self.root, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stderr

    def test_merge_counts_once_and_release_resumes_after_last_version(self):
        self.git('checkout', '-qb', 'feature')
        self.commit()
        self.commit()
        self.git('checkout', '-q', 'master')
        self.git('merge', '--no-ff', '-qm', 'Merge', 'feature')
        self.commit()
        (self.root / 'unrelated').touch()
        self.prepare('--stage')
        self.assertEqual(self.version.read_text().strip(), f'{self.major}.{self.minor}.{self.patch + 2}')
        self.assertEqual(len(self.git('diff', '--cached', '--name-only').splitlines()), 9)
        self.assertEqual(self.git('ls-files', '--others'), 'unrelated')
        self.git('commit', '-qm', 'Release SmartKit ' + self.version.read_text().strip())
        self.commit()
        self.prepare()
        self.assertEqual(self.version.read_text().strip(), f'{self.major}.{self.minor}.{self.patch + 3}')
        self.assertFalse(self.git('diff', '--cached', '--name-only'))
        self.assertIn('fresh checkout', self.prepare('--stage', success=False))
        self.assertEqual(self.version.read_text().strip(), f'{self.major}.{self.minor}.{self.patch + 3}')

    def add_next_migration(self, *, script: bool = False) -> None:
        stem = f'{self.major}_{self.minor + 1}_0'
        for suffix in ('.md', '.zh-CN.md', '.py') if script else ('.md', '.zh-CN.md'):
            (self.root / GUIDES / (stem + suffix)).touch(exist_ok=False)

    def test_migration_resets_patch_then_next_change_increments_it(self):
        self.add_next_migration(script=True)
        self.commit()
        self.commit()
        self.prepare('--stage')
        self.assertEqual(self.version.read_text().strip(), f'{self.major}.{self.minor + 1}.1')
        self.assertEqual(len(self.git('diff', '--cached', '--name-only').splitlines()), 9)

    def test_deletion_of_published_guide_mirror_or_script_blocks_release(self):
        for suffix in ('.md', '.zh-CN.md', '.py'):
            with self.subTest(suffix=suffix):
                path = GUIDES / ('1_2_35' + suffix)
                (self.root / path).unlink()
                self.commit()
                self.assertIn(path.as_posix(), self.prepare('--stage', success=False))
                self.assertFalse(self.git('status', '--porcelain'))
                self.git('revert', '--no-edit', 'HEAD')

    def test_reverted_unpublished_migration_does_not_block_release(self):
        self.add_next_migration()
        self.commit()
        self.git('revert', '--no-edit', 'HEAD')
        self.prepare('--stage')
        self.assertEqual(self.version.read_text().strip(), f'{self.major}.{self.minor}.{self.patch + 2}')

    def test_reintroduced_guide_advances_minor_at_the_last_addition(self):
        self.add_next_migration()
        self.commit()
        self.git('revert', '--no-edit', 'HEAD')
        self.git('checkout', '-qb', 'feature')
        self.git('revert', '--no-edit', 'HEAD')
        self.git('checkout', '-q', 'master')
        self.git('merge', '--no-ff', '-qm', 'Reintroduce', 'feature')
        self.prepare()
        self.assertEqual(self.version.read_text().strip(), f'{self.major}.{self.minor + 1}.0')

    def test_reverted_version_edit_cannot_hide_published_deletion(self) -> None:
        base = self.git('rev-parse', 'HEAD')
        original = self.version.read_bytes()
        for suffix in ('.md', '.zh-CN.md', '.py'):
            (self.root / GUIDES / ('1_2_35' + suffix)).unlink()
        self.version.write_text('99.0.0\n')
        self.commit()
        self.version.write_bytes(original)
        self.commit()
        self.commit()
        self.assertIn('Only the release job', self.prepare('--stage', base=base, success=False))
        # The next push must not mistake the rejected edit for a release either.
        self.assertIn('Cannot remove published', self.prepare('--stage', success=False))
        self.assertFalse(self.git('status', '--porcelain'))

    def test_invalid_guide_and_manual_version_fail_before_staging(self):
        (self.root / GUIDES / '99_1_0.md').touch()
        self.commit()
        self.assertIn('Expected next migration', self.prepare('--stage', success=False))
        self.version.write_text('99.0.0\n')
        self.commit()
        self.assertIn('Only the release job', self.prepare('--stage', success=False))
        self.assertFalse(self.git('status', '--porcelain'))
