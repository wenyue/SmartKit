"""Explicit one-time migration of a repository binding and its synchronization receipt."""
from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path, PurePosixPath

from project_state import config_backup as backup
from project_state.paths import confined_target

from project_config import project_configuration as config
from project_config import repository
from project_config.catalog import parse_maintenance
from project_config.models import DesiredFile
from project_config.planner import build_plan
from project_config.transaction import apply_plan


# The binding must be proved against the full original snapshot before 1.2.36 retires the lock.
_folder_migration = runpy.run_path(str(confined_target(Path(__file__).parent, PurePosixPath('1_2_36.py'))))
read_snapshot = _folder_migration['read_snapshot']
clean_receipt = _folder_migration['clean_receipt']


def migrate(target: Path, directory: str, accept: str | None, *, git_root: Path | None) -> dict:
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
