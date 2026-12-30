"""Read Git worktree identities and SmartKit configuration origins without changing either."""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .config_backup import LOCAL_STATE
from .paths import confined_target, is_link_like


RECORD = 'smartkit-worktree-configuration.json'
SKIP_NAMES = {'.git', '.hg', '.svn', '.codegraph', '__pycache__', '.pytest_cache',
              '.mypy_cache', '.ruff_cache', '.cache', '.venv', 'node_modules', '.DS_Store'}
WORKTREE_STATE = LOCAL_STATE | {PurePosixPath('openwiki/.run.json')}
# Inspection must still be able to report legacy lock and Wiki receipt mappings.
EXCLUDED_ORIGINS = {'.agents/project-config-sync.json', 'openwiki/.run.json'}


def git(root: Path, *arguments: str) -> str:
    environment = os.environ.copy()
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR', 'GIT_PREFIX',
                'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        environment.pop(key, None)
    result = subprocess.run(['git', '-C', str(root), *arguments], env=environment,
                            capture_output=True, text=True, check=True, timeout=30)
    return result.stdout[:-1] if result.stdout.endswith('\n') else result.stdout


def identity(project: Path) -> tuple[Path, Path, Path]:
    root = Path(git(project, 'rev-parse', '--show-toplevel')).resolve()
    directories = []
    for argument in ('--git-common-dir', '--git-dir'):
        directory = Path(git(project, 'rev-parse', argument))
        directories.append((directory if directory.is_absolute() else project / directory).resolve())
    registered = {Path(part[len('worktree '):]).resolve()
                  for part in git(project, 'worktree', 'list', '--porcelain', '-z').split('\0')
                  if part.startswith('worktree ')}
    if root not in registered:
        raise ValueError('project is not in a registered Git worktree')
    return root, directories[0], directories[1]


def relative_path(value: str, *, project: bool = False) -> PurePosixPath:
    if not isinstance(value, str) or not value or any(char in value for char in '\\\0\r\n:'):
        raise ValueError('configuration paths must be nonempty relative POSIX paths')
    path = PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts or str(path) != value or (path == PurePosixPath('.') and not project):
        raise ValueError('invalid project-relative configuration path: ' + value)
    return path


def ignored(path: PurePosixPath) -> bool:
    return any(part in SKIP_NAMES for part in path.parts) or str(path) in EXCLUDED_ORIGINS


def reject_redirected(path: Path) -> None:
    for item in (path.absolute(), *path.absolute().parents):
        if is_link_like(item):
            raise ValueError('configuration destination is redirected: ' + str(item))


def read_record(path: Path) -> dict:
    reject_redirected(path)
    if not path.exists():
        return {'projects': {}}
    if not path.is_file():
        raise ValueError('configuration origin record must be a regular file')
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict) or set(value) != {'projects'} or not isinstance(value['projects'], dict):
        raise ValueError('invalid configuration origin record')
    for relative, entry in value['projects'].items():
        relative_path(relative, project=True)
        if (not isinstance(entry, dict) or set(entry) != {'source', 'paths'}
                or not isinstance(entry['source'], str) or not Path(entry['source']).is_absolute()
                or not isinstance(entry['paths'], dict)):
            raise ValueError('invalid project configuration origin')
        for item, method in entry['paths'].items():
            if ignored(relative_path(item)) or method not in {'link', 'copy'}:
                raise ValueError('invalid configuration origin path or method')
    return value


@dataclass(frozen=True)
class PrimaryLinks:
    """Recorded links for read-only checks of the primary project's consumers."""
    project: Path
    source: Path
    paths: frozenset[str]

    def source_path(self, relative: PurePosixPath) -> Path:
        """Verify a direct prepared link before inspecting its primary file or directory."""
        item = self.project / relative
        reject_redirected(item.parent)
        original = confined_target(self.source, relative)
        if relative in WORKTREE_STATE or str(relative) not in self.paths or not item.is_symlink():
            raise ValueError(f'expected a recorded configuration link: {item}')
        destination = os.readlink(item)
        # On Windows readlink returns the substitution path with the extended prefix.
        if os.name == 'nt' and destination.startswith('\\\\?\\'):
            destination = destination[4:]
            if destination.startswith('UNC\\'):
                destination = '\\\\' + destination[4:]
        if Path(destination) != original or not original.exists():
            raise ValueError(f'configuration link must point directly to its primary source: {item}')
        return original


def primary_links(project: Path, source: Path, config: PurePosixPath) -> PrimaryLinks | None:
    """Recognize only a registered peer sharing the primary project's binding."""
    path = project / config
    reject_redirected(path.parent)
    if not path.is_symlink():
        return None
    source_root, common, source_git = identity(source)
    root, peer_common, peer_git = identity(project)
    relative = project.relative_to(root)
    if (source_git != common or peer_common != common or peer_git == common or root == source_root
            or source.relative_to(source_root) != relative):
        raise ValueError(f'configuration must come from the corresponding primary project: {project}')
    entry = read_record(peer_git / RECORD)['projects'].get(relative.as_posix())
    if not entry or Path(entry['source']) != source:
        raise ValueError(f'cannot verify primary origin for configuration symlink: {path}')
    links = PrimaryLinks(project, source, frozenset(
        name for name, method in entry['paths'].items() if method == 'link'
    ))
    if not links.source_path(config).is_file() or git(project, '--literal-pathspecs', 'ls-files', '--', str(config)):
        raise ValueError(f'expected a prepared link to a regular primary configuration file: {path}')
    return links
