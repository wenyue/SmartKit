"""Link project Agent configuration into a worktree, retaining copy origins."""
from __future__ import annotations

import argparse
import errno
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Sequence


_RUNTIME = Path(__file__).resolve().parents[3] / 'runtime'
if str(_RUNTIME) not in sys.path:
    sys.path.insert(0, str(_RUNTIME))

from project_state.paths import is_link_like
from project_state.worktree_configuration import (
    RECORD, WORKTREE_STATE, git, identity, ignored, read_record, reject_redirected, relative_path,
)


LINK_UNAVAILABLE = {errno.EPERM, errno.EACCES, errno.ENOSYS, errno.EOPNOTSUPP}


def _destination(target: Path, relative: PurePosixPath) -> Path:
    result = target / relative
    for parent in relative.parents:
        directory = target / parent
        if is_link_like(directory) or (directory.exists() and not directory.is_dir()):
            raise ValueError('target configuration parent is not a local directory: ' + str(directory))
    if is_link_like(result) and not result.is_symlink():
        raise ValueError('target configuration is a reparse point: ' + str(result))
    return result


def _mode(project: Path) -> str:
    value = json.loads((project / '.agents/config.json').read_text(encoding='utf-8'))
    maintenance = value.get('maintenance') if isinstance(value, dict) else None
    mode = maintenance.get('mode') if isinstance(maintenance, dict) else None
    if mode not in {'local', 'local-only', 'repository'}:
        raise ValueError('source configuration needs a selected maintenance mode')
    return mode


def _write_record(path: Path, value: dict) -> None:
    reject_redirected(path)
    descriptor, temporary = tempfile.mkstemp(prefix=RECORD + '.', dir=str(path.parent))
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
            json.dump(value, output, indent=2)
            output.write('\n')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _source_tree(source: Path, relative: PurePosixPath) -> dict[str, tuple[Path, int]]:
    selected = source / relative
    anchor = selected.resolve(strict=True)
    entries = {}

    def visit(path: Path, name: PurePosixPath, ancestors: set[Path]) -> None:
        if ignored(name):
            return
        physical = path.resolve(strict=True)
        if selected.is_dir() and physical != anchor and anchor not in physical.parents:
            raise ValueError('copy source link leaves the selected directory: ' + str(name))
        if path.is_dir():
            if physical in ancestors:
                raise ValueError('configuration directory contains a link cycle: ' + str(name))
            entries[str(name)] = (physical, stat.S_IMODE(physical.stat().st_mode) & 0o777)
            for child in sorted(path.iterdir()):
                visit(child, name / child.name, ancestors | {physical})
        elif path.is_file():
            entries[str(name)] = (physical, stat.S_IMODE(physical.stat().st_mode) & 0o777)
        else:
            raise ValueError('configuration source is not a regular file or directory: ' + str(name))

    visit(selected, relative, set())
    return entries


def _copy_missing(source: Path, target: Path, relative: PurePosixPath) -> None:
    entries = _source_tree(source, relative)
    for name, (original, mode) in entries.items():
        destination = _destination(target, PurePosixPath(name))
        if original.is_dir():
            if is_link_like(destination) or (destination.exists() and (not destination.is_dir()
                    or (os.name == 'posix' and stat.S_IMODE(destination.stat().st_mode) & 0o777 != mode))):
                raise ValueError('configuration directory conflicts with existing target: ' + name)
            continue
        if is_link_like(destination) or (destination.exists() and (
                not destination.is_file() or destination.read_bytes() != original.read_bytes()
                or (os.name == 'posix' and stat.S_IMODE(destination.stat().st_mode) & 0o777 != mode))):
            raise ValueError('configuration copy conflicts with existing target: ' + name)
    created_directories = []
    for name, (original, mode) in entries.items():
        destination = _destination(target, PurePosixPath(name))
        if original.is_dir():
            if not destination.exists():
                destination.mkdir(parents=True)
                created_directories.append((destination, mode))
            continue
        if destination.exists():
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation preserves a file appearing after the comparison.
        with original.open('rb') as input_file, destination.open('xb') as output:
            shutil.copyfileobj(input_file, output)
            if os.name == 'posix':
                os.fchmod(output.fileno(), mode)
        if destination.read_bytes() != original.read_bytes():
            raise ValueError('source configuration changed while copying: ' + name)
    if os.name == 'posix':
        for directory, mode in reversed(created_directories):
            reject_redirected(directory)
            directory.chmod(mode)


def _exclude(target: Path, root: Path, paths: Sequence[PurePosixPath]) -> None:
    relative_project = target.relative_to(root)
    ignore = Path(git(target, 'rev-parse', '--git-path', 'info/exclude'))
    ignore = ignore if ignore.is_absolute() else target / ignore
    reject_redirected(ignore)
    original = ignore.read_bytes() if ignore.exists() else b''
    patterns = []
    for path in paths:
        try:
            git(target, 'check-ignore', '--quiet', '--no-index', '--', str(path))
            continue
        except subprocess.CalledProcessError as error:
            if error.returncode != 1:
                raise
        # A rule without a trailing slash also excludes a directory symlink node.
        name = (relative_project / str(path)).as_posix()
        pattern = '/' + ''.join('\\' + char if char in '\\*?[]!# ' else char for char in name)
        encoded = pattern.encode('utf-8')
        patterns.append(encoded)
    if patterns:
        ignore.parent.mkdir(parents=True, exist_ok=True)
        with ignore.open('ab') as output:
            if original and not original.endswith(b'\n'):
                output.write(b'\n')
            output.write(b'\n'.join(patterns) + b'\n')


def prepare(source: Path, target: Path, selections: Sequence[str], *, copy_only: bool = False) -> dict:
    """Prepare selected configuration; failures retain paths and their origin record."""
    source, target = source.resolve(strict=True), target.resolve(strict=True)
    source_root, common, source_git = identity(source)
    target_root, target_common, target_git = identity(target)
    if source_root == target_root or common != target_common or target_git == target_common:
        raise ValueError('configuration preparation needs distinct same-repository checkouts and a linked target')
    project = source.relative_to(source_root).as_posix()
    if project != target.relative_to(target_root).as_posix():
        raise ValueError('source and target must name corresponding project directories')
    paths = [relative_path(value) for value in selections]
    if not paths or len(set(paths)) != len(paths):
        raise ValueError('select distinct required configuration paths')
    for path in paths:
        if (ignored(path) or path in WORKTREE_STATE or any(path in state.parents for state in WORKTREE_STATE)
                or any(path in other.parents for other in paths if path != other)):
            raise ValueError('select nonoverlapping configuration paths without worktree state: ' + str(path))
        if not (source / path).is_file() and not (source / path).is_dir():
            raise ValueError('required source configuration is missing: ' + str(path))
    reject_redirected(source / '.agents/config.json')
    mode = _mode(source)
    if _destination(target, PurePosixPath('.agents/config.json')).exists() and _mode(target) != mode:
        raise ValueError('source and target configuration modes differ')
    if mode == 'local':
        if any(not (target / path).exists() for path in paths):
            raise ValueError('Git-shared configuration is missing from the target; no configuration was transferred')
        return {'mode': mode, 'source': str(source), 'target': str(target), 'paths': {}, 'transferred': False}
    if source_git != common:
        raise ValueError('prepare personal configuration from the primary checkout')
    record_path = target_git / RECORD
    record = read_record(record_path)
    entry = record['projects'].get(project, {'source': str(source), 'paths': {}})
    if entry['source'] != str(source):
        raise ValueError('target configuration already records a different source')
    for path in paths:
        name = str(path)
        destination = _destination(target, path)
        for known in entry['paths']:
            other = PurePosixPath(known)
            if path != other and (path in other.parents or other in path.parents):
                raise ValueError('selection overlaps an existing origin; reuse its recorded root: ' + known)
        if git(target, '--literal-pathspecs', 'ls-files', '--', name):
            raise ValueError('preserve tracked configuration; narrow the selected scope: ' + name)
        if destination.exists() or destination.is_symlink():
            if name not in entry['paths']:
                raise ValueError('preserve existing target configuration; narrow the selected scope: ' + name)
            if destination.is_symlink():
                if destination.resolve() != (source / path).resolve():
                    raise ValueError('configuration link no longer matches its recorded source: ' + name)
            elif entry['paths'][name] == 'link':
                raise ValueError('recorded configuration link was replaced: ' + name)
    _exclude(target, target_root, paths)
    record['projects'][project] = entry
    for path in paths:
        name = str(path)
        destination = _destination(target, path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        method = 'copy' if copy_only or entry['paths'].get(name) == 'copy' else 'link'
        entry['paths'][name] = method
        _write_record(record_path, record)
        if method == 'link':
            if destination.is_symlink():
                continue
            try:
                destination.symlink_to(source / path, target_is_directory=(source / path).is_dir())
                continue
            except OSError as error:
                if error.errno not in LINK_UNAVAILABLE and getattr(error, 'winerror', None) != 1314:
                    raise
                # These failures leave no link; a regular copy preserves the same selected input.
                entry['paths'][name] = 'copy'
                _write_record(record_path, record)
        if destination.is_symlink():
            destination.unlink()
        _copy_missing(source, target, path)
    return {'mode': mode, 'source': str(source), 'target': str(target),
            'paths': {str(path): entry['paths'][str(path)] for path in paths}, 'transferred': True}


def inspect(target: Path) -> dict:
    """Read all project origins in the selected worktree, including missing sources."""
    root, common, git_dir = identity(target.resolve(strict=True))
    record_path = git_dir / RECORD
    projects = []
    for relative, entry in read_record(record_path)['projects'].items():
        source = Path(entry['source'])
        available = False
        try:
            source_root, source_common, _ = identity(source)
            available = (source_root != root and source_common == common
                         and source.relative_to(source_root).as_posix() == relative)
        except (OSError, ValueError, subprocess.SubprocessError):
            # Inspection keeps the stored origin visible when its checkout is gone or unavailable.
            pass
        projects.append({'target': str(root / relative), 'source': str(source),
                         'source_available': available, 'paths': entry['paths']})
    return {'worktree': str(root), 'record': str(record_path), 'projects': projects}


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='operation', required=True)
    command = commands.add_parser('prepare', help='Link selected configuration, copying when links are unavailable')
    command.add_argument('--source', type=Path, required=True)
    command.add_argument('--target', type=Path, required=True)
    command.add_argument('--path', action='append', required=True, help='Required project-relative file or directory; repeat')
    command.add_argument('--copy', action='store_true', help='Use after an observed host rejection of links; converts only recorded matching links')
    command = commands.add_parser('inspect', help='Read all configuration origins in a worktree without changing files')
    command.add_argument('--target', type=Path, required=True)
    args = parser.parse_args(arguments)
    try:
        if args.operation == 'prepare':
            result = prepare(args.source, args.target, args.path, copy_only=args.copy)
        else:
            result = inspect(args.target)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        if args.operation == 'prepare':
            print('Preparation incomplete. Preserve existing paths and inspect the origin record before retrying.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
