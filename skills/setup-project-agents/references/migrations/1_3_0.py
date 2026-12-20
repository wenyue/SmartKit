"""Migrate repository bindings and folder ownership under separate approvals."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath

from project_state import config_backup as backup
from project_state.ownership import OWNERSHIP_PATH
from project_config import project_configuration as config
from project_config import repository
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


def migrate_binding(target: Path, directory: str, accept: str | None, *, git_root: Path | None) -> dict:
    original = backup.read_file(target, config.CONFIG)
    if original is None:
        raise ValueError('there is no existing repository binding to migrate')
    document = json.loads(original)
    old = document.get('maintenance')
    if not isinstance(old, dict) or old.get('mode') != 'repository':
        raise ValueError('migration requires an existing repository binding')
    if 'entry' not in old and old.get('entryDirectory') == directory:
        parse_maintenance(old)
        if backup.read_file(target, config.STATE) is not None:
            clean_receipt(backup.read_object(target, config.STATE), old)
        return {'status': 'already-migrated', 'paths': []}
    if 'entry' not in old:
        raise ValueError('use the normal binding workflow to change a current directory')
    selected = {**old, 'entryDirectory': directory}
    del selected['entry']
    binding = parse_maintenance(selected)
    selected = config.binding_document(binding)
    checkout = repository.open_checkout(binding.repository, binding.branch)
    _, entry = config.resolve_entry(checkout, binding)
    manifest, contents = read_snapshot(entry)
    config.require_backup_binding(contents, binding)
    if git_root is not None and backup.read_file(git_root, backup.WIKI_SYNC_PATH) is not None:
        owner = config.binding(git_root) if git_root.resolve() != target.resolve() else None
        if owner is None or owner.mode != 'repository' or owner == binding:
            raise ValueError('verify and migrate the independent OpenWiki receipt before rebinding')
        owner_wiki = config.entry_root(git_root) / config.WIKI_STORAGE
        config._state(git_root, owner_wiki, wiki_root=git_root)
    changes = [DesiredFile(config.CONFIG, config._json({**document, 'maintenance': selected}))]
    receipt_bytes = backup.read_file(target, config.STATE)
    if receipt_bytes is not None:
        receipt = backup.read_object(target, config.STATE)
        clean_receipt(receipt, old)
        previous = dict(contents)
        if str(config.CONFIG) in previous:
            remote_config = json.loads(previous[str(config.CONFIG)])
            remote_binding = parse_maintenance(remote_config.pop('maintenance', None))
            if remote_binding != binding or remote_config != {k: v for k, v in document.items() if k != 'maintenance'}:
                raise ValueError('backed-up configuration differs beyond the binding')
            previous[str(config.CONFIG)] = original
        if receipt['sourceManifest'] != manifest or receipt['sourceFingerprint'] != backup.fingerprint(manifest, previous):
            raise ValueError('source no longer proves the agreed baseline; preserve the receipt and resolve differences first')
        changes.append(DesiredFile(config.STATE, config._json({
            **receipt, 'binding': selected, 'source': str(entry),
            'sourceFingerprint': backup.fingerprint(manifest, contents),
        })))
    fingerprint = hashlib.sha256(config._json({
        'target': str(target.resolve()), 'directory': directory,
        'config': hashlib.sha256(original).hexdigest(),
        'receipt': hashlib.sha256(receipt_bytes).hexdigest() if receipt_bytes is not None else None,
        'source': backup.fingerprint(manifest, contents),
    })).hexdigest()
    result = {'status': 'preview', 'fingerprint': fingerprint,
              'paths': [str(change.path) for change in changes], 'directory': directory}
    if accept is not None:
        if accept != fingerprint:
            raise ValueError('migration preview no longer matches; preview again')
        plan = build_plan(target, changes)
        if backup.read_file(target, config.CONFIG) != original or backup.read_file(target, config.STATE) != receipt_bytes:
            raise ValueError('binding or receipt changed while preparing migration')
        live_manifest, live_contents = read_snapshot(config.resolve_entry(checkout, binding)[1])
        if backup.fingerprint(live_manifest, live_contents) != backup.fingerprint(manifest, contents):
            raise ValueError('source changed while preparing migration')
        apply_plan(target, plan)
        result['status'] = 'migrated'
    return result


def migrate_folders(target: Path, accept: str | None) -> dict:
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
    if migrate_folders(target, None) != result:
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
