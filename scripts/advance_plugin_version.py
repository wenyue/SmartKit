"""Prepare the release in a disposable CI checkout with full master history."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from sync_plugin_version import synchronize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
from project_state.migrations import MIGRATION_DIRECTORY, load_migrations

GUIDES = MIGRATION_DIRECTORY.as_posix()


def git(*args: str) -> str:
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def additions(base: str, tip: str) -> set[str]:
    return set(git('diff', '--no-renames', '--diff-filter=A', '--name-only',
                   base, tip, '--', GUIDES).splitlines())


def prepare(base: str) -> None:
    if git('diff', '--name-only', base, 'HEAD', '--', 'VERSION'):
        raise ValueError('Only the release job may change VERSION')
    if git('diff', '--name-only', 'HEAD', '--', 'VERSION'):
        raise ValueError('Release preparation requires a fresh checkout')
    version, drift = synchronize(ROOT, write=False)
    if drift:
        raise ValueError(f'Plugin version drift: {drift}')
    major, minor, patch = map(int, version.split('.'))

    # A newer push can overtake a slow run. Replay every unreleased mainline
    # change in order, counting a merged branch only once.
    last = git('log', '--first-parent', '-1', '--format=%H', '--', 'VERSION')
    pending = git('rev-list', '--first-parent', '--reverse', f'{last}..HEAD')
    deleted = git('diff', '--no-renames', '--diff-filter=D', '--name-only', last, 'HEAD', '--', GUIDES)
    if deleted:
        raise ValueError(f'Cannot remove published migration files: {deleted}')

    # Count surviving guides at their latest addition so a reverted draft is harmless.
    remaining = additions(last, 'HEAD')
    introduced = {
        path: git('log', '--first-parent', '--no-renames', '--diff-filter=A', '-1',
                  '--format=%H', f'{last}..HEAD', '--', path)
        for path in remaining if path.endswith('.md') and not path.endswith('.zh-CN.md')
    }
    for commit in pending.splitlines():
        if commit not in introduced.values():
            patch += 1
            continue
        minor += 1
        patch = 0
        stem = f'{major}_{minor}_0'
        guide = f'{GUIDES}/{stem}'
        required = {guide + '.md', guide + '.zh-CN.md'}
        if introduced.get(guide + '.md') != commit or not required <= remaining:
            raise ValueError(f'Expected next migration {guide}.md with mirror and optional script')
        remaining.difference_update(required | {guide + '.py'})
    if remaining:
        raise ValueError(f'Unexpected migration files: {sorted(remaining)}')

    target = f'{major}.{minor}.{patch}'
    (ROOT / 'VERSION').write_bytes((target + '\n').encode())
    _, changed = synchronize(ROOT)
    load_migrations(ROOT)
    print(f'Prepared SmartKit {target}')
    if '--stage' in sys.argv:
        subprocess.run(['git', 'add', '--', 'VERSION', *changed], cwd=ROOT, check=True)


if __name__ == '__main__':
    prepare(sys.argv[1])
