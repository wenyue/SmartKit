"""Preview and adopt folder ownership without overwriting either side's edits."""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

from project_state import config_backup as backup
from project_state.ownership import OWNERSHIP_PATH
from project_config import project_configuration as config
from project_config.catalog import parse_maintenance
from project_config.models import DesiredFile
from project_config.planner import build_plan
from project_config.transaction import TransactionError, apply_plan

LOCK = str(OWNERSHIP_PATH)


def _without_lock(manifest: dict) -> dict:
    paths = manifest.get('files')
    if not isinstance(paths, list) or LOCK not in paths:
        return manifest
    files = paths.copy()
    files.remove(LOCK)
    return {**manifest, 'files': files}


def read_snapshot(entry: Path) -> tuple[dict, dict[str, bytes]]:
    """Include a previously selected lock in the evidence, never in the new scope."""
    manifest = backup.read_object(entry, PurePosixPath('manifest.json'))
    current = _without_lock(manifest)
    files = backup.collect(entry / 'files', current, required=True)
    if current != manifest:
        lock = backup.read_file(entry / 'files', OWNERSHIP_PATH)
        if lock is None:
            raise ValueError(f'source configuration file is missing: {LOCK}')
        files[LOCK] = lock
    return manifest, files


def clean_receipt(state: dict, binding: dict) -> dict:
    # Only a subsequent apply may establish agreement with a new source fingerprint.
    result = state.copy()
    if isinstance(state.get('appliedPaths'), list):
        result['appliedPaths'] = [path for path in state['appliedPaths'] if path != LOCK]
    if isinstance(state.get('sourceManifest'), dict):
        result['sourceManifest'] = _without_lock(state['sourceManifest'])
    return backup.validate_receipt(result, binding)


def migrate(target: Path, accept: str | None) -> dict:
    selected = config.binding(target)
    if selected is None or selected.mode != 'repository':
        return {'status': 'not-required', 'paths': []}
    entry = config.entry_root(target)
    manifest, previous = read_snapshot(entry)
    current = _without_lock(manifest)
    scope = backup.scope_manifest(current['files'], current['directories'])
    update_backup = scope != {key: sorted(values) for key, values in manifest.items()}

    receipt = backup.read_file(target, config.STATE)
    target_changes: list[DesiredFile] = []
    if receipt is not None:
        state = json.loads(receipt)
        if not isinstance(state, dict) or parse_maintenance(state.get('binding')) != selected:
            raise ValueError('invalid synchronization record or binding')
        cleaned = clean_receipt(state, state['binding'])
        if cleaned != state:
            target_changes.append(DesiredFile(config.STATE, config._json(cleaned)))
    if not update_backup and not target_changes:
        return {'status': 'already-migrated', 'paths': []}

    # A different checkout may already have migrated the backup. In that case
    # leave any local drift for normal inspection and update only this receipt.
    local = backup.collect(target, scope) if update_backup else {}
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
        'local': backup.fingerprint(scope, local), 'receipt': config._digest(receipt),
    }))
    desired = [DesiredFile(PurePosixPath('manifest.json'), config._json(scope))] if update_backup else []
    desired.extend(DesiredFile(PurePosixPath('files') / path, local[path])
                   for path in sorted(local.keys() - stored.keys()))
    result = {'status': 'preview', 'fingerprint': fingerprint, 'scope': scope,
              'added_to_scope': additions, 'removed_from_scope': sorted(previous.keys() - files.keys()),
              'paths': [str(item.path) for item in desired],
              'target_paths': [str(item.path) for item in target_changes]}
    if accept is None:
        return result
    if accept != fingerprint:
        raise ValueError('migration preview no longer matches; preview again')

    plan = build_plan(entry, desired)
    target_plan = build_plan(target, target_changes)
    if migrate(target, None) != result:
        raise ValueError('configuration changed while planning migration')

    def verify() -> None:
        if backup.read_backup(entry) != (scope, files) or backup.collect(target, scope) != local:
            raise ValueError('configuration changed during migration')

    if update_backup:
        apply_plan(entry, plan, postcondition=verify)
    if target_changes:
        try:
            apply_plan(target, target_plan)
        except TransactionError as error:
            raise ValueError(f'backup migrated but receipt update failed; preview again: {error}') from error
    return {**result, 'status': 'migrated'}
