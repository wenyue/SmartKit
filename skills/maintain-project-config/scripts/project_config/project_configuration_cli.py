"""Project configuration commands, shared with the full setup launcher."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Callable, Sequence

from project_state import config_backup as backup
from project_state.catalog import load_catalog, safe_relative
from project_state.models import Catalog
from project_state.paths import confined_target, is_link_like
from project_state.worktree_configuration import PrimaryLinks, primary_links

from . import project_configuration as configuration
from . import repository
from .catalog import load_project_config, parse_maintenance
from .models import DesiredFile, MaintenanceConfig
from .planner import build_plan
from .project_sync import synchronize_project
from .project_rules import synchronize_project_rules
from .transaction import TransactionError, apply_plan


def add_arguments(parser: argparse.ArgumentParser, *, include_sync: bool = False) -> None:
    parser.description = ('Choose project shared, this machine only, or a separate personal configuration repository. '
                          'Inspect is local/read-only. Other commands perform only their named phase; publication is explicit. '
                          'Hold exclusive access to source and target during writes. Exit 0: phase complete; 2: refusal/failure.')
    commands = parser.add_subparsers(dest='configuration_command', required=True)
    for name, help_text in (
        ('inspect', 'Show backup binding, scope and source/target differences without fetching'),
        ('reconcile', 'Classify changes since synchronization; optionally plan an accepted local save'),
        ('bind', 'Record a chosen mode; connect/create personal source and explicitly import selected files'),
        ('update', 'Fetch and safely fast-forward the persistent source before editing'),
        ('apply', 'Restore complete backup files; no MCP generation or full setup'),
        ('adopt', 'Back up selected complete target files/directories into the source'),
        ('publish', 'Commit exact accepted source paths then normal-push, or retry a verified retained commit'),
    ):
        command = commands.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)
        command.add_argument('--target', type=Path, required=True)
        if name == 'reconcile':
            command.add_argument('--adopt-local', action='store_true',
                                 help='Plan adoption of proven local changes after save authorization')
            command.add_argument('--accept-plan', help='Adopt only the exact reviewed plan')
        if name == 'bind':
            command.add_argument('--mode', required=True, choices=('local', 'local-only', 'repository'),
                                 help='local: project shared; local-only: this machine only; repository: separate configuration repository')
            command.add_argument('--repository', help='Personal GitHub owner/repo (github.com) or full HTTPS repository URL (including Enterprise)')
            command.add_argument('--branch', help='Explicit branch; confirm the remote default if desired')
            command.add_argument('--entry-directory', help='Required repository-relative configuration directory')
            command.add_argument('--initialize-entry', action='store_true', help='Authorize importing local files into the selected new empty directory')
            command.add_argument('--create-repository', action='store_true', help='Record existing user authorization to create this named private repository')
            command.add_argument('--file', action='append', default=[], help='Complete configuration directory or standalone root file; repeat. Omit for defaults')
            command.add_argument('--replace-binding', action='store_true', help='Record an explicit maintenance-mode/source switch; current source must converge first')
        if name in ('inspect', 'apply'):
            command.add_argument('--host-settings', choices=('keep', 'sync'),
                                 help='Keep skips writes to Codex and Cursor settings, but may read them. Apply remembers the choice.')
        if name in ('bind', 'inspect', 'apply'):
            command.add_argument('--project-gitignore', action='store_true',
                                 help='Require effective rules in the target project .gitignore; do not write Git exclusions')
        if name == 'apply':
            command.add_argument('--accept-existing', help='Exact inspect fingerprint accepting all proposed source/target differences')
            command.add_argument('--auto-sync', choices=('on', 'off'), help='Record local permission for future session update/restore; default off')
        if name == 'adopt':
            command.add_argument('--file', action='append', default=[], help='Selected complete target-relative file or directory')
            command.add_argument('--all', action='store_true', help='Refresh all files and directories in the backup scope')
            command.add_argument('--accept-existing', help='Require the exact current inspect fingerprint before adopting')
        if name == 'publish':
            _publication_arguments(command)
    wiki = commands.add_parser('wiki', help='Maintain the Git-root OpenWiki with this project binding', allow_abbrev=False)
    phases = wiki.add_subparsers(dest='wiki_phase', required=True)
    prepare = phases.add_parser('prepare', help='Reconcile a refreshed Wiki backup and set Git treatment', allow_abbrev=False)
    prepare.add_argument('--target', type=Path, required=True)
    prepare.add_argument('--accept-existing', help='Exact fingerprint from a needs-choice result')
    save = phases.add_parser('save', help='Preview or save the verified Git-root Wiki and return its exact source changes', allow_abbrev=False)
    save.add_argument('--target', type=Path, required=True)
    save.add_argument('--file', action='append', default=[], choices=('AGENTS.md', 'CLAUDE.md'),
                      help='Accepted complete changed entry file; repeat as needed')
    save.add_argument('--accept-plan', help='Save only the exact reviewed plan; omit to preview')
    publish = phases.add_parser('publish', help='Publish the verified Wiki backup or retry its retained commit', allow_abbrev=False)
    publish.add_argument('--target', type=Path, required=True)
    _publication_arguments(publish)
    if include_sync:
        for name, help_text in (
            ('sync-project', 'Synchronize established local Rule/Skill discovery and Agent/MCP/settings mappings'),
            ('sync-project-rules', 'Synchronize only the selected Project rules entry; no setup ownership required'),
        ):
            command = commands.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)
            command.add_argument('--target', type=Path, required=True)
            command.add_argument('--check', action='store_true',
                                 help='Check local inputs only, without a backup. Clean exits 0, drift 1, failure 2')


def _publication_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument('--path', action='append', default=[], help='Exact accepted repository-relative file; repeat')
    command.add_argument('--plan', type=Path, help='Accepted adoption result JSON with exact source paths and digests')
    command.add_argument('--message', help='Commit message for the selected scope')
    command.add_argument('--commit', help='Retry a retained verified scope commit; mutually exclusive with --path/--message')


def _exclusion_block(content: bytes, key: str) -> tuple[bytes, bytes, list[str]]:
    """Read only this target's intact generated block; preserve other exclusions."""
    begin = f'# BEGIN SmartKit project configuration {key} '.encode('ascii')
    end = f'# END SmartKit project configuration {key}'.encode('ascii')
    lines = content.splitlines(keepends=True)
    starts = [index for index, line in enumerate(lines) if line.startswith(begin)]
    ends = [index for index, line in enumerate(lines) if line.rstrip(b'\r\n') == end]
    if not starts and not ends:
        return content, b'', []
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        raise ValueError('SmartKit local exclusion block is incomplete; preserve it and resolve the edit')
    first, last = starts[0], ends[0]
    body = b''.join(lines[first + 1:last])
    if lines[first].rstrip(b'\r\n') != begin + hashlib.sha256(body).hexdigest().encode('ascii'):
        raise ValueError('SmartKit local exclusion block was edited; preserve it and resolve the edit')
    return b''.join(lines[:first]), b''.join(lines[last + 1:]), body.decode('utf-8').splitlines()


def _git_environment() -> dict[str, str]:
    environment = os.environ.copy()
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR', 'GIT_PREFIX',
                'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        environment.pop(key, None)
    return environment


def _git_root(target: Path) -> Path | None:
    result = subprocess.run(['git', '-C', str(target), 'rev-parse', '--show-toplevel'],
                            capture_output=True, text=True, timeout=30, env=_git_environment())
    return None if result.returncode else Path(result.stdout.strip()).resolve()


def _wiki_root(target: Path) -> Path:
    root = _git_root(target)
    if root is None:
        raise ValueError('OpenWiki needs a Git worktree')
    if target.resolve() != root and configuration.binding(root) is not None:
        raise ValueError('the Git root already owns a maintenance binding; use that project for the root OpenWiki')
    return root


def _is_ignored(worktree: Path, relative: str, *, directory: bool, environment: dict[str, str]) -> bool:
    """Check effective inclusions before a parent exclusion can hide them."""
    paths = [relative]
    if directory:
        listing = subprocess.run(['git', '-C', str(worktree), '--literal-pathspecs', 'ls-files',
                                  '--others', '--cached', '-z', '--', relative],
                                 capture_output=True, text=True, timeout=30, check=True, env=environment)
        # Git can report a negated directory rule only for the directory itself.
        seen = {relative}
        for name in listing.stdout.split('\0')[:-1]:
            while name and name not in seen:
                seen.add(name)
                paths.append(name)
                name = name.rpartition('/')[0]
    return _check_ignore(['git', '-C', str(worktree)], paths, environment)


def _check_ignore(git: list[str], paths: list[str], environment: dict[str, str]) -> bool:
    result = subprocess.run([*git, 'check-ignore', '--no-index', '--non-matching',
                             '-v', '-z', '--stdin'], input='\0'.join(paths) + '\0',
                            capture_output=True, text=True, timeout=30, env=environment)
    if result.returncode not in (0, 1):
        raise ValueError('cannot inspect existing ignore rules: ' + result.stderr)
    fields = result.stdout.split('\0')
    for index in range(0, len(fields) - 1, 4):
        source, _, pattern, name = fields[index:index + 4]
        if pattern.startswith('!'):
            raise ValueError(f'existing Git rule explicitly includes configuration path: {name} ({source})')
    return bool(fields[0])


def _check_missing_directories(worktree: Path, paths: list[str], environment: dict[str, str]) -> None:
    """Git only matches directory-only rules against an existing directory."""
    git_dir = subprocess.run(['git', '-C', str(worktree), 'rev-parse', '--absolute-git-dir'],
                             capture_output=True, text=True, check=True, timeout=30, env=environment)
    # Use the real repository's excludes and a disposable copy of the relevant
    # .gitignore hierarchy. Even a read-only preflight must leave every peer intact.
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        parents = set()
        for name in paths:
            relative = PurePosixPath(name)
            (root / relative).mkdir(parents=True, exist_ok=True)
            parents.update(relative.parents)
        for parent in parents:
            rules = worktree / parent / '.gitignore'
            if not is_link_like(rules) and rules.is_file():
                (root / parent / '.gitignore').write_bytes(rules.read_bytes())
        _check_ignore(['git', '-C', temporary, '--git-dir', git_dir.stdout.strip(),
                       '--work-tree', temporary], paths, environment)


def _exclude_pattern(relative: str, directory: bool) -> str:
    return '/' + ''.join('\\' + char if char in '\\*?[]!# ' else char for char in relative) + ('/' if directory else '')


def _check_retained_settings(worktree: Path, retained: list[str], content: bytes,
                             environment: dict[str, str]) -> None:
    """An old directory exclusion can mask a negation for a retained file."""
    # Evaluate the proposed rules against the real worktree without installing them.
    with tempfile.TemporaryDirectory() as scratch:
        git = ['git', '-C', str(worktree), '--git-dir', scratch, '--work-tree', str(worktree)]
        subprocess.run(['git', 'init', '--bare', '--quiet', '--template=', scratch],
                       check=True, capture_output=True, timeout=30, env=environment)
        info = Path(scratch) / 'info'
        info.mkdir(exist_ok=True)
        (info / 'exclude').write_bytes(content)
        _check_ignore(git, retained, environment)


def exclude_local(target: Path, paths: list[str], *, enabled: bool = True, check_only: bool = False,
                  wiki_owner: Path | None = None, replace: bool = False,
                  peer_links: PrimaryLinks | None = None,
                  verify_change: Callable[[list[str]], None] | None = None,
                  peer_check: bool = False) -> list[str]:
    """Maintain this target's local exclusions, reporting tracked files without untracking.

    Disabling removes only its intact generated block. Existing user and legacy
    ignore rules remain authoritative; no business index or .gitignore is changed.
    """
    if peer_check and not check_only:
        raise ValueError('peer exclusion checks are read-only')
    if peer_links and (not check_only or peer_links.project != target):
        raise ValueError('prepared links are only valid for read-only peer checks')
    # Local excludes belong to this worktree even when the caller runs from a Git hook.
    environment = _git_environment()
    result = subprocess.run(['git', '-C', str(target), 'rev-parse', '--show-toplevel'],
                            capture_output=True, text=True, timeout=30, env=environment)
    if result.returncode:
        return []
    worktree = Path(result.stdout.strip()).resolve()
    try:
        prefix = target.resolve().relative_to(worktree)
    except ValueError as error:
        raise ValueError('personal configuration target must be inside the Git worktree') from error
    result = subprocess.run(['git', '-C', str(target), 'rev-parse', '--git-path', 'info/exclude'],
                            capture_output=True, text=True, timeout=30, check=True, env=environment)
    path = Path(result.stdout.strip())
    path = path if path.is_absolute() else target / path
    path = confined_target(path.parent.absolute(), PurePosixPath(path.name))
    current = path.read_bytes() if path.exists() else b''
    owner = (wiki_owner.resolve().relative_to(worktree).as_posix() + ':openwiki'
             if wiki_owner else prefix.as_posix())
    key = hashlib.sha256(owner.encode('utf-8')).hexdigest()[:16]
    before, after, previous = _exclusion_block(current, key)
    if enabled and replace and previous:
        # Narrow retired directory rules to the private settings they already covered.
        for name in configuration.kept_host_paths(peer_links.source if peer_links else target):
            directory = name.split('/')[0]
            if name in paths or directory + '/' in paths:
                continue
            parent = _exclude_pattern((prefix / directory).as_posix(), True)
            leaf = _exclude_pattern((prefix / name).as_posix(), False)
            if parent in previous or leaf in previous:
                if peer_check:
                    raise ValueError(f'linked worktree needs private host settings excluded: {target / name}')
                paths = [*paths, name]
    missing_directories = []
    tracked, patterns = [], list(previous) if enabled and not replace else []
    for value in sorted(set(paths)) if enabled else []:
        relative_path = safe_relative(value, 'local exclude path')
        # Only the type comes from the source. Git still checks the peer's own paths and rules.
        linked = peer_links is not None and is_link_like(target / relative_path)
        destination = peer_links.source_path(relative_path) if linked else confined_target(target, relative_path)
        directory = value.endswith('/') or (not replace and destination.is_dir())
        if destination.exists() and not (destination.is_dir() if directory else destination.is_file()):
            raise ValueError(f'configuration ownership conflicts with the existing path: {relative_path}')
        command = subprocess.run(['git', '-C', str(target), '--literal-pathspecs', 'ls-files', '-z', '--', str(relative_path)],
                                 capture_output=True, text=True, timeout=30, env=environment)
        if command.returncode:
            raise ValueError('cannot inspect tracked configuration paths: ' + command.stderr)
        if linked and command.stdout:
            raise ValueError(f'prepared configuration link is tracked: {relative_path}')
        tracked.extend(command.stdout.rstrip('\0').split('\0') if command.stdout else [])
        if command.stdout and not directory and not replace:
            continue
        relative = (prefix / str(relative_path)).as_posix()
        pattern = _exclude_pattern(relative, directory)
        if directory and not destination.exists():
            missing_directories.append(relative)
            ignored = False
        else:
            ignored = _is_ignored(worktree, relative, directory=directory, environment=environment)
        # Rebuild the shared block independently of any one branch's .gitignore.
        if replace or not ignored:
            patterns.append(pattern)
    if missing_directories:
        _check_missing_directories(worktree, missing_directories, environment)
    block = b''
    if patterns:
        body = ('\n'.join(sorted(set(patterns))) + '\n').encode('utf-8')
        block = (f'# BEGIN SmartKit project configuration {key} {hashlib.sha256(body).hexdigest()}\n'.encode('ascii')
                 + body + f'# END SmartKit project configuration {key}\n'.encode('ascii'))
        if before and not before.endswith(b'\n'):
            before += b'\n'
    content = before + block + after
    # Only a change to the shared file can alter another worktree's Git treatment.
    if content == current:
        return sorted(set(tracked))
    if enabled and replace:
        retained = [(prefix / name).as_posix() for name in configuration.HOST_SETTINGS if name in paths]
        if retained:
            _check_retained_settings(worktree, retained, content, environment)
    if verify_change is not None:
        verify_change(paths)
    if not check_only:
        path.parent.mkdir(parents=True, exist_ok=True)
        plan = build_plan(path.parent, [DesiredFile(PurePosixPath(path.name), content)])
        if (path.read_bytes() if path.exists() else b'') != current:
            raise ValueError('local Git exclusions changed while preparing the configuration scope')
        apply_plan(path.parent, plan)
    return sorted(set(tracked))


def _personal_scope(target: Path, mode: str, catalog: Catalog, paths: Sequence[str] = ()) -> dict:
    if mode == 'repository':
        manifest = backup.read_object(configuration.entry_root(target), PurePosixPath('manifest.json'))
        backup.require_current_scope(manifest)
        return manifest
    config = load_project_config(target / configuration.CONFIG, catalog=catalog)
    files = [*backup.DEFAULT_FILES, config.rule_entry.as_posix(), *paths]
    files.extend(str(path) for agent in config.agents for path in agent.source_paths)
    files.extend(str(field.path) for field in config.settings)
    return backup.scope_manifest(files, backup.DEFAULT_DIRECTORIES)


def _check_linked_ownership(target: Path, catalog: Catalog, paths: list[str], *, personal: bool, scope: dict | None = None,
                            changing_entry: Path | None = None, wiki: bool = False) -> None:
    """Check ownership for a shared block and compare scopes for variable project exclusions."""
    root = _git_root(target)
    if root is None:
        return
    relative = target.resolve().relative_to(root)
    result = subprocess.run(['git', '-C', str(root), 'worktree', 'list', '--porcelain', '-z'],
                            capture_output=True, text=True, timeout=30, check=True, env=_git_environment())
    for record in result.stdout.split('\0'):
        if not record.startswith('worktree '):
            continue
        peer = Path(record[len('worktree '):])
        if peer.resolve() == root:
            continue
        project = peer / relative
        owner = peer if wiki else project
        links = None
        try:
            # A bound Git root owns its Wiki even when the nested project has a different mode.
            binding = configuration.binding(peer) if wiki else None
            if binding is None:
                owner = project
                links = primary_links(project, target, configuration.CONFIG)
                binding = configuration.binding(target if links else project)
                if links and (binding is None or binding.mode == 'local'):
                    raise ValueError('prepared configuration needs a personal maintenance binding')
        except (OSError, ValueError) as error:
            raise ValueError(f'cannot verify linked worktree configuration at {owner}: {error}') from error
        if binding is not None and (binding.mode != 'local') != personal:
            raise ValueError(f'linked worktree has different configuration ownership: {owner}')
        if wiki:
            exclude_local(peer, paths, enabled=personal, check_only=True, wiki_owner=project)
        elif scope is not None and binding is not None:
            try:
                # A direct consumer follows the primary's proposed binding, even before
                # the transaction writes it. Separate bindings still require a scope comparison.
                shared = (not links and changing_entry is not None and binding.mode == 'repository'
                          and configuration.entry_root(project).resolve() == changing_entry)
                other = scope if links or shared else _personal_scope(project, binding.mode, catalog)
            except (OSError, ValueError) as error:
                raise ValueError(f'cannot verify linked worktree configuration scope at {project}: {error}') from error
            if set(backup.git_ignore_paths(scope)) != set(backup.git_ignore_paths(other)):
                raise ValueError(f'linked worktree has different configuration scope: {project}')
            # Validate the actual proposed rules, including retained host files.
            exclude_local(project, paths, replace=True, check_only=True, peer_links=links, peer_check=True)


def _personal_exclusions(scope: dict) -> list[str]:
    paths = backup.git_ignore_paths(scope)
    if '.agents/' not in paths:
        # Binding and machine state stay private even for a partial backup.
        paths.extend(str(path) for path in (configuration.CONFIG, *backup.LOCAL_STATE))
    return paths


def _require_project_gitignore(target: Path, paths: Sequence[str]) -> None:
    root = _git_root(target)
    if root is None:
        raise ValueError(f'project .gitignore verification needs a Git worktree: {target}')
    prefix = target.absolute().relative_to(root)
    rules_path = confined_target(target, PurePosixPath('.gitignore'))
    git = ['git', '--no-optional-locks', '-C', str(root)]
    environment = _git_environment()
    units: dict[str, tuple[str, bool]] = {}
    probes: dict[str, str] = {}
    absent_directories: dict[str, str] = {}
    for value in sorted(set(paths)):
        relative = safe_relative(value, 'project exclude path')
        destination = confined_target(target, relative)
        directory = value.endswith('/')
        if destination.exists() and not (destination.is_dir() if directory else destination.is_file()):
            raise ValueError(f'configuration ownership conflicts with the existing path: {relative}')
        name = (prefix / str(relative)).as_posix()
        units[name] = (value, directory)
        if directory and not destination.exists():
            absent_directories[name] = value
        else:
            # Query a directory itself, without the trailing slash: a leaf-only
            # rule such as /dir/* must not masquerade as a whole-directory rule.
            probes[name] = value

    pathspecs = list(units)
    listing = subprocess.run([*git, '--literal-pathspecs', 'ls-files', '--cached', '-z', '--', *pathspecs],
                             capture_output=True, text=True, timeout=30, check=True, env=environment)
    if listing.stdout:
        tracked = [PurePosixPath(path).relative_to(PurePosixPath(prefix.as_posix())).as_posix()
                   for path in listing.stdout.rstrip('\0').split('\0')]
        raise ValueError(f'tracked configuration paths at {target}: {", ".join(tracked)}')

    existing = subprocess.run([*git, '--literal-pathspecs', 'ls-files', '--others', '-z', '--', *pathspecs],
                              capture_output=True, text=True, timeout=30, check=True, env=environment)
    for name in existing.stdout.rstrip('\0').split('\0') if existing.stdout else ():
        for unit, (value, directory) in units.items():
            if directory and name.startswith(unit + '/'):
                confined_target(root, PurePosixPath(name))
                probes[name] = value
                break

    expected = rules_path.relative_to(root).as_posix()
    missing = _project_gitignore_gaps(git, probes, expected, environment)
    if absent_directories:
        # Git needs the directory type to evaluate directory-only rules.
        # Copy only relevant rule files into an isolated worktree view; use
        # the real Git directory so ancestor and repository rules still apply.
        git_dir = subprocess.run([*git, 'rev-parse', '--absolute-git-dir'],
                                 capture_output=True, text=True, timeout=30, check=True, env=environment)
        with tempfile.TemporaryDirectory() as scratch:
            scratch_root = Path(scratch)
            parents = set()
            for name in absent_directories:
                relative = PurePosixPath(name)
                (scratch_root / relative).mkdir(parents=True, exist_ok=True)
                parents.update(relative.parents)
            for parent in parents:
                source = root / parent / '.gitignore'
                if not is_link_like(source) and source.is_file():
                    (scratch_root / parent / '.gitignore').write_bytes(source.read_bytes())
            scratch_git = ['git', '--no-optional-locks', '-C', scratch,
                           '--git-dir', git_dir.stdout.strip(), '--work-tree', scratch]
            missing.update(_project_gitignore_gaps(scratch_git, absent_directories, expected, environment))
    if missing:
        raise ValueError(f'project .gitignore lacks effective coverage at {target}: {", ".join(sorted(missing))}')


def _project_gitignore_gaps(git: list[str], probes: dict[str, str], expected: str,
                            environment: dict[str, str]) -> set[str]:
    if not probes:
        return set()
    # A core.excludesFile set to the same relative spelling as the project's
    # .gitignore is still a global rule source. Exclude that lower-priority
    # source from this proof; project and ancestor .gitignore files still apply.
    result = subprocess.run([*git, '-c', 'core.excludesFile=', 'check-ignore',
                             '--no-index', '--non-matching', '-v', '-z', '--stdin'],
                            input='\0'.join(probes) + '\0', capture_output=True, text=True,
                            timeout=30, env=environment)
    if result.returncode not in (0, 1):
        raise ValueError('cannot inspect project Git rules: ' + result.stderr)
    fields = result.stdout.split('\0')
    if len(fields) != 4 * len(probes) + 1:
        raise ValueError('incomplete project Git rule results')
    missing = set()
    for offset, name in enumerate(probes):
        source, _, pattern, reported = fields[4 * offset:4 * offset + 4]
        if reported != name:
            raise ValueError('unexpected project Git rule result')
        if source != expected or not pattern or pattern.startswith('!'):
            missing.add(probes[name])
    return missing


def _verify_project_gitignore(target: Path, *, host_settings: configuration.HostSettings | None = None) -> dict:
    binding = configuration.binding(target)
    if binding is None or binding.mode != 'repository':
        raise ValueError('--project-gitignore requires a repository maintenance binding')
    _, _, state, report = configuration._observe(target, host_settings=host_settings)
    scope = report['scope']
    saved_files, directories = backup.manifest_paths(scope)
    owned_directories = [PurePosixPath(path) for path in directories]
    # Apply considers the observed differences as well as previously applied
    # paths. A local file in a formerly selected directory need not be in the
    # previous receipt's appliedPaths (for example, after an empty snapshot).
    affected = (set(state['appliedPaths']) | set(report['changes'])) - set(report.get('excluded_paths', ()))
    if any(path.casefold() == '.gitignore' for path in [*saved_files, *directories, *affected]):
        raise ValueError('project .gitignore must remain outside the restored configuration')
    relinquished = sorted(path for path in affected if path not in saved_files
                          and not any(directory in PurePosixPath(path).parents for directory in owned_directories))
    if relinquished:
        raise ValueError('resolve paths leaving the previous configuration scope before applying: '
                         + ', '.join(relinquished))
    _require_project_gitignore(target, _personal_exclusions(scope))
    return {'mode': 'repository', **report}


def _sync_scope(target: Path, catalog: Catalog, scope: dict | None, *,
                check_only: bool, changing_entry: Path | None = None) -> list[str]:
    verify = partial(_check_linked_ownership, target, catalog, personal=scope is not None,
                     scope=scope, changing_entry=changing_entry)
    paths = _personal_exclusions(scope) if scope is not None else []
    return exclude_local(target, paths, enabled=scope is not None, replace=True,
                         check_only=check_only, verify_change=verify)


def _sync_nested_wiki(target: Path, root: Path, catalog: Catalog, *, personal: bool,
                      check_only: bool = False) -> list[str]:
    # A nested Wiki has its own shared block even when project paths use .gitignore.
    paths = [*configuration.WIKI_FILES, 'openwiki/', str(backup.WIKI_SYNC_PATH)]
    verify = partial(_check_linked_ownership, target, catalog, personal=personal, wiki=True)
    return exclude_local(root, paths, enabled=personal, check_only=check_only, wiki_owner=target,
                         verify_change=verify)


def _verify_adoption(target: Path, catalog: Catalog, scope: dict) -> None:
    _sync_scope(target, catalog, scope, check_only=True,
                changing_entry=configuration.entry_root(target).resolve())


def sync_git_exclusions(target: Path, catalog: Catalog, paths: list[str] | None = None, *,
                        check_only: bool = False) -> list[str]:
    """Apply the recorded mode's Git behavior to canonical inputs and owned outputs."""
    selected = configuration.binding(target)
    if selected is None:
        return []
    scope = None if selected.mode == 'local' else _personal_scope(target, selected.mode, catalog, paths or ())
    return _sync_scope(target, catalog, scope, check_only=check_only)


def _bind_with_project_gitignore(args: argparse.Namespace, target: Path, current: dict,
                                 binding: MaintenanceConfig) -> dict:
    previous = parse_maintenance(current.get('maintenance'))
    if (previous is None or previous.mode != 'local-only'
            or binding.mode != 'repository' or not args.replace_binding):
        raise ValueError('--project-gitignore binding requires an explicit local-only to repository switch')
    if args.initialize_entry or args.create_repository or args.file:
        raise ValueError('--project-gitignore binding requires an existing entry and does not import files')
    receipt_path = configuration.STATE

    def verify(expected_config: bytes) -> tuple[Path, str, str, bytes | None]:
        if backup.read_file(target, configuration.CONFIG) != expected_config:
            raise ValueError('project config changed during project .gitignore binding')
        if backup.read_file(target, receipt_path) is not None:
            raise ValueError('existing synchronization receipt must be resolved before project .gitignore binding')
        checkout = repository.open_checkout(binding.repository, binding.branch)
        _, entry = configuration.resolve_entry(checkout, binding)
        source_commit = repository._git(checkout, 'rev-parse', 'HEAD')
        manifest, files = backup.read_backup(entry)
        backup.require_current_scope(manifest)
        configuration.require_backup_binding(files, binding)
        roots, directories = backup.manifest_paths(manifest)
        if any(path.casefold() == '.gitignore' for path in [*roots, *directories]):
            raise ValueError('project .gitignore must remain outside the backup configuration')
        rules_path = PurePosixPath('.gitignore')
        rules = backup.read_file(target, rules_path)
        _require_project_gitignore(target, _personal_exclusions(manifest))
        if backup.read_file(target, rules_path) != rules:
            raise ValueError('project .gitignore rules changed during verification')
        return entry, source_commit, backup.fingerprint(manifest, files), rules

    before = backup.read_file(target, configuration.CONFIG)
    if before is None or json.loads(before) != current:
        raise ValueError('project config changed before project .gitignore binding')
    verified = verify(before)
    desired = configuration._json({**current, 'maintenance': configuration.binding_document(binding)})
    plan = build_plan(target, [DesiredFile(configuration.CONFIG, desired)])
    if verify(before) != verified:
        raise ValueError('configuration source or project .gitignore rules changed while binding was prepared')

    def postcondition() -> None:
        if verify(desired) != verified:
            raise ValueError('configuration source or project .gitignore rules changed during binding')

    apply_plan(target, plan, postcondition=postcondition)
    return {'mode': 'repository', 'source': str(verified[0]), 'bound': True, 'tracked_paths': []}


def _bind(args: argparse.Namespace, catalog: Catalog) -> dict:
    target = args.target.absolute()
    if args.mode in {'local', 'local-only'}:
        if args.repository or args.branch or args.entry_directory is not None or args.file or args.create_repository or args.initialize_entry:
            raise ValueError('local and local-only modes do not accept repository arguments')
        selected = {'mode': args.mode}
    else:
        selected = {'mode': 'repository', 'repository': args.repository, 'branch': args.branch,
                    'entryDirectory': args.entry_directory}
    selected_binding = parse_maintenance(selected)
    current = configuration.project_document(target)
    if args.project_gitignore:
        return _bind_with_project_gitignore(args, target, current, selected_binding)
    selected = configuration.binding_document(selected_binding)
    previous = current.get('maintenance')
    previous_binding = parse_maintenance(previous)
    switching = previous_binding is not None and previous_binding != selected_binding
    if switching and not args.replace_binding:
        raise ValueError('maintenance binding already exists; an explicit switch requires --replace-binding')
    plan_root, prefix = target, PurePosixPath()
    deletes: list[PurePosixPath] = []
    retire_wiki_exclusions = None
    wiki_receipt = None
    if switching:
        configuration.require_converged(target)
        deletes.append(configuration.STATE)
        git_root = _git_root(target)
        if git_root is not None and git_root != target.resolve() and configuration.binding(git_root) is None:
            if args.mode == 'local':
                _sync_nested_wiki(target, git_root, catalog, personal=False, check_only=True)
                retire_wiki_exclusions = git_root
            if previous['mode'] == 'repository':
                path = backup.WIKI_SYNC_PATH
                wiki_receipt = backup.read_file(git_root, path)
                wiki_binding = (parse_maintenance(backup.read_object(git_root, path).get('binding'))
                                if wiki_receipt is not None else None)
                if wiki_receipt is not None and (wiki_binding is None or wiki_binding.mode != 'repository'):
                    raise ValueError('OpenWiki synchronization receipt has no verified repository binding')
                if wiki_binding == previous_binding:
                    configuration.require_converged(target, wiki_root=git_root)
                    plan_root = git_root
                    prefix = PurePosixPath(target.resolve().relative_to(git_root).as_posix())
                    deletes = [prefix / configuration.STATE, path]
    config_before = configuration._json(current)
    result = {'mode': args.mode}
    scope = None
    if args.mode == 'repository':
        root = repository.checkout(args.repository, args.branch, create=args.create_repository)
        initialize = args.initialize_entry
        _, entry = configuration.resolve_entry(root, selected_binding, allow_initialize=initialize)
        if initialize and not (entry / 'manifest.json').exists():
            entry.mkdir(parents=True, exist_ok=True)
            configuration.initialize_entry(target, entry, args.file,
                                           config_content=configuration._json({**current, 'maintenance': selected}))
        elif args.file:
            raise ValueError('initial file import is only valid for a new entry; explicitly adopt later edits')
        scope, files = backup.read_backup(entry)
        backup.require_current_scope(scope)
        configuration.require_backup_binding(files, selected_binding)
        result['source'] = str(entry)
    elif args.mode == 'local-only':
        scope = _personal_scope(target, args.mode, catalog)
    _sync_scope(target, catalog, scope, check_only=True)
    if configuration._json(configuration.project_document(target)) != config_before:
        raise ValueError('project config changed while binding was prepared; source work is retained')
    if prefix.parts and backup.read_file(plan_root, backup.WIKI_SYNC_PATH) != wiki_receipt:
        raise ValueError('OpenWiki receipt changed while binding was prepared; source work is retained')
    current['maintenance'] = previous if previous is not None and not switching else selected
    plan = build_plan(plan_root, [DesiredFile(prefix / configuration.CONFIG, configuration._json(current))],
                      delete_paths=deletes)
    apply_plan(plan_root, plan, postcondition=lambda: sync_git_exclusions(target, catalog, check_only=True))
    result['bound'] = True
    result['tracked_paths'] = sync_git_exclusions(target, catalog)
    if retire_wiki_exclusions:
        _sync_nested_wiki(target, retire_wiki_exclusions, catalog, personal=False)
    return result


def _publish(args: argparse.Namespace, *, wiki_root: Path | None) -> dict:
    target = args.target.absolute()
    selected = configuration.binding(target)
    if selected is None or selected.mode != 'repository':
        raise ValueError('publication needs a repository maintenance binding')
    if args.commit and (args.path or args.message):
        raise ValueError('--commit retry cannot include new commit scope or message')
    if args.plan is not None and args.path:
        raise ValueError('use --plan or --path for publication scope')
    checkout = repository.open_checkout(selected.repository, selected.branch)
    prefix, entry = configuration.resolve_entry(checkout, selected)
    wiki_prefix = prefix / configuration.WIKI_STORAGE
    wiki_files = wiki_prefix / 'files'
    expected = None
    paths = args.path
    if args.plan is not None:
        plan = json.loads(args.plan.read_text(encoding='utf-8'))
        source = entry / configuration.WIKI_STORAGE if wiki_root else entry
        if not isinstance(plan, dict) or plan.get('source') != str(source):
            raise ValueError('publication plan belongs to a different configuration source')
        expected = plan.get('source_changes')
        if not isinstance(expected, dict) or any(
                digest is not None and (not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest))
                for digest in expected.values()):
            raise ValueError('publication plan requires exact source paths and content digests')
        paths = sorted(expected)
    if not args.commit and (not paths or not args.message):
        raise ValueError('publication requires exact --plan or --path scope and --message, or --commit retry')

    kept = configuration.kept_host_paths(target) if not wiki_root else ()
    excluded = {str(prefix / 'files' / name).casefold() for name in kept}

    def verify_scope(selected_paths: Sequence[str]) -> None:
        if expected is not None and set(selected_paths) != set(expected):
            raise ValueError('publication scope differs from the accepted plan')
        for value in selected_paths:
            path = safe_relative(value, 'publication path')
            if str(path).casefold() in excluded:
                raise ValueError('cannot publish preserved host settings')
            if prefix not in path.parents:
                raise ValueError('publication scope must stay inside the bound project entry')
            if (wiki_prefix in path.parents) != (wiki_root is not None):
                raise ValueError('publication scope does not match the selected project or nested OpenWiki backup')
            if wiki_root and path != wiki_prefix / 'manifest.json' and (
                    wiki_files not in path.parents
                    or not configuration._wiki_path(backup.backup_path(path.relative_to(wiki_files).as_posix()))):
                raise ValueError('publication path is outside the OpenWiki backup scope')
            if expected is not None:
                content = backup.read_file(checkout, path)
                digest = hashlib.sha256(content).hexdigest() if content is not None else None
                if digest != expected[value]:
                    raise ValueError(f'publication file changed after adoption was reviewed: {value}')

    verify_scope(paths)
    configuration.require_converged(target, wiki_root=wiki_root)
    commit = args.commit or repository.commit_scope(checkout, selected.branch, paths, args.message)
    try:
        # Hooks may modify source inputs; those bytes must reach the target before publication.
        configuration.require_converged(target, wiki_root=wiki_root)
        return {'local_applied': True, **repository.publish(checkout, selected.branch, commit, verify_scope=verify_scope)}
    except (OSError, ValueError, subprocess.SubprocessError):
        # Supply retained-effect evidence; run() still owns the final failure diagnostic.
        print(f'Publication incomplete; local commit {commit} is retained. '
              'Inspect source, target and remote before retrying; no rollback was performed.', file=sys.stderr)
        raise


def _wiki(args: argparse.Namespace, target: Path, catalog: Catalog) -> dict:
    root = _wiki_root(target)
    nested = root if root != target.resolve() else None
    selected = configuration.binding(target)
    if selected is None:
        raise ValueError('OpenWiki needs the project maintenance binding')
    result = {'phase': args.wiki_phase, 'mode': selected.mode, 'wiki_root': str(root)}
    if args.wiki_phase == 'publish':
        return {**result, **_publish(args, wiki_root=nested)}
    wiki = configuration.WIKI_DIRECTORY
    if backup.read_file(root, wiki / '.run.json') is not None:
        raise ValueError('finish the active OpenWiki run before preparing or saving its backup')
    if args.wiki_phase == 'save':
        if selected.mode != 'repository':
            raise ValueError('saving a Wiki backup requires repository maintenance')
        paths = ['openwiki', '.openwikiignore', *args.file]
        for value in args.file:
            if backup.read_file(root, PurePosixPath(value)) is None:
                raise ValueError(f'accepted OpenWiki entry file is missing: {value}')
        if not confined_target(root, wiki).is_dir():
            raise ValueError('the Git root has no OpenWiki directory to save')
        report = configuration.inspect(target, wiki_root=nested)
        if report['source_changed_since_sync']:
            raise ValueError('the backup changed since its last application; prepare it before saving the Wiki')
        if any(path not in paths and wiki not in PurePosixPath(path).parents for path in report['changes']):
            raise ValueError('the backup has differences outside the accepted OpenWiki files; reconcile them before saving')
        preview = args.accept_plan is None

        saved = configuration.adopt(target, paths, wiki_root=nested, preview=preview, accept_plan=args.accept_plan,
                                    verify_scope=None if nested else partial(_verify_adoption, target, catalog))
        if preview:
            return {**result, 'status': 'planned', **saved}
        try:
            configuration.apply(target, wiki_root=nested)
            if not nested:
                result['tracked_paths'] = sync_git_exclusions(target, catalog)
        except (OSError, ValueError, TransactionError):
            print(json.dumps({**result, 'status': 'saved-awaiting-apply', **saved}, ensure_ascii=False), file=sys.stderr)
            raise
        return {**result, 'status': 'saved', **saved}
    applied = {}

    def verify_wiki_scope() -> None:
        if nested:
            _sync_nested_wiki(target, nested, catalog, personal=selected.mode != 'local', check_only=True)
        else:
            sync_git_exclusions(target, catalog, check_only=True)

    verify_wiki_scope()
    if selected.mode == 'repository':
        report = configuration.inspect(target, wiki_root=nested)
        if report['changes'] and args.accept_existing is None:
            return {**result, 'status': 'needs-choice', **report}
        fingerprint = report['fingerprint'] if args.accept_existing is None else args.accept_existing
        applied = configuration.apply(target, accept_existing=fingerprint, wiki_root=nested,
                                      verify_restored=verify_wiki_scope)
    elif args.accept_existing is not None:
        raise ValueError('local OpenWiki maintenance has no backup fingerprint to apply')
    if nested:
        tracked = _sync_nested_wiki(target, nested, catalog, personal=selected.mode != 'local')
    else:
        tracked = sync_git_exclusions(target, catalog, applied.get('managed_paths'))
    return {**result, **applied, 'status': 'ready', 'tracked_paths': tracked}


def run_sync(args: argparse.Namespace, command: str) -> int:
    """Apply one local synchronization scope without invoking full setup."""
    source = Path(__file__).resolve().parents[4]
    target = args.target.absolute()
    try:
        synchronize = synchronize_project if command == 'sync-project' else synchronize_project_rules
        if args.check:
            result = synchronize(source, target, check_only=True)
        else:
            configuration.require_converged(target)
            catalog = load_catalog(source)
            verify_scope = partial(sync_git_exclusions, target, catalog, check_only=True)
            verify_scope()
            result = synchronize(source, target, check_only=False, verify_synchronized=verify_scope)
            tracked = sync_git_exclusions(target, catalog)
            selected = configuration.binding(target)
    except (OSError, ValueError, subprocess.SubprocessError, TransactionError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 2
    output = {'phase': command, 'check': result.check, 'changed_paths': result.changed_paths}
    if command == 'sync-project':
        output['preserved_paths'] = result.preserved_paths
    if not args.check and selected is not None and selected.mode != 'local':
        output['tracked_paths'] = tracked
    print(json.dumps(output, ensure_ascii=False))
    return 1 if result.check == 'drift' else 0


def run(args: argparse.Namespace) -> int:
    if args.configuration_command in {'sync-project', 'sync-project-rules'}:
        return run_sync(args, args.configuration_command)
    try:
        catalog = load_catalog(Path(__file__).resolve().parents[4])
        target = args.target.absolute()
        command = args.configuration_command
        if command == 'bind':
            result = _bind(args, catalog)
        elif command == 'inspect':
            inspector = _verify_project_gitignore if args.project_gitignore else configuration.inspect
            result = inspector(target, host_settings=args.host_settings)
        elif command == 'reconcile':
            if args.accept_plan is not None and not args.adopt_local:
                raise ValueError('--accept-plan requires --adopt-local')
            result = configuration.reconcile(target, adopt_local=args.adopt_local, accept_plan=args.accept_plan,
                                             verify_scope=partial(_verify_adoption, target, catalog))
        elif command == 'wiki':
            result = _wiki(args, target, catalog)
        elif command == 'apply':
            automatic = None if args.auto_sync is None else args.auto_sync == 'on'
            if args.project_gitignore:
                verify = partial(_verify_project_gitignore, target, host_settings=args.host_settings)
                report = verify()
                if report['changes'] and args.accept_existing is None:
                    raise ValueError('inspect and accept the exact configuration differences before applying')
                result = configuration.apply(target, accept_existing=args.accept_existing or report['fingerprint'],
                                             automatic=automatic, host_settings=args.host_settings, verify_restored=verify)
                result['tracked_paths'] = []
            else:
                sync_git_exclusions(target, catalog, check_only=True)
                result = configuration.apply(target, accept_existing=args.accept_existing, automatic=automatic,
                                             host_settings=args.host_settings, verify_restored=lambda: sync_git_exclusions(target, catalog, check_only=True))
                result['tracked_paths'] = sync_git_exclusions(target, catalog, result['managed_paths'])
        elif command == 'adopt':
            result = configuration.adopt(target, args.file, all_paths=args.all,
                                         accept_existing=args.accept_existing,
                                         verify_scope=partial(_verify_adoption, target, catalog))
        elif command == 'update':
            selected = configuration.binding(target)
            if selected is None or selected.mode != 'repository':
                raise ValueError('update needs a repository maintenance binding')
            checkout = repository.open_checkout(selected.repository, selected.branch)
            result = repository.update(checkout, selected.branch)
            configuration.resolve_entry(checkout, selected)
        else:
            result = _publish(args, wiki_root=None)
        print(json.dumps({'operation': command, **result}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError, TransactionError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 2
