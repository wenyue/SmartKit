"""Check the default branch before prompting a Git-backed project to repeat setup."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path, PurePosixPath

from project_state.config_backup import read_object
from project_state.migrations import setup_series


_ORIGIN = 'refs/remotes/origin/'


def origin_covers_migration(project: Path, required_version: str) -> bool:
    """Use the cached default branch first. Refresh only a stale or missing reference."""
    def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ['git', '-C', str(project), '-c', 'core.hooksPath=' + os.devnull, *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'Never',
                 'GIT_NO_LAZY_FETCH': '1'},
            timeout=10, check=check,
        )

    if git('rev-parse', '--is-inside-work-tree', check=False).stdout.strip() != b'true':
        return False
    config = '.agents/config.json'
    if not git('ls-files', '--', config).stdout:
        return False
    local = read_object(project, PurePosixPath(config))
    binding = local.get('maintenance', {})
    if isinstance(binding, dict) and binding.get('mode') in ('local-only', 'repository'):
        return False
    if b'origin' not in git('remote').stdout.splitlines():
        return False

    def covers(ref: str) -> bool:
        # ls-tree distinguishes a missing project config from an unreadable Git object.
        entry = git('ls-tree', '-z', ref, '--', config).stdout
        if not entry:
            return False
        mode, kind, oid = entry.partition(b'\t')[0].split()
        if mode not in (b'100644', b'100755') or kind != b'blob':
            raise ValueError('upstream project configuration is not a regular file')
        document = json.loads(git('cat-file', 'blob', oid.decode('ascii')).stdout)
        if not isinstance(document, dict):
            raise ValueError('upstream project configuration must be an object')
        version = document.get('setupVersion')
        return version is not None and setup_series(version) >= setup_series(required_version)

    def cached_covers(ref: str) -> bool:
        try:
            return covers(ref)
        except (ValueError, subprocess.CalledProcessError):
            # Refresh a missing or unreadable cached config before making the decision.
            return False

    cached = git('symbolic-ref', '-q', _ORIGIN + 'HEAD', check=False).stdout.strip().decode()
    if cached.startswith(_ORIGIN) and cached_covers(cached):
        return True

    # Resolve the current default even if origin changed branches since this clone was made.
    head = git('ls-remote', '--symref', 'origin', 'HEAD').stdout.decode().splitlines()
    prefix, suffix = 'ref: refs/heads/', '\tHEAD'
    for line in head:
        if line.startswith(prefix) and line.endswith(suffix):
            branch = line[len(prefix):-len(suffix)]
            break
    else:
        raise ValueError('origin does not advertise a default branch')
    ref = _ORIGIN + branch
    if ref != cached and cached_covers(ref):
        covered = True
    else:
        git('fetch', '--no-tags', '--no-recurse-submodules', '--no-write-fetch-head',
            '--no-auto-maintenance', '--refmap=', 'origin', '+refs/heads/' + branch + ':' + ref)
        covered = covers(ref)
    if cached != ref:
        # Remember a missing or renamed default so the next check can use local evidence.
        git('remote', 'set-head', 'origin', branch)
    return covered
