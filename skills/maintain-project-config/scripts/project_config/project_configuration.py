"""Back up and restore complete project configuration files.

Repository scope is authoritative; setup rendering keeps its own checks.
"""
from __future__ import annotations

import difflib
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Literal, Mapping, Sequence

from project_state import config_backup as backup
from project_state.paths import confined_target, is_link_like

from . import repository
from .catalog import parse_maintenance
from .models import ChangeKind, DesiredFile, MaintenanceConfig, Plan
from .planner import CODEX_CONFIG, build_plan
from .transaction import TransactionError, apply_plan

CONFIG = PurePosixPath('.agents/config.json')
STATE = backup.SYNC_PATH
WIKI_FILES = ('AGENTS.md', 'CLAUDE.md', '.openwikiignore')
WIKI_DIRECTORY = PurePosixPath('openwiki')
WIKI_STORAGE = PurePosixPath('wiki')
HostSettings = Literal['keep', 'sync']
HOST_SETTINGS = frozenset({
    '.codex/config.toml', '.codex/rules/setup-project-agents.rules', '.cursor/cli.json',
})


def conflicts_with_host_settings(kept: frozenset[str], paths: Sequence[PurePosixPath]) -> bool:
    return any(str(path).casefold() in kept for path in paths)


def _in_scope(path: str, keep: bool) -> bool:
    if not keep:
        return True
    name = path.casefold()
    if name in HOST_SETTINGS:
        return False
    if any(name.startswith(p + '/') or p.startswith(name + '/') for p in HOST_SETTINGS):
        raise ValueError(f'file or directory conflicts with preserved host settings: {path}')
    return True


def _scoped(files: Mapping[str, bytes], keep: bool) -> dict[str, bytes]:
    return {path: content for path, content in files.items() if _in_scope(path, keep)}


@dataclass(frozen=True)
class _BackupUpdate:
    root: Path
    plan: Plan
    original: DesiredFile


@dataclass(frozen=True)
class ConfigurationUpdate:
    """Frozen final config and receipt writes, with an optional backed-up config.

    The caller keeps exclusive access through apply and recovery. Handled failures
    restore owned writes; TransactionError retains failed rollback diagnostics and
    third-party changes. Earlier generated-source writes are outside this update.
    """
    target: Path
    plan: Plan
    source_fingerprint: str | None
    backup_update: _BackupUpdate | None

    def apply(self) -> list[str]:
        restore_plan: Plan | None = None
        source_committed = False
        source_error: TransactionError | None = None

        def verify() -> None:
            if require_converged(self.target) != self.source_fingerprint:
                raise ValueError('configuration source changed during final configuration update')

        def commit_backup() -> None:
            nonlocal restore_plan, source_committed, source_error
            if self.backup_update is None:
                verify()
                return
            update = self.backup_update

            def source_postcondition() -> None:
                nonlocal restore_plan
                verify()
                # Capture the owned postimage before the source transaction verifies it.
                restore_plan = build_plan(update.root, [update.original])

            try:
                apply_plan(update.root, update.plan, postcondition=source_postcondition)
            except TransactionError as error:
                source_error = error
                raise
            source_committed = True

        try:
            apply_plan(self.target, self.plan, postcondition=commit_backup)
        except TransactionError as error:
            # The outer transaction unwraps nested errors; retain source rollback failures.
            rollback_errors = [*(source_error.rollback_errors if source_error else ()), *error.rollback_errors]
            if source_committed:
                assert self.backup_update is not None and restore_plan is not None
                try:
                    apply_plan(self.backup_update.root, restore_plan)
                except TransactionError as rollback_error:
                    rollback_errors.append(rollback_error)
            if rollback_errors:
                raise TransactionError(error.original_error, tuple(rollback_errors)) from error
            raise
        return [str(change.path) for change in self.plan.changes if change.kind is not ChangeKind.UNCHANGED]


def prepare_config_update(target: Path, content: bytes) -> ConfigurationUpdate:
    """Freeze a config update and its backup/receipt without changing storage."""
    desired = [DesiredFile(CONFIG, content)]
    source_fingerprint: str | None = None
    backup_update: _BackupUpdate | None = None
    selected = binding(target)
    if selected is not None and selected.mode == 'repository':
        entry, files, state, report = _observe(target)
        if report['changes']:
            raise ValueError('configuration source or target changed before final configuration update')
        if str(CONFIG) in files:
            source_path = PurePosixPath('files') / CONFIG
            original = DesiredFile(source_path, files[str(CONFIG)])
            if original.content != content:
                backup_update = _BackupUpdate(entry, build_plan(entry, [DesiredFile(source_path, content)]), original)
            files[str(CONFIG)] = content
        manifest = report['scope']
        source_fingerprint = backup.fingerprint(manifest, files)
        desired.append(_state_file(target, entry, manifest, files, automatic=state['automatic'],
                                   keep=bool(report.get('excluded_paths'))))
    return ConfigurationUpdate(target, build_plan(target, desired), source_fingerprint, backup_update)


def _json(content: object) -> bytes:
    return (json.dumps(content, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')


def project_document(target: Path) -> dict:
    return backup.read_optional_object(target, CONFIG) or {}


def binding(target: Path) -> MaintenanceConfig | None:
    return parse_maintenance(project_document(target).get('maintenance'))


def binding_document(value: MaintenanceConfig) -> dict:
    data = {key: item for key, item in asdict(value).items() if item is not None}
    if value.entry_directory is not None:
        data['entryDirectory'] = data.pop('entry_directory')
    return data


def entry_prefix(value: MaintenanceConfig) -> PurePosixPath:
    if value.mode != 'repository' or value.entry_directory is None:
        raise ValueError('project needs an explicit repository entryDirectory')
    return PurePosixPath(value.entry_directory)


def resolve_entry(checkout: Path, value: MaintenanceConfig, *,
                  allow_initialize: bool = False) -> tuple[PurePosixPath, Path]:
    """Resolve the selected directory only; initialization is restricted to bind."""
    checkout = checkout.absolute()
    prefix = entry_prefix(value)
    entry = confined_target(checkout, prefix)
    current = entry
    while current != checkout:
        marker = current / '.git'
        if is_link_like(marker) or marker.exists():
            raise ValueError('configuration directory must stay in the bound checkout')
        current = current.parent
    manifest = confined_target(entry, PurePosixPath('manifest.json'))
    if not manifest.is_file() and (not allow_initialize or manifest.exists()):
        raise ValueError('configured directory requires a regular manifest.json')
    return prefix, entry


def entry_root(target: Path) -> Path:
    value = binding(target)
    if value is None or value.mode != 'repository':
        raise ValueError('project has no repository maintenance binding; bind the selected source first')
    return resolve_entry(repository.open_checkout(value.repository, value.branch), value)[1]


def require_backup_binding(files: Mapping[str, bytes], selected: MaintenanceConfig) -> None:
    if str(CONFIG) not in files:
        return
    document = json.loads(files[str(CONFIG)])
    source = parse_maintenance(document.get('maintenance')) if isinstance(document, dict) else None
    if (source is None or source.mode != 'repository' or source.branch != selected.branch
            or source.entry_directory != selected.entry_directory
            or source.repository != selected.repository):
        raise ValueError('backed-up .agents/config.json must retain the selected maintenance binding')


def _digest(content: bytes | None) -> str | None:
    return hashlib.sha256(content).hexdigest() if content is not None else None


def _wiki_path(path: PurePosixPath) -> bool:
    return str(path) in WIKI_FILES or WIKI_DIRECTORY in path.parents


def _read_snapshot(entry: Path, *, wiki: bool) -> tuple[dict, dict[str, bytes]]:
    if wiki and not entry.exists():
        return {'files': [], 'directories': []}, {}
    if wiki:
        manifest = backup.read_object(entry, PurePosixPath('manifest.json'))
        files, directories = backup.manifest_paths(manifest)
        if set(files) - set(WIKI_FILES) or set(directories) - {str(WIKI_DIRECTORY)}:
            raise ValueError('nested OpenWiki backup contains paths outside the Wiki scope')
        return manifest, backup.collect(entry / 'files', manifest, required=True)
    manifest, files = backup.read_backup(entry)
    backup.require_current_scope(manifest)
    return manifest, files


def _state(target: Path, entry: Path, *, wiki_root: Path | None) -> dict:
    current = binding(target)
    path = backup.WIKI_SYNC_PATH if wiki_root else STATE
    receipt_root = wiki_root or target
    state = backup.read_optional_object(receipt_root, path)
    if state is not None:
        recorded = state.get('binding')
        selected = recorded if parse_maintenance(recorded) == current else binding_document(current)
        backup.validate_receipt(state, selected)
        if wiki_root and (state['source'] != str(entry) or state['automatic'] or any(
                not _wiki_path(backup.backup_path(value)) for value in state['appliedPaths'])):
            raise ValueError('OpenWiki synchronization record is invalid or belongs to another project')
        return state
    return {'binding': binding_document(current), 'source': str(entry),
            'sourceFingerprint': None, 'appliedPaths': [], 'automatic': False}


def _state_file(target: Path, entry: Path, manifest: dict, files: Mapping[str, bytes],
                *, automatic: bool = False, wiki: bool = False, keep: bool = False) -> DesiredFile:
    selected = binding_document(binding(target))
    if str(CONFIG) in files:
        selected = json.loads(files[str(CONFIG)])['maintenance']
    return DesiredFile(backup.WIKI_SYNC_PATH if wiki else STATE, _json({'binding': selected,
        'source': str(entry), 'sourceFingerprint': backup.fingerprint(manifest, files),
        'sourceManifest': manifest, 'appliedPaths': sorted(files), 'automatic': automatic,
        **({'hostSettings': 'keep'} if keep else {})}))


def initialize_entry(target: Path, entry: Path, paths: Sequence[str], *,
                     config_content: bytes | None = None) -> None:
    """Capture selected files/directories, or existing default configuration paths."""
    if any(entry.iterdir()):
        raise ValueError('configuration entry is not empty; inspect and connect the existing entry')
    # A new binding can add the first file under a selected .agents directory.
    selections = [path for path in paths if not (path == '.agents' and config_content is not None
                                                 and not (target / '.agents').exists())]
    manifest = (backup.selected_manifest(target, selections) if selections or not paths
                else {'files': [], 'directories': []})
    if config_content is not None and (not paths or '.agents' in paths):
        manifest = backup.scope_manifest(manifest['files'], [*manifest['directories'], '.agents'])
    files = backup.collect(target, manifest, required=True)
    if config_content is not None and '.agents' in manifest['directories']:
        files[str(CONFIG)] = config_content
    desired = [DesiredFile(PurePosixPath('files') / path, content) for path, content in files.items()]
    desired.append(DesiredFile(PurePosixPath('manifest.json'), _json(manifest)))
    apply_plan(entry, build_plan(entry, desired), postcondition=lambda: backup.read_backup(entry))


def _observe(target: Path, *, wiki_root: Path | None = None, host_settings: HostSettings | None = None) -> tuple[Path, dict, dict, dict]:
    entry = entry_root(target)
    if wiki_root:
        entry = confined_target(entry, WIKI_STORAGE)
        if backup.read_file(wiki_root, WIKI_DIRECTORY / '.run.json') is not None:
            raise ValueError('finish the active OpenWiki run before restoring or adopting the Wiki')
    manifest, files = _read_snapshot(entry, wiki=wiki_root is not None)
    state = _state(target, entry, wiki_root=wiki_root)
    if wiki_root and state['sourceFingerprint'] is not None and not entry.exists():
        raise ValueError('the previously applied OpenWiki backup is missing')
    local_root = wiki_root or target
    if host_settings not in (None, 'keep', 'sync'):
        raise ValueError('host settings must be keep or sync')
    keep = (host_settings or state.get('hostSettings')) == 'keep' and wiki_root is None
    files = _scoped(files, keep)
    previous_manifest = state.get('sourceManifest')
    previous_files = _scoped(backup.collect(local_root, previous_manifest), keep) if previous_manifest else {}
    # Review local additions in retired scope before saving or explicitly removing them.
    paths = set(files) | set(state['appliedPaths']) | set(previous_files)
    if previous_manifest != manifest:
        paths.update(backup.collect(local_root, manifest))
    if str(CONFIG) not in files:
        paths.discard(str(CONFIG))  # Retiring a backup's scope does not erase the live binding.
    current = {path: backup.read_file(local_root, backup.backup_path(path)) for path in paths if _in_scope(path, keep)}
    target_config = project_document(target)
    require_backup_binding(files, binding(target))
    changes, diffs = [], {}
    for path, actual in sorted(current.items()):
        desired = files.get(path)
        if actual == desired:
            continue
        changes.append(path)
        try:
            diffs[path] = ''.join(difflib.unified_diff(
                (actual or b'').decode('utf-8').splitlines(True), (desired or b'').decode('utf-8').splitlines(True),
                fromfile='target/' + path, tofile='source/' + path))
            if not diffs[path]:
                diffs[path] = 'File added' if actual is None else 'File deleted'
        except UnicodeDecodeError:
            diffs[path] = 'Binary file differs'
    source_fingerprint = backup.fingerprint(manifest, files)
    previous_fingerprint = state['sourceFingerprint']
    source_changed = previous_fingerprint is not None and previous_fingerprint != source_fingerprint
    # Retain the old scope: the new manifest can hide local edits or include existing local files.
    source_updates_only = (bool(changes) and source_changed and previous_manifest is not None
                           and backup.fingerprint(previous_manifest, previous_files) == previous_fingerprint
                           and all(path in previous_files or current[path] is None for path in changes))
    observation = {'source': str(entry), 'changes': changes, 'conflicts': changes, 'diffs': diffs,
                   'source_fingerprint': source_fingerprint,
                   'source_changed_since_sync': source_changed,
                   'source_updates_only': source_updates_only,
                   'local_updates_only': bool(changes) and previous_fingerprint == source_fingerprint,
                   'automatic': state['automatic'], 'scope': manifest}
    if wiki_root:
        observation['wiki_root'] = str(wiki_root)
    if keep:
        observation['excluded_paths'] = sorted(HOST_SETTINGS)
    observation['fingerprint'] = _digest(_json({'observation': observation,
        'current': {path: _digest(content) for path, content in current.items()}, 'config': target_config, 'state': state}))
    return entry, files, state, observation


def inspect(target: Path, *, wiki_root: Path | None = None, host_settings: HostSettings | None = None) -> dict:
    """Read backup scope and drift without fetching, parsing native files or writing."""
    selected = binding(target)
    if selected is None or selected.mode != 'repository':
        if host_settings is not None:
            raise ValueError('host settings selection requires repository maintenance')
        return {'mode': selected.mode if selected else 'unselected', 'selection_required': selected is None}
    return {'mode': 'repository', **_observe(target, wiki_root=wiki_root, host_settings=host_settings)[3]}


def reconcile(target: Path, *, adopt_local: bool = False, accept_plan: str | None = None,
              verify_scope: Callable[[dict], None] | None = None) -> dict:
    """Classify drift against the last agreement; plan only authorized local saves."""
    report = inspect(target)
    if report['mode'] != 'repository':
        raise ValueError('reconciliation needs a repository maintenance binding')
    if accept_plan is not None and not (adopt_local and report['local_updates_only']):
        raise ValueError('reviewed local adoption plan is no longer available')
    if not report['changes']:
        return {'status': 'in-sync', **report}
    if report['source_updates_only']:
        return {'status': 'source-updated', **report}
    if not (adopt_local and report['local_updates_only']):
        return {'status': 'needs-choice', **report}
    preview = accept_plan is None
    result = adopt(target, report['changes'], accept_existing=report['fingerprint'],
                   preview=preview, accept_plan=accept_plan, verify_scope=verify_scope)
    return {'status': 'planned' if preview else 'adopted', **result}


def _matches_receipt(entry: Path, files: Mapping[str, bytes], state: dict, report: dict) -> bool:
    return (state['source'] == str(entry) and state['sourceFingerprint'] == report['source_fingerprint']
            and state.get('sourceManifest') == report['scope'] and state['appliedPaths'] == sorted(files)
            and (state.get('hostSettings') == 'keep') == bool(report.get('excluded_paths')))


def applied_files(target: Path) -> dict[str, bytes]:
    """Return only the bytes agreed by this checkout, its receipt and the current backup."""
    selected = binding(target)
    if not selected or selected.mode != 'repository':
        return {}
    entry, files, state, report = _observe(target)
    return files if not report['changes'] and _matches_receipt(entry, files, state, report) else {}


def kept_host_paths(target: Path) -> frozenset[str]:
    """Local rendering needs the checkout preference even when the source is offline."""
    selected = binding(target)
    if selected and selected.mode == 'repository':
        state = backup.read_optional_object(target, STATE)
        if state and state.get('hostSettings') == 'keep':
            if parse_maintenance(state.get('binding')) != selected:
                raise ValueError('host settings preference belongs to another binding')
            backup.validate_receipt(state, state['binding'])
            return HOST_SETTINGS
    return frozenset()


def require_converged(target: Path, *, wiki_root: Path | None = None) -> str | None:
    report = inspect(target, wiki_root=wiki_root)
    if report['mode'] != 'repository':
        return None
    if report['changes']:
        raise ValueError('project configuration differs from its source; inspect/apply or explicitly adopt before continuing')
    return report['source_fingerprint']


def apply(target: Path, *, accept_existing: str | None = None,
          automatic: bool | None = None, wiki_root: Path | None = None,
          host_settings: HostSettings | None = None, verify_restored: Callable[[], None] | None = None) -> dict:
    """Restore selected files only after exact inspection acceptance of any differences."""
    entry, files, state, report = _observe(target, wiki_root=wiki_root, host_settings=host_settings)
    keep = bool(report.get('excluded_paths'))
    if accept_existing is not None and accept_existing != report['fingerprint']:
        raise ValueError('reviewed configuration fingerprint changed')
    if report['changes'] and accept_existing is None:
        raise ValueError('project configuration conflict; inspect differences and choose keep local or '
                         'use the configuration repository before accepting the exact restoration: '
                         + ', '.join(report['changes']))
    automatic = state['automatic'] if automatic is None else automatic
    receipt = backup.WIKI_SYNC_PATH if wiki_root else STATE
    receipt_matches = _matches_receipt(entry, files, state, report) and automatic == state['automatic']
    scope = {'excluded_paths': report['excluded_paths']} if keep else {}
    if not report['changes'] and (receipt_matches or (wiki_root and not entry.exists())):
        return {'mode': 'repository', 'applied': False, 'skipped': True, 'source': str(entry), **scope,
                'managed_paths': sorted([*files, str(receipt)]), 'changed_paths': []}
    desired, deletes = [], []
    for path in sorted(set(files) | set(state['appliedPaths']) | set(report['changes'])):
        if not _in_scope(path, keep):
            continue
        relative = backup.backup_path(path)
        content = files.get(path)
        if content is None:
            if relative != CONFIG:
                deletes.append(relative)
        else:
            desired.append(DesiredFile(relative, content))
    manifest = report['scope']
    desired.append(_state_file(target, entry, manifest, files, automatic=automatic, wiki=wiki_root is not None, keep=keep))
    # .agents also contains local state; remove only reviewed configuration leaves there.
    replace_roots = [PurePosixPath(value) for value in manifest['directories']
                     if not any(PurePosixPath(value) in state_path.parents for state_path in backup.LOCAL_STATE)
                     and not (keep and value.casefold() in ('.codex', '.cursor'))]
    plan = build_plan(wiki_root or target, desired, delete_paths=deletes, replace_roots=replace_roots,
                      agent_config=CODEX_CONFIG if keep else None)
    if _observe(target, wiki_root=wiki_root, host_settings=host_settings)[3]['fingerprint'] != report['fingerprint']:
        raise ValueError('configuration changed while planning')
    def postcondition() -> None:
        after = _observe(target, wiki_root=wiki_root)[3]
        if after['changes'] or after['source_fingerprint'] != report['source_fingerprint']:
            raise ValueError('configuration changed during application')
        if verify_restored is not None:
            verify_restored()
    apply_plan(wiki_root or target, plan, postcondition=postcondition)
    return {'mode': 'repository', 'applied': True, 'skipped': False, 'source': str(entry), **scope,
            'managed_paths': sorted([*files, str(receipt), *([] if wiki_root else [str(CONFIG)])]),
            'changed_paths': [str(item.path) for item in plan.changes if item.kind is not ChangeKind.UNCHANGED]}


def adopt(target: Path, paths: Sequence[str], *,
          all_paths: bool = False, accept_existing: str | None = None,
          wiki_root: Path | None = None, preview: bool = False,
          accept_plan: str | None = None,
          verify_scope: Callable[[dict], None] | None = None) -> dict:
    """Back up accepted files after checking the proposed scope on writes only."""
    entry, files, state, report = _observe(target, wiki_root=wiki_root)
    keep = bool(report.get('excluded_paths'))
    if accept_existing is not None and accept_existing != report['fingerprint']:
        raise ValueError('reviewed configuration fingerprint changed')
    if not paths and not all_paths:
        raise ValueError('adoption requires explicit files or --all')
    if all_paths and paths:
        raise ValueError('--all cannot be combined with selected files')
    requested = set(paths)
    if keep and any(path.casefold() in HOST_SETTINGS for path in paths):
        raise ValueError('cannot adopt preserved host settings')
    if accept_existing is not None and (all_paths or requested - set(report['changes'])):
        raise ValueError('guarded adoption requires exact differing files from the inspection')
    previous = set(files)
    local_root = wiki_root or target
    manifest = report['scope']
    if all_paths:
        files = backup.collect(local_root, manifest)
        manifest['files'] = [path for path in manifest['files'] if path in files]
    else:
        for value in paths:
            relative = backup.backup_path(value)
            destination = confined_target(local_root, relative)
            valid_wiki_path = (destination.is_dir() if relative == WIKI_DIRECTORY
                               else value in WIKI_FILES and not destination.is_dir())
            if wiki_root and not valid_wiki_path:
                raise ValueError(f'expected a complete OpenWiki directory or an allowed root file: {value}')
            selected = str(relative)
            covered = any(directory == selected or PurePosixPath(directory) in relative.parents
                          for directory in manifest['directories'])
            if not wiki_root and not covered:
                owner = backup.owner_directory(relative, is_directory=destination.is_dir())
                if owner and relative != owner:
                    previous_scope = state.get('sourceManifest', {})
                    retired = next((directory for directory in previous_scope.get('directories', ())
                                    if PurePosixPath(directory) in relative.parents), None)
                    if accept_existing is None or retired is None:
                        raise ValueError(f'adding configuration requires selecting the complete directory: {owner}')
                    # Inspection omits the live binding and any bytes left behind in the retired backup.
                    local = _scoped(backup.directory_files(local_root, retired), keep)
                    if local.keys() - requested - {str(CONFIG)}:
                        raise ValueError(f'select the complete directory before restoring its scope: {retired}')
                    if _scoped(backup.directory_files(entry / 'files', retired), keep).keys() - local.keys():
                        raise ValueError(f'unreviewed backup files remain in the retired directory: {retired}')
                    files.update(local)
                    manifest['directories'].append(retired)
                    continue
            for old in list(files):
                if old == selected or relative in PurePosixPath(old).parents:
                    files.pop(old)
            if destination.is_dir():
                files.update(backup.directory_files(local_root, selected))
                if not covered:
                    manifest['directories'] = [directory for directory in manifest['directories']
                                              if relative not in PurePosixPath(directory).parents]
                    manifest['directories'].append(selected)
                manifest['files'] = [path for path in manifest['files'] if relative not in PurePosixPath(path).parents]
            else:
                content = backup.read_file(local_root, relative)
                if content is not None:
                    files[selected] = content
                if not covered:
                    manifest['files'] = [path for path in manifest['files'] if path != selected]
                    if content is not None:
                        manifest['files'].append(selected)
    files = _scoped(files, keep)
    if not wiki_root:
        backup.manifest_paths(manifest)
    prefix = WIKI_STORAGE if wiki_root else PurePosixPath()
    desired = [DesiredFile(prefix / 'files' / path, content) for path, content in files.items()]
    desired.append(DesiredFile(prefix / 'manifest.json', _json(manifest)))
    deletes = [prefix / 'files' / path for path in previous - files.keys()]
    source_root = entry.parent if wiki_root else entry
    plan = build_plan(source_root, desired, delete_paths=deletes,
                      agent_config=PurePosixPath('files') / CODEX_CONFIG if keep else None)
    if accept_existing is not None:
        for change in plan.changes:
            if change.kind is ChangeKind.UNCHANGED or change.path == prefix / 'manifest.json':
                continue
            path = str(change.path.relative_to(prefix / 'files'))
            if path not in requested or (change.kind is ChangeKind.UPDATE and path not in previous):
                raise ValueError(f'guarded adoption would change an unreviewed backup file: {path}')
    source_prefix = entry_prefix(parse_maintenance(state['binding']))
    source_changes = {str(source_prefix / change.path): _digest(change.content)
                      for change in plan.changes if change.kind is not ChangeKind.UNCHANGED}
    fingerprint = _digest(_json({'inspection': report['fingerprint'], 'source_changes': source_changes}))
    result = {'adopted': sorted(files) if all_paths else list(paths), 'source': str(entry),
              'source_changes': source_changes, 'plan_fingerprint': fingerprint}
    if accept_plan is not None and accept_plan != fingerprint:
        raise ValueError('reviewed adoption plan changed')
    if _observe(target, wiki_root=wiki_root)[3]['fingerprint'] != report['fingerprint']:
        raise ValueError('configuration changed during backup planning')
    if preview:
        return result
    if verify_scope is not None:
        verify_scope(manifest)

    def postcondition() -> None:
        if accept_existing is None:
            _read_snapshot(entry, wiki=wiki_root is not None)
            return
        _, saved, _, after = _observe(target, wiki_root=wiki_root)
        if saved != files or requested.intersection(after['changes']):
            raise ValueError('reviewed files changed during adoption')

    apply_plan(source_root, plan, postcondition=postcondition)
    return result


def save_generated(target: Path, outputs: Mapping[str, bytes], retired: Sequence[str], *,
                   target_outputs: Mapping[str, bytes] | None = None,
                   protect_unselected: Sequence[PurePosixPath] = ()) -> DesiredFile | None:
    """Save accepted setup outputs before their guarded target transaction."""
    selected = binding(target)
    if selected is None or selected.mode != 'repository':
        return None
    entry, files, state, report = _observe(target)
    if report['changes']:
        raise ValueError('configuration source or target changed before generated handoff')
    manifest = report['scope']
    updates = {path: content for path, content in outputs.items() if PurePosixPath(path) not in backup.LOCAL_STATE}
    updates.update({path: content for path, content in (target_outputs or {}).items()
                    if PurePosixPath(path) not in backup.LOCAL_STATE
                    and (path in files or path in backup.DEFAULT_FILES
                         or any(PurePosixPath(directory) in PurePosixPath(path).parents
                                for directory in (*manifest['directories'], *backup.DEFAULT_DIRECTORIES)))})
    keep = bool(report.get('excluded_paths'))
    if keep and any(not _in_scope(path, keep) for path in (*updates, *retired)):
        raise ValueError('generated outputs conflict with preserved host settings')
    newly_selected = {PurePosixPath('files') / value for value in updates.keys() - files.keys()}
    protected = newly_selected.intersection(PurePosixPath('files') / path for path in protect_unselected)
    scope = backup.scope_manifest([*manifest['files'], *updates], manifest['directories'])
    if scope != manifest:
        # Newly managed roots cannot silently drop pre-existing contents.
        for path, content in _scoped(backup.collect(target, scope), keep).items():
            if path not in files and path not in updates:
                raise ValueError(f'new configuration directory contains an unselected file: {path}')
        manifest = scope
    for value, content in updates.items():
        backup.backup_path(value)
        files[value] = content
        if value not in manifest['files'] and not any(
                PurePosixPath(directory) in PurePosixPath(value).parents for directory in manifest['directories']):
            manifest['files'].append(value)
    for value in retired:
        if value not in updates:
            files.pop(value, None)
    manifest['files'] = sorted(path for path in manifest['files'] if path in files)
    desired = [DesiredFile(PurePosixPath('files') / path, content) for path, content in files.items()]
    desired.append(DesiredFile(PurePosixPath('manifest.json'), _json(manifest)))
    deletes = [PurePosixPath('files') / path for path in _scoped(backup.read_backup(entry)[1], keep) if path not in files]
    if _observe(target)[3]['fingerprint'] != report['fingerprint']:
        raise ValueError('configuration changed before generated handoff')
    plan = build_plan(entry, desired, delete_paths=deletes,
                      agent_config=PurePosixPath('files') / CODEX_CONFIG if keep else None)
    # An unselected file can hold independent edits even when the declared backup is in sync.
    for change in plan.changes:
        if change.path in protected and change.expected is not None:
            raise ValueError(f'generated output collides with an unselected backup file: {change.path}')
        if change.path in newly_selected and change.kind is ChangeKind.UPDATE:
            raise ValueError(f'unselected backup file differs from the generated output: {change.path}')
    apply_plan(entry, plan, postcondition=lambda: backup.read_backup(entry))
    return _state_file(target, entry, manifest, files, automatic=state['automatic'], keep=keep)
