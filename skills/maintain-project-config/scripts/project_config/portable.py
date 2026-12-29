"""Explicit, reviewed transport for portable public project documentation."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import stat
import subprocess
import threading
from typing import Callable, Mapping
from pathlib import Path, PurePosixPath

from project_state.catalog import load_catalog
from project_state.paths import confined_target
from project_state.skill_metadata import _frontmatter

from . import repository
from .catalog import parse_maintenance
from .models import Change, ChangeKind, ExpectedEntry, Plan
from .planner import _read_current
from .project_rules import _managed_rule_paths, _plan_project_rule_sync
from .rule_metadata import reject_conditional_rule
from .transaction import apply_plan


MAX_FILE = 256 * 1024
MAX_FILES = 128
MAX_TOTAL = 4 * MAX_FILE
MAX_TREE_BYTES = (MAX_FILES + 1) * 1024
CONFIG = PurePosixPath('.agents/config.json')
MANIFEST = PurePosixPath('portable.json')
SLUG = r'[a-z0-9][a-z0-9_-]{0,63}'
DOC = rf'{SLUG}(?:\.zh-CN)?\.md'
RULE = re.compile(rf'\.agents/rules/{DOC}\Z')
DOCS = re.compile(rf'\.agents/portable-docs/(?:{SLUG}/)*({DOC}|SKILL(?:\.zh-CN)?\.md)\Z')
SKILL_DOC = re.compile(rf'\.agents/skills/({SLUG})/(SKILL(?:\.zh-CN)?\.md|references/(?:{SLUG}/)*{DOC})\Z')
SHA = re.compile(r'[0-9a-f]{40}\Z')
DIGEST = re.compile(r'[0-9a-f]{64}\Z')


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _json(data: bytes) -> object:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate portable document key')
            result[key] = value
        return result
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique)


def _encode(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + '\n').encode()


def _entry(value: str) -> PurePosixPath:
    if not re.fullmatch(rf'projects/{SLUG}', value):
        raise ValueError('portable entry must be projects/<project-slug>')
    return PurePosixPath(value)


def _path(value: object) -> PurePosixPath:
    if not isinstance(value, str) or not (RULE.fullmatch(value) or DOCS.fullmatch(value)):
        raise ValueError('portable path must be an explicitly allowed Rule or inert Markdown document')
    parts = PurePosixPath(value).parts
    reserved = {'con', 'prn', 'aux', 'nul', *(f'com{i}' for i in range(1, 10)), *(f'lpt{i}' for i in range(1, 10))}
    if len(parts) > 10 or any(part.split('.')[0].lower() in reserved for part in parts):
        raise ValueError('unsupported portable filename')
    return PurePosixPath(value)


def _text(path: PurePosixPath, content: bytes) -> bytes:
    if len(content) > MAX_FILE:
        raise ValueError('portable file exceeds size limit')
    text = content.decode('utf-8')
    if any(ord(c) < 32 and c not in '\t\n' for c in text) or text.startswith(('---\n', '---\r\n', '\ufeff')):
        raise ValueError('portable content must be plain UTF-8 Markdown with LF newlines and without metadata')
    if RULE.fullmatch(path.as_posix()):
        reject_conditional_rule(text, path.as_posix())
    return content


def _git_invocation(root: Path, args: tuple[str, ...]) -> tuple[tuple[str, ...], dict[str, str]]:
    env = dict(os.environ, GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0')
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR',
                'GIT_PREFIX', 'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES',
                'GIT_LITERAL_PATHSPECS', 'GIT_GLOB_PATHSPECS', 'GIT_NOGLOB_PATHSPECS', 'GIT_ICASE_PATHSPECS'):
        env.pop(key, None)
    # check-ignore rejects Git's literal pathspec mode; its input is a validated
    # portable path or one of the two fixed Rule index filenames.
    literal = () if args[0] == 'check-ignore' else ('--literal-pathspecs',)
    return ('git', *literal, '-C', str(root), *args), env


def _git(root: Path, *args: str, allow_missing: bool = False) -> bytes | None:
    invocation, env = _git_invocation(root, args)
    result = subprocess.run(invocation, env=env, capture_output=True, timeout=120)
    if result.returncode:
        if allow_missing and result.returncode == 1 and not result.stderr:
            return None
        raise ValueError('portable Git inspection failed: ' + args[0])
    return result.stdout


def _tree_listing(root: Path, commit: str, entry: PurePosixPath) -> bytes:
    """Read only a bounded number of metadata records from the exact entry."""
    invocation, env = _git_invocation(root, ('ls-tree', '-r', '-z', commit, '--', entry.as_posix()))
    with subprocess.Popen(invocation, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, bufsize=0) as process:
        expired = threading.Event()

        def expire() -> None:
            expired.set()
            process.kill()

        timer = threading.Timer(120, expire)
        timer.start()
        try:
            data = bytearray()
            records = 0
            while True:
                # Read at most one record-counting chunk, and never exceed the byte
                # ceiling by more than a single byte when detecting overflow.
                chunk = process.stdout.read(min(8192, MAX_TREE_BYTES + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                records += chunk.count(b'\0')
                if len(data) > MAX_TREE_BYTES or records > MAX_FILES + 1:
                    raise ValueError('portable Git entry exceeds file count or metadata size limit')
            status = process.wait()
            if expired.is_set():
                raise ValueError('portable Git entry inspection timed out')
            if status:
                raise ValueError('portable Git entry inspection failed')
            return bytes(data)
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
            process.wait()
            timer.join()


def _github_document(endpoint: str) -> dict:
    document = json.loads(repository._checked(('gh', 'api', endpoint)))
    if not isinstance(document, dict):
        raise ValueError('GitHub returned invalid portable repository metadata')
    return document


def _public_checkout(checkout: Path, name: str, *, writing: bool) -> str:
    checkout = repository._safe_path(checkout)
    name = repository.validate_repository(name)
    if '/' not in name or name.startswith('https://'):
        raise ValueError('portable configuration currently requires github.com owner/repository')
    top = _git(checkout, 'rev-parse', '--show-toplevel')
    if Path(os.fsdecode(top.rstrip(b'\r\n'))).resolve() != checkout.resolve():
        raise ValueError('portable checkout is not the selected repository root')
    if repository.canonical_repository(repository._origin(checkout)) != repository.canonical_repository(name):
        raise ValueError('portable checkout origin differs from selected repository')
    record = _github_document('repos/' + name)
    owner = record.get('owner', {})
    if (not isinstance(owner, dict) or record.get('private') is not False or record.get('visibility') != 'public'
            or str(record.get('full_name', '')).casefold() != name.casefold()
            or owner.get('type') != 'User'
            or str(owner.get('login', '')).casefold() != name.split('/')[0].casefold()):
        raise ValueError('portable source must be the explicitly selected public personal repository')
    if writing:
        user = _github_document('user')
        if str(user.get('login', '')).casefold() != owner['login'].casefold():
            raise ValueError('portable export requires the authenticated repository owner')
    return str(record['full_name']).lower()


def _public_commit(checkout: Path, name: str, commit: str) -> None:
    if not SHA.fullmatch(commit):
        raise ValueError('portable import requires a full commit SHA')
    local_tree = _git(checkout, 'rev-parse', commit + '^{tree}').decode().strip()
    git_commit = _github_document('repos/' + name + '/git/commits/' + commit)
    tree = git_commit.get('tree')
    if git_commit.get('sha') != commit or not isinstance(tree, dict) or tree.get('sha') != local_tree:
        raise ValueError('selected commit is not verified in the public repository')


def _manifest(name: str, entry: PurePosixPath, files: dict[PurePosixPath, bytes]) -> bytes:
    return _encode({'format': 1, 'repository': name, 'entry': entry.as_posix(),
                    'files': [{'path': str(path), 'sha256': _digest(content)}
                              for path, content in sorted(files.items())]})


def _manifest_paths(data: bytes, name: str, entry: PurePosixPath) -> dict[PurePosixPath, str]:
    record = _json(data)
    if (not isinstance(record, dict) or set(record) != {'format', 'repository', 'entry', 'files'}
            or type(record['format']) is not int or record['format'] != 1
            or record['repository'] != name or record['entry'] != entry.as_posix()
            or not isinstance(record['files'], list) or len(record['files']) > MAX_FILES):
        raise ValueError('portable manifest does not match the selected repository and entry')
    result = {}
    names = set()
    for file in record['files']:
        if not isinstance(file, dict) or set(file) != {'path', 'sha256'}:
            raise ValueError('invalid portable manifest file record')
        path = _path(file['path'])
        digest = file['sha256']
        if path.as_posix().casefold() in names or not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise ValueError('duplicate portable file or invalid digest')
        names.add(path.as_posix().casefold())
        result[path] = digest
    return result


def _blob(checkout: Path, object_id: str) -> bytes:
    if not SHA.fullmatch(object_id):
        raise ValueError('invalid portable blob identity')
    size = int(_git(checkout, 'cat-file', '-s', object_id))
    if size > MAX_FILE:
        raise ValueError('portable blob exceeds size limit')
    return _git(checkout, 'cat-file', 'blob', object_id)


def _bundle(checkout: Path, name: str, entry: PurePosixPath, commit: str) -> dict[PurePosixPath, bytes]:
    if not SHA.fullmatch(commit) or _git(checkout, 'cat-file', '-t', commit).strip() != b'commit':
        raise ValueError('portable bundle requires a fixed Git commit')
    tree = _tree_listing(checkout, commit, entry)
    objects = {}
    prefix = entry.as_posix() + '/'
    for row in tree.split(b'\0'):
        if not row:
            continue
        metadata, filename = row.split(b'\t', 1)
        mode, kind, object_id = metadata.decode('ascii').split()
        filename = filename.decode('utf-8')
        if mode != '100644' or kind != 'blob' or not filename.startswith(prefix):
            raise ValueError('portable entry contains an unsupported Git object')
        relative = filename[len(prefix):]
        path = MANIFEST if relative == MANIFEST.as_posix() else _path(relative)
        if path in objects:
            raise ValueError('duplicate portable Git path')
        objects[path] = object_id
        if len(objects) > MAX_FILES + 1:
            raise ValueError('too many portable files')
    if MANIFEST not in objects:
        raise ValueError('portable entry has no portable.json manifest')
    manifest = _manifest_paths(_blob(checkout, objects.pop(MANIFEST)), name, entry)
    if manifest.keys() != objects.keys():
        raise ValueError('portable entry differs from its exact manifest scope')
    result = {}
    total = 0
    for path, expected in manifest.items():
        content = _text(path, _blob(checkout, objects[path]))
        total += len(content)
        if total > MAX_TOTAL or _digest(content) != expected:
            raise ValueError('portable bundle size or digest mismatch')
        result[path] = content
    return result


def _regular(root: Path, path: PurePosixPath) -> tuple[bytes | None, ExpectedEntry | None]:
    file = confined_target(root, path)
    if file.exists():
        info = file.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o111 or info.st_size > MAX_FILE:
            raise ValueError('portable path is not a small non-executable regular file: ' + str(path))
    return _read_current(root, path)


def _selected(target: Path, selectors: list[str]) -> dict[PurePosixPath, bytes]:
    if len(selectors) > MAX_FILES:
        raise ValueError('select each portable file explicitly')
    mappings = {}
    names = set()
    for selector in selectors:
        skill = SKILL_DOC.fullmatch(selector)
        destination = ('.agents/portable-docs/skills/' + '/'.join(skill.groups())
                       if skill else selector)
        path = _path(destination)
        if path.as_posix().casefold() in names:
            raise ValueError('duplicate portable selection')
        names.add(path.as_posix().casefold())
        mappings[path] = (PurePosixPath(selector), skill is not None)
    result = {}
    for path, (source, skill) in mappings.items():
        content, _ = _regular(target, source)
        if content is None:
            raise ValueError('selected portable file is absent: ' + str(source))
        if skill and source.name in {'SKILL.md', 'SKILL.zh-CN.md'}:
            # No remote Skill metadata is transferred; this is a non-discovered reference.
            _, body = _frontmatter(content.decode('utf-8'), str(source))
            content = body.encode()
        result[path] = _text(path, content.replace(b'\r\n', b'\n'))
    if sum(len(content) for content in result.values()) > MAX_TOTAL:
        raise ValueError('portable selection exceeds total size limit')
    return result


def _plan(root: Path, previous: Mapping[PurePosixPath, bytes],
          desired: Mapping[PurePosixPath, bytes], *, require_lf_checkout: bool = False) -> Plan:
    changes = []
    for path in sorted(previous.keys() | desired.keys()):
        before, expected = _regular(root, path)
        old, new = previous.get(path), desired.get(path)
        if before != old and before != new:
            if (require_lf_checkout and before is not None and old is not None
                    and before.replace(b'\r\n', b'\n') == old):
                raise ValueError('portable export requires a clean LF checkout; use a separate clone with checkout-local core.autocrlf=false')
            raise ValueError('portable target has an unaccepted local file or change: ' + str(path))
        kind = (ChangeKind.UNCHANGED if before == new else ChangeKind.DELETE if new is None
                else ChangeKind.CREATE if before is None else ChangeKind.UPDATE)
        if before is not None or new is not None:
            changes.append(Change(kind, path, new, expected))
    return Plan(tuple(changes))


def _review(operation: str, name: str, entry: PurePosixPath, target: Path,
            source: object, plan: Plan, acceptance: str | None, *,
            contents: Mapping[PurePosixPath, bytes],
            postcondition: Callable[[], None] | None = None) -> dict:
    rows = []
    for change in plan.changes:
        before = None if change.expected is None else change.expected.content
        after = change.content
        rows.append({'path': str(change.path), 'change': change.kind.value,
                     'before': None if before is None else _digest(before),
                     'before_mode': None if change.expected is None else change.expected.mode,
                     'before_identity': None if change.expected is None else change.expected.identity,
                     'after': None if after is None else _digest(after),
                     'diff': list(difflib.unified_diff(
                         (before or b'').decode('utf-8').splitlines(keepends=True),
                         (after or b'').decode('utf-8').splitlines(keepends=True),
                         fromfile='before/' + str(change.path), tofile='after/' + str(change.path), n=0))})
    report = {'repository': name, 'entry': entry.as_posix(), 'target': str(target),
              'operation': operation, 'source': source, 'changes': rows,
              'portable_contents': {str(path): content.decode('utf-8')
                                    for path, content in sorted(contents.items())}}
    guards = [(str(path), None if expected is None else
               (_digest(expected.content), expected.mode, expected.identity))
              for path, expected in plan.read_guards]
    fingerprint = _digest(_encode([report, guards]))
    if acceptance is not None:
        if acceptance != fingerprint:
            raise ValueError('portable reviewed plan changed; inspect again')
        apply_plan(target, plan, postcondition=postcondition)
    return {**report, 'fingerprint': fingerprint, 'applied': acceptance is not None}


def _entry_files(checkout: Path, entry: PurePosixPath, expected: set[PurePosixPath]) -> None:
    """Census only this explicitly selected public entry, without opening unknown files."""
    root = confined_target(checkout, entry)
    if not root.exists():
        if expected:
            raise ValueError('portable entry is missing from checkout')
        return
    pending = [root]
    found = set()
    entries = 0
    while pending:
        directory = pending.pop()
        if not directory.is_dir():
            raise ValueError('portable entry is not a directory')
        for file in directory.iterdir():
            entries += 1
            if entries > MAX_FILES * 12:
                raise ValueError('portable entry contains too many local paths')
            relative = PurePosixPath(file.relative_to(root).as_posix())
            confined_target(checkout, entry / relative)
            if file.is_dir():
                # Empty directories are not part of a Git entry and need not be removed.
                pending.append(file)
            elif relative not in expected:
                raise ValueError('unexpected file in portable entry')
            else:
                found.add(relative)
    if found != expected:
        raise ValueError('portable checkout scope differs from committed entry')


def _roots(target: Path, checkout: Path) -> tuple[Path, Path]:
    target, checkout = repository._safe_path(target).resolve(), repository._safe_path(checkout).resolve()
    if not target.is_dir() or not checkout.is_dir():
        raise ValueError('portable project and checkout must exist as directories')
    if target == checkout or target in checkout.parents or checkout in target.parents:
        raise ValueError('portable project and public checkout must be separate')
    return target, checkout


def export(target: Path, checkout: Path, name: str,
           entry: PurePosixPath, selectors: list[str], acceptance: str | None) -> dict:
    target, checkout = _roots(target, checkout)
    entry = _entry(entry.as_posix())
    name = _public_checkout(checkout, name, writing=True)
    files = _selected(target, selectors)
    if _git(checkout, 'status', '--porcelain', '--untracked-files=all', '--', entry.as_posix()):
        raise ValueError('portable source entry has unpublished working changes')
    directory = confined_target(checkout, entry)
    head = _git(checkout, 'rev-parse', '--verify', '--quiet', 'HEAD', allow_missing=True)
    previous = {}
    if directory.exists():
        if head is None:
            raise ValueError('portable entry already exists without a committed manifest')
        previous = _bundle(checkout, name, entry, head.decode().strip())
    _entry_files(checkout, entry, set(previous) | ({MANIFEST} if directory.exists() else set()))
    destination = {entry / path: data for path, data in files.items()}
    destination[entry / MANIFEST] = _manifest(name, entry, files)
    old = {entry / path: data for path, data in previous.items()}
    if directory.exists():
        old[entry / MANIFEST] = _blob_from_manifest(checkout, head.decode().strip(), entry)
    plan = _plan(checkout, old, destination, require_lf_checkout=True)
    def verify_entry() -> None:
        _entry_files(checkout, entry, set(files) | {MANIFEST})
    return _review('export', name, entry, checkout,
                   {'project': str(target), 'files': selectors,
                    'base': None if head is None else head.decode().strip()},
                   plan, acceptance, contents=files, postcondition=verify_entry)


def _blob_from_manifest(checkout: Path, commit: str, entry: PurePosixPath) -> bytes:
    object_id = _git(checkout, 'rev-parse', commit + ':' + (entry / MANIFEST).as_posix()).decode().strip()
    return _blob(checkout, object_id)


def import_bundle(source_root: Path, target: Path, checkout: Path, name: str,
                  entry: PurePosixPath, commit: str, previous_commit: str | None,
                  acceptance: str | None) -> dict:
    target, checkout = _roots(target, checkout)
    entry = _entry(entry.as_posix())
    name = _public_checkout(checkout, name, writing=False)
    _public_commit(checkout, name, commit)
    files = _bundle(checkout, name, entry, commit)
    previous = {}
    if previous_commit is not None:
        _public_commit(checkout, name, previous_commit)
        previous = _bundle(checkout, name, entry, previous_commit)
    config, config_guard = _read_current(target, CONFIG)
    document = _json(config) if config is not None else {}
    if not isinstance(document, dict):
        raise ValueError('invalid local project configuration')
    binding = parse_maintenance(document.get('maintenance'))
    if binding is None or binding.mode not in {'local', 'local-only'}:
        raise ValueError('portable import requires an established local or local-only project')
    rules = {path: files.get(path) for path in previous.keys() | files.keys()
             if RULE.fullmatch(str(path))}
    managed = _managed_rule_paths(target, load_catalog(source_root))
    if managed.intersection(rules):
        raise ValueError('portable import cannot replace a SmartKit-owned Rule')
    plan = _plan(target, previous, files)
    guards = ((CONFIG, config_guard),)
    if rules:
        index = _plan_project_rule_sync(source_root, target, rule_updates=rules)
        if index.read_guards != guards:
            raise ValueError('project configuration changed while planning portable import')
        plan = Plan(plan.changes + index.changes, index.read_guards)
    else:
        plan = Plan(plan.changes, guards)
    if binding.mode == 'local-only':
        for change in plan.changes:
            if (_git(target, 'ls-files', '--', str(change.path))
                    or _git(target, 'check-ignore', '--no-index', '--', str(change.path),
                            allow_missing=True) is None):
                raise ValueError('local-only portable path must already be excluded from business Git')
    def verify_index() -> None:
        if rules and any(change.kind is not ChangeKind.UNCHANGED
                         for change in _plan_project_rule_sync(source_root, target).changes):
            raise ValueError('portable Rule index did not converge')
    return _review('import', name, entry, target,
                   {'commit': commit, 'previous_commit': previous_commit}, plan, acceptance,
                   contents=files, postcondition=verify_index)


def add_arguments(command: argparse.ArgumentParser) -> None:
    actions = command.add_subparsers(dest='portable_action', required=True)
    for action in ('export', 'import'):
        parser = actions.add_parser(action, allow_abbrev=False)
        parser.add_argument('--target', type=Path, required=True)
        parser.add_argument('--checkout', type=Path, required=True)
        parser.add_argument('--repository', required=True)
        parser.add_argument('--entry-directory', required=True)
        parser.add_argument('--accept-plan', help='Apply only the exact reviewed complete diff')
        if action == 'export':
            selection = parser.add_mutually_exclusive_group(required=True)
            selection.add_argument('--file', action='append', default=[])
            selection.add_argument('--empty', action='store_true', help='Explicitly select no portable files')
        else:
            parser.add_argument('--commit', required=True)
            parser.add_argument('--previous-commit')


def run(args: argparse.Namespace, source_root: Path) -> dict:
    target, checkout = args.target, args.checkout
    entry = _entry(args.entry_directory)
    if args.portable_action == 'export':
        return export(target, checkout, args.repository, entry, args.file, args.accept_plan)
    return import_bundle(source_root, target, checkout, args.repository, entry,
                         args.commit, args.previous_commit, args.accept_plan)
