"""Read complete configuration backups without running maintenance or Git."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Mapping, Sequence

from .catalog import safe_relative
from .ownership import OWNERSHIP_PATH
from .paths import confined_target, is_link_like

SYNC_PATH = PurePosixPath('.agents/project-config-sync.json')
WIKI_SYNC_PATH = PurePosixPath('.agents/openwiki-config-sync.json')
LOCAL_STATE = frozenset({SYNC_PATH, WIKI_SYNC_PATH, OWNERSHIP_PATH})
DEFAULT_FILES = ('AGENTS.md', 'CLAUDE.md', '.mcp.json', '.openwikiignore')
DEFAULT_DIRECTORIES = (
    '.agents', '.codex', '.cursor', '.github/agents', '.github/instructions', '.qoder', '.vscode', 'openwiki',
)


def owner_directory(path: PurePosixPath, *, is_directory: bool = False) -> PurePosixPath | None:
    """Return the smallest configured complete owner; top-level files stand alone."""
    for value in DEFAULT_DIRECTORIES:
        root = PurePosixPath(value)
        if path == root or root in path.parents:
            return root
    directory = path if is_directory else path.parent
    if directory == PurePosixPath('.'):
        return None
    if directory == PurePosixPath('.github'):
        raise ValueError(f'not a configuration directory: {directory}')
    return directory


def scope_manifest(files: Sequence[str], directories: Sequence[str]) -> dict:
    """Normalize a set of selected paths to non-overlapping ownership units."""
    roots, standalone = set(), set()
    for value in files:
        path = backup_path(value)
        root = owner_directory(path)
        if root is None:
            standalone.add(path)
        else:
            roots.add(root)
    for value in directories:
        roots.add(owner_directory(backup_path(value), is_directory=True))
    selected = {root for root in roots if not roots.intersection(root.parents)}
    result = {'files': sorted(map(str, standalone)), 'directories': sorted(map(str, selected))}
    manifest_paths(result)
    return result


def require_current_scope(manifest: dict) -> None:
    files, directories = manifest_paths(manifest)
    if {'files': sorted(files), 'directories': sorted(directories)} != scope_manifest(files, directories):
        raise ValueError('migrate this backup to configuration directories using Setup')


def git_ignore_paths(manifest: dict) -> list[str]:
    files, directories = manifest_paths(manifest)
    return [*files, *(path + '/' for path in directories)]


def backup_path(value: str) -> PurePosixPath:
    path = safe_relative(value, 'configuration backup path')
    if (any(part in {'.git', '.codegraph', '__pycache__'} for part in path.parts)
            or path in LOCAL_STATE or path == PurePosixPath('openwiki/.run.json')):
        # An active Wiki queue belongs to this worktree; finish it before snapshotting or restoring.
        raise ValueError(f'not a configuration backup path: {path}')
    return path


def read_file(root: Path, path: PurePosixPath) -> bytes | None:
    destination = confined_target(root, path)
    if not destination.exists():
        return None
    if not destination.is_file():
        raise ValueError(f'configuration path is not a regular file: {path}')
    return destination.read_bytes()


def read_optional_object(root: Path, path: PurePosixPath) -> dict | None:
    content = read_file(root, path)
    if content is None:
        return None
    value = json.loads(content)
    if not isinstance(value, dict):
        raise ValueError(f'{path} must contain an object')
    return value


def read_object(root: Path, path: PurePosixPath) -> dict:
    value = read_optional_object(root, path)
    if value is None:
        raise ValueError(f'configuration document is missing: {path}')
    return value


def manifest_paths(manifest: dict) -> tuple[list[str], list[str]]:
    if (set(manifest) != {'files', 'directories'}
            or not isinstance(manifest['files'], list) or not isinstance(manifest['directories'], list)):
        raise ValueError('invalid complete configuration backup manifest')
    files = [str(backup_path(value)) for value in manifest['files']]
    directories = [str(backup_path(value)) for value in manifest['directories']]
    paths = [*files, *directories]
    if len({path.casefold() for path in paths}) != len(paths):
        raise ValueError('duplicate or case-colliding backup paths')
    for directory in directories:
        if any(directory.casefold() in (str(parent).casefold() for parent in PurePosixPath(other).parents)
               for other in paths if other != directory):
            raise ValueError('overlapping backup paths')
    return files, directories


def directory_files(root: Path, value: str) -> dict[str, bytes]:
    relative = backup_path(value)
    directory = confined_target(root, relative)
    if not directory.exists():
        return {}
    if not directory.is_dir():
        raise ValueError(f'backup directory is not a regular directory: {value}')
    files = {}
    def visit(parent: Path) -> None:
        for item in sorted(parent.iterdir()):
            path = relative / item.relative_to(directory).as_posix()
            if is_link_like(item):
                raise ValueError(f'backup contains a symlink: {item}')
            if path in LOCAL_STATE:
                continue
            path = backup_path(path.as_posix())
            if item.is_dir():
                visit(item)
                continue
            content = read_file(root, path)
            if content is None:
                raise ValueError(f'backup file disappeared while reading: {path}')
            files[str(path)] = content

    visit(directory)
    return files


def collect(root: Path, manifest: dict, *, required: bool = False) -> dict[str, bytes]:
    files, directories = manifest_paths(manifest)
    result = {}
    for value in files:
        content = read_file(root, backup_path(value))
        if content is None:
            if required:
                raise ValueError(f'source configuration file is missing: {value}')
        else:
            result[value] = content
    for value in directories:
        result.update(directory_files(root, value))
    if len({path.casefold() for path in result}) != len(result):
        raise ValueError('case-colliding backup files')
    return result


def fingerprint(manifest: dict, files: Mapping[str, bytes]) -> str:
    value = {'manifest': manifest, 'files': {
        path: hashlib.sha256(content).hexdigest() for path, content in sorted(files.items())}}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def read_backup(entry: Path) -> tuple[dict, dict[str, bytes]]:
    manifest = read_object(entry, PurePosixPath('manifest.json'))
    return manifest, collect(entry / 'files', manifest, required=True)


def selected_manifest(target: Path, paths: Sequence[str]) -> dict:
    files, directories = [], []
    selections = paths or [*DEFAULT_FILES, *DEFAULT_DIRECTORIES]
    for value in selections:
        path = backup_path(value)
        destination = confined_target(target, path)
        if not destination.exists():
            if paths:
                raise ValueError(f'selected backup path does not exist: {path}')
            continue
        (directories if destination.is_dir() else files).append(str(path))
    manifest = scope_manifest(files, directories)
    if paths and (set(files) != set(manifest['files']) or set(directories) != set(manifest['directories'])):
        raise ValueError('select complete configuration directories and standalone root files: '
                         + ', '.join(git_ignore_paths(manifest)))
    return manifest


def read_receipt(target: Path, selected: dict, *, path: PurePosixPath = SYNC_PATH) -> dict | None:
    state = read_optional_object(target, path)
    return None if state is None else validate_receipt(state, selected)


def validate_receipt(state: dict, selected: dict) -> dict:
    required = {'binding', 'source', 'sourceFingerprint', 'appliedPaths', 'automatic'}
    if (not required <= set(state) <= required | {'sourceManifest', 'hostSettings'}
            or state.get('hostSettings', 'sync') not in ('keep', 'sync')
            or state['binding'] != selected
            or not isinstance(state['source'], str) or not Path(state['source']).is_absolute()
            or not isinstance(state['automatic'], bool) or not isinstance(state['appliedPaths'], list)):
        raise ValueError('project configuration synchronization record is invalid or belongs to another binding')
    digest = state['sourceFingerprint']
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('invalid configuration source fingerprint')
    for value in state['appliedPaths']:
        backup_path(value)
    if 'sourceManifest' not in state:
        raise ValueError('existing synchronization record lacks sourceManifest; explicitly review the binding and re-establish its baseline before synchronization')
    if not isinstance(state['sourceManifest'], dict):
        raise ValueError('invalid synchronized configuration manifest')
    manifest_paths(state['sourceManifest'])
    return state
