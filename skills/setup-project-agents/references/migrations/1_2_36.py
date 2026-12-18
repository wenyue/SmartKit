"""Preview and adopt folder ownership without overwriting either side's edits."""
from __future__ import annotations

from pathlib import Path, PurePosixPath

from project_state import config_backup as backup
from project_config import project_configuration as config
from project_config.models import DesiredFile
from project_config.planner import build_plan
from project_config.transaction import apply_plan


def migrate(target: Path, accept: str | None) -> dict:
    selected = config.binding(target)
    if selected is None or selected.mode != 'repository':
        return {'status': 'not-required', 'paths': []}
    entry = config.entry_root(target)
    manifest, previous = backup.read_backup(entry)
    scope = backup.scope_manifest(manifest['files'], manifest['directories'])
    if scope == {key: sorted(values) for key, values in manifest.items()}:
        return {'status': 'already-migrated', 'paths': []}

    local = backup.collect(target, scope)
    stored = backup.collect(entry / 'files', scope)
    for path in sorted(local.keys() & stored.keys()):
        if local[path] != stored[path]:
            raise ValueError(f'local and backed-up configuration differ: {path}; reconcile before migrating')
    additions = sorted((local.keys() | stored.keys()) - previous.keys())
    files = {**stored, **local}
    config.require_backup_binding(files, selected)
    fingerprint = config._digest(config._json({
        'target': str(target.resolve()), 'entry': str(entry.resolve()),
        'previous': backup.fingerprint(manifest, previous), 'stored': backup.fingerprint(scope, stored),
        'local': backup.fingerprint(scope, local),
    }))
    paths = ['manifest.json', *(f'files/{path}' for path in sorted(local.keys() - stored.keys()))]
    result = {'status': 'preview', 'fingerprint': fingerprint, 'scope': scope,
              'added_to_scope': additions, 'paths': paths}
    if accept is None:
        return result
    if accept != fingerprint:
        raise ValueError('migration preview no longer matches; preview again')

    desired = [DesiredFile(PurePosixPath('manifest.json'), config._json(scope))]
    desired.extend(DesiredFile(PurePosixPath('files') / path, local[path])
                   for path in sorted(local.keys() - stored.keys()))
    plan = build_plan(entry, desired)
    if migrate(target, None) != result:
        raise ValueError('configuration changed while planning migration')

    def verify() -> None:
        if backup.read_backup(entry) != (scope, files) or backup.collect(target, scope) != local:
            raise ValueError('configuration changed during migration')

    apply_plan(entry, plan, postcondition=verify)
    return {**result, 'status': 'migrated'}
