"""Prepare the release in a disposable CI checkout with full master history."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from sync_plugin_version import CATALOG_PATH, MANIFEST_PATHS, MARKETPLACE_PATHS, synchronize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
from project_state.migrations import MIGRATION_DIRECTORY, load_migrations

GUIDES = MIGRATION_DIRECTORY.as_posix()


def git(*args: str) -> str:
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def additions(base: str, tip: str) -> set[str]:
    return set(git('diff', '--no-renames', '--diff-filter=A', '--name-only',
                   base, tip, '--', GUIDES).splitlines())


def is_1_3_consolidation(last: str, commit: str, deleted: str) -> bool:
    # Only the first-parent change introducing 1.3 can retire the complete
    # published 1.2 set. A net diff alone could hide a separate deletion.
    published = git('ls-tree', '--name-only', f'{last}:{GUIDES}')
    legacy = {
        f'{GUIDES}/{name}' for name in published.splitlines()
        if re.fullmatch(r'1_2_[0-9]+(?:\.md|\.zh-CN\.md|\.py)', name)
    }
    if set(deleted.splitlines()) != legacy:
        return False
    changes = git('diff', '--no-renames', '--name-status', commit + '^1', commit, '--', GUIDES)
    expected = {f'D\t{path}' for path in legacy}
    expected.update(f'A\t{GUIDES}/1_3_0{suffix}' for suffix in ('.md', '.zh-CN.md', '.py'))
    return set(changes.splitlines()) == expected


def release_base(base: str) -> str:
    # A later push can start on top of a rejected version edit. Only trust the
    # generated release commit or the baseline predating automation.
    outputs = {'VERSION', *(p.as_posix() for p in (*MANIFEST_PATHS, *MARKETPLACE_PATHS, CATALOG_PATH))}
    history = git('log', '--first-parent', '--format=%H', base, '--', 'VERSION')
    for commit in history.splitlines():
        parents = git('show', '-s', '--format=%P', commit).split()
        if not parents or not git('ls-tree', '--name-only', commit, '--', 'scripts/advance_plugin_version.py'):
            return commit
        if len(parents) != 1:
            continue
        version = git('show', commit + ':VERSION')
        if git('show', '-s', '--format=%s', commit) != f'Release SmartKit {version}':
            continue
        paths = git('diff', '--no-renames', '--name-only', parents[0], commit)
        if set(paths.splitlines()) == outputs:
            return commit
    raise ValueError('Cannot identify the preceding SmartKit release')


def prepare(base: str) -> None:
    # A net diff misses edits reverted within the same push.
    if git('rev-list', '--first-parent', '-1', f'{base}..HEAD', '--', 'VERSION'):
        raise ValueError('Only the release job may change VERSION')
    if git('diff', '--name-only', 'HEAD', '--', 'VERSION'):
        raise ValueError('Release preparation requires a fresh checkout')
    version, drift = synchronize(ROOT, write=False)
    if drift:
        raise ValueError(f'Plugin version drift: {drift}')
    major, minor, patch = map(int, version.split('.'))

    # A newer push can overtake a slow run. Replay every unreleased mainline
    # change in order, counting a merged branch only once.
    last = release_base(base)
    if version != git('show', last + ':VERSION'):
        raise ValueError('Restore VERSION to the preceding release before retrying')
    pending = git('rev-list', '--first-parent', '--reverse', f'{last}..HEAD')
    deleted = git('diff', '--no-renames', '--diff-filter=D', '--name-only', last, 'HEAD', '--', GUIDES)

    # Count surviving guides at their latest addition so a reverted draft is harmless.
    remaining = additions(last, 'HEAD')
    introduced = {
        path: git('log', '--first-parent', '--no-renames', '--diff-filter=A', '-1',
                  '--format=%H', f'{last}..HEAD', '--', path)
        for path in remaining if path.endswith('.md') and not path.endswith('.zh-CN.md')
    }
    if deleted:
        consolidation = introduced.get(f'{GUIDES}/1_3_0.md')
        if (
            (major, minor) != (1, 2)
            or not consolidation
            or f'{GUIDES}/1_3_0.py' not in remaining
            or not is_1_3_consolidation(last, consolidation, deleted)
        ):
            raise ValueError(f'Cannot remove published migration files: {deleted}')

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
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            print(f'release_base={last}', file=output)
    print(f'Prepared SmartKit {target}')
    if '--stage' in sys.argv:
        subprocess.run(['git', 'add', '--', 'VERSION', *changed], cwd=ROOT, check=True)


if __name__ == '__main__':
    prepare(sys.argv[1])
