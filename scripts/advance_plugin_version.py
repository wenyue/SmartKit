"""Prepare the release in a disposable CI checkout with full master history."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from sync_plugin_version import synchronize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
from project_state.migrations import load_migrations

CATALOG = 'setup-assets/catalog/migrations.json'
GUIDES = 'skills/setup-project-agents/references/migrations'


def git(*args: str) -> str:
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def additions(base: str, tip: str) -> set[str]:
    return set(git('diff', '--no-renames', '--diff-filter=A', '--name-only',
                   base, tip, '--', GUIDES).splitlines())


def prepare(base: str) -> None:
    if git('diff', '--name-only', base, 'HEAD', '--', 'VERSION', CATALOG):
        raise ValueError('Only the release job may change VERSION and migrations.json')
    if git('diff', '--name-only', 'HEAD', '--', 'VERSION', CATALOG):
        raise ValueError('Release preparation requires a fresh checkout')
    version, drift = synchronize(ROOT, write=False)
    if drift:
        raise ValueError(f'Plugin version drift: {drift}')
    major, minor, patch = map(int, version.split('.'))
    catalog = ROOT / CATALOG
    document = json.loads(catalog.read_bytes())
    entries = document['migrations']
    original_count = len(entries)

    # A newer push can overtake a slow run. Replay every unreleased mainline
    # change in order, counting a merged branch only once.
    last = git('log', '--first-parent', '-1', '--format=%H', '--', 'VERSION')
    pending = git('rev-list', '--first-parent', '--reverse', f'{last}..HEAD')
    # A migration can be corrected or reverted before publication. Only register
    # guides that survive in the tested tree, at their latest mainline addition.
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
        entry = {'version': f'{major}.{minor}.0', 'guide': f'references/migrations/{stem}.md'}
        if guide + '.py' in remaining:
            entry['script'] = f'references/migrations/{stem}.py'
        entries.append(entry)
        remaining.difference_update(required | {guide + '.py'})
    if remaining:
        raise ValueError(f'Unexpected migration files: {sorted(remaining)}')

    target = f'{major}.{minor}.{patch}'
    (ROOT / 'VERSION').write_bytes((target + '\n').encode())
    _, changed = synchronize(ROOT)
    paths = ['VERSION', *changed]
    if len(entries) != original_count:
        catalog.write_bytes((json.dumps(document, ensure_ascii=False, indent=2) + '\n').encode())
        paths.append(CATALOG)
    load_migrations(ROOT)
    print(f'Prepared SmartKit {target}')
    if '--stage' in sys.argv:
        subprocess.run(['git', 'add', '--', *paths], cwd=ROOT, check=True)


if __name__ == '__main__':
    prepare(sys.argv[1])
