from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from pathlib import Path, PurePosixPath

# The pinned implementation remains read-only, including during its imports.
sys.dont_write_bytecode = True

import agents_setup  # Expose the supported maintenance engine.
from project_state.models import ContractError
from project_state.catalog import load_catalog, safe_relative
from project_config.catalog import parse_external_skills, parse_mcp_servers, parse_project_agents, parse_rule_entry
from agents_setup.agent_discovery import discover_native_agents
from project_config.discovery import DiscoveryError, discover_project_rules, discover_project_skills
from agents_setup.generation import blueprint_files, blueprint_root, generation_requests
from agents_setup.external import ExternalSkillError, snapshot_external_skills
from project_state.paths import is_link_like as _is_link_like
from project_state.models import Catalog, Harness
from project_config.models import ChangeKind, NativeAgentConfig, Plan, ProjectConfig
from project_state.ownership import OWNERSHIP_PATH, OwnershipError
from project_config.ownership import load_ownership, verify_ownership
from project_config.planner import PlanningError, build_plan
from project_state.paths import CHINESE_MIRROR_SUFFIX, ProjectError, confined_target, is_contract_output, is_project_mirror
from project_config.project import inspect_project
from agents_setup.renderer import RenderError, render_desired_state
from project_config.project_rules import validate_project_rule_index
from project_state.skill_registry import load_skill_registry
from agents_setup.source import InvalidFetchedSource, validate_source
from project_config.transaction import TransactionError, apply_plan
from project_config import project_configuration, project_configuration_cli
from project_config.catalog import parse_maintenance, parse_project_settings
from project_state.migrations import load_migrations
from agents_setup.validation import validate_rendered_state


_COMMIT = re.compile(r'^[0-9a-fA-F]{40}$')
_REQUEST_NAME = 'request.json'
_GENERATED_NAME = 'generated'
_GENERATION_MANIFEST = '.setup-generation.json'
_GENERATION_VERSION = 2
_HARNESSES = tuple(Harness)


class SetupError(ValueError):
    """Raised when a pinned setup session cannot be used safely."""


def normalize_source_commit(source_commit: str) -> str | None:
    """Convert the bootstrap-only offline sentinel at the pinned CLI boundary."""
    if source_commit == 'offline':
        return None
    if not isinstance(source_commit, str) or not _COMMIT.fullmatch(source_commit):
        raise ValueError('source_commit must be offline or a 40-character hexadecimal commit')
    return source_commit.lower()


def _private_session(value: Path) -> Path:
    session = Path(value).absolute()
    current = Path(session.anchor)
    for part in session.parts[1:]:
        current /= part
        try:
            status = current.lstat()
        except OSError as error:
            raise SetupError(f'session path cannot be inspected: {current}') from error
        if stat.S_ISLNK(status.st_mode) or _is_link_like(current):
            raise SetupError(f'session path contains an unsafe link: {current}')
    try:
        status = session.stat()
    except OSError as error:
        raise SetupError('session is unavailable') from error
    if not stat.S_ISDIR(status.st_mode):
        raise SetupError('session is not a directory')
    if os.name == 'posix' and (
        status.st_uid != os.geteuid() or stat.S_IMODE(status.st_mode) != 0o700
    ):
        raise SetupError('session must be private, exact mode 0700, and owned by the current user')
    return session


def _write_json(path: Path, document: Mapping[str, object]) -> None:
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as error:
        raise SetupError(f'session file already exists: {path.name}') from error
    try:
        encoded = (json.dumps(document, sort_keys=True, indent=2) + '\n').encode('utf-8')
        remaining = encoded
        while remaining:
            written = os.write(descriptor, remaining)
            remaining = remaining[written:]
    finally:
        os.close(descriptor)


def _read_json(path: Path, label: str) -> Mapping[str, object]:
    try:
        if path.is_symlink() or not path.is_file():
            raise SetupError(f'{label} must be a regular file')
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SetupError(f'cannot read {label}') from error
    if not isinstance(value, Mapping):
        raise SetupError(f'{label} must be a JSON object')
    return value


def _request(
    source_commit: str | None,
    config: ProjectConfig,
    catalog: Catalog,
    *,
    target: Path,
    source_root: Path,
    source_fingerprint: str,
    external_snapshot_sha256: str | None,
    target_fingerprint: str,
) -> dict[str, object]:
    requests = generation_requests(
        source_root, target, catalog, load_ownership(target, catalog=catalog),
    )
    return {
        'target': str(target),
        'source_root': str(source_root),
        'source_commit': source_commit,
        'source_fingerprint': source_fingerprint,
        'external_snapshot_sha256': external_snapshot_sha256,
        'target_fingerprint': target_fingerprint,
        'configuration_fingerprint': project_configuration.require_converged(target),
        'maintenance': project_configuration.binding_document(config.maintenance) if config.maintenance else None,
        'settings': [{'path': str(item.path), 'key': item.key, 'value': item.value} for item in config.settings],
        'rule_entry': config.rule_entry.as_posix(),
        'harnesses': [item.value for item in _HARNESSES],
        'selected_rules': list(config.selected_rules),
        'selected_skills': list(config.selected_skills),
        'external_sources': [
            {
                'source': source.id,
                **({'ref': source.ref} if source.ref is not None else {}),
                'include': [item.path.as_posix() for item in source.skills],
            }
            for source in config.external_sources
        ],
        'mcp_servers': [
            {
                'id': server.id,
                'harnesses': [harness.value for harness in server.harnesses],
                **({'command': server.command} if server.command is not None else {}),
                **({'args': list(server.args)} if server.args else {}),
                **({'cwd': server.cwd} if server.cwd is not None else {}),
                **({'env': list(server.env)} if server.env else {}),
                **({'url': server.url} if server.url is not None else {}),
                **({
                    'overrides': [
                        {
                            'when': {
                                **({
                                    'harnesses': [
                                        harness.value for harness in override.harnesses
                                    ]
                                } if override.harnesses is not None else {}),
                                **({
                                    'operatingSystems': [
                                        item.value for item in override.operating_systems
                                    ]
                                } if override.operating_systems is not None else {}),
                            },
                            'set': {
                                **({
                                    'command': override.command
                                } if override.command is not None else {}),
                                **({
                                    'args': list(override.args)
                                } if override.args is not None else {}),
                                **({'cwd': override.cwd} if override.cwd is not None else {}),
                                **({
                                    'env': list(override.env)
                                } if override.env is not None else {}),
                                **({'url': override.url} if override.url is not None else {}),
                            },
                        }
                        for override in server.overrides
                    ]
                } if server.overrides else {}),
                **({
                    'readiness': {
                        **({
                            'harnesses': [
                                harness.value for harness in server.readiness.harnesses
                            ]
                        } if server.readiness.harnesses is not None else {}),
                        **({
                            'operatingSystems': [
                                item.value for item in server.readiness.operating_systems
                            ]
                        } if server.readiness.operating_systems is not None else {}),
                        **({
                            'checks': [dict(check) for check in server.readiness.checks]
                        } if server.readiness.checks is not None else {}),
                    }
                } if server.readiness is not None else {}),
            }
            for server in config.mcp_servers
        ],
        'project_agents': [
            {
                'id': agent.id,
                **({'source': agent.source.as_posix()} if agent.source is not None else {}),
                'description': agent.description,
                'harnesses': {
                    host: ({'native_source': value.native_source.as_posix()}
                           if isinstance(value, NativeAgentConfig) else
                           {key: item for key, item in asdict(value).items() if item is not None})
                    for host, value in (
                        ('codex', agent.codex), ('cursor', agent.cursor),
                        ('copilot', agent.copilot), ('qoder', agent.qoder),
                    ) if value is not None
                },
            }
            for agent in config.agents
        ],
        'generation_requests': requests,
    }


def _selected_request_ids(
    value: object,
    *,
    catalog: Catalog,
    kind: str,
) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SetupError(f'session request {kind} selections must be an array of IDs')
    if len(value) != len(set(value)):
        raise SetupError(f'session request {kind} selections contain duplicates')
    available = {
        asset.id
        for asset in catalog.assets
        if asset.kind == kind and not asset.control_plane
    }
    if set(value) - available:
        raise SetupError(f'session request {kind} selections contain unknown IDs')
    return tuple(value)


def _request_config(
    request: Mapping[str, object],
    source_commit: str | None,
    *,
    target: Path,
    source_root: Path,
    catalog: Catalog,
) -> ProjectConfig:
    required = {
        'target', 'source_root', 'source_commit', 'harnesses', 'selected_rules',
        'selected_skills', 'external_sources', 'mcp_servers', 'generation_requests',
        'external_snapshot_sha256', 'project_agents', 'source_fingerprint',
        'target_fingerprint', 'configuration_fingerprint', 'maintenance', 'settings', 'rule_entry',
    }
    if set(request) != required:
        raise SetupError('session request has an invalid shape')
    if request.get('source_commit') != source_commit:
        raise SetupError('session request source commit does not match this pinned source')
    if request.get('target') != str(target):
        raise SetupError('session request target does not match this invocation')
    if request.get('source_root') != str(source_root):
        raise SetupError('session request source root does not match this pinned source')
    source_fingerprint = request.get('source_fingerprint')
    if (
        not isinstance(source_fingerprint, str)
        or len(source_fingerprint) != 64
        or any(character not in '0123456789abcdef' for character in source_fingerprint)
    ):
        raise SetupError('session request source fingerprint is invalid')
    fingerprint = request.get('target_fingerprint')
    if (
        not isinstance(fingerprint, str)
        or len(fingerprint) != 64
        or any(character not in '0123456789abcdef' for character in fingerprint)
    ):
        raise SetupError('session request target fingerprint is invalid')
    try:
        snapshot_digest = request['external_snapshot_sha256']
        if snapshot_digest is not None and (
            not isinstance(snapshot_digest, str)
            or len(snapshot_digest) != 64
            or any(character not in '0123456789abcdef' for character in snapshot_digest)
        ):
            raise ValueError
        harnesses = tuple(Harness(item) for item in request['harnesses'])
        if harnesses != _HARNESSES:
            raise ValueError
        selections = (
            _selected_request_ids(request['selected_rules'], catalog=catalog, kind='rule'),
            _selected_request_ids(request['selected_skills'], catalog=catalog, kind='skill'),
        )
        generation = request['generation_requests']
        expected_generation = {
            asset.target.as_posix(): {
                'id': asset.id,
                'source': asset.source.as_posix(),
                'target': asset.target.as_posix(),
                'mirror': asset.target.with_suffix(CHINESE_MIRROR_SUFFIX).as_posix(),
            }
            for asset in catalog.assets
            if asset.kind == 'blueprint' and asset.target is not None
        }
        if (
            not isinstance(generation, list)
            or {
                item.get('target') for item in generation if isinstance(item, Mapping)
            } != set(expected_generation)
            or len(generation) != len({item.get('id') for item in generation if isinstance(item, Mapping)})
            or any(
                not isinstance(item, Mapping)
                or dict(item) != expected_generation.get(item.get('target'))
                for item in generation
            )
        ):
            raise ValueError
        external_sources = parse_external_skills(request['external_sources'], catalog)
        mcp_servers = parse_mcp_servers(request['mcp_servers'])
        project_agents = parse_project_agents(request['project_agents'])
        config = ProjectConfig(
            *selections, external_sources, mcp_servers, project_agents,
            parse_maintenance(request['maintenance']), parse_project_settings(request['settings']),
            parse_rule_entry(request['rule_entry']),
        )
    except (KeyError, TypeError, ValueError, SetupError) as error:
        raise SetupError('session request has invalid setup choices') from error
    return config


def _manifest_outputs(
    manifest: Mapping[str, object], generation_requests: object, *, complete: bool,
) -> dict[PurePosixPath, str]:
    if not isinstance(generation_requests, list) or not all(
        isinstance(item, Mapping) for item in generation_requests
    ):
        raise SetupError('session generation requests are invalid')
    expected_requests = {
        str(item['id']): PurePosixPath(str(item['target']))
        for item in generation_requests
    }
    if set(manifest) != {'version', 'requests'} or manifest.get('version') != _GENERATION_VERSION:
        raise SetupError('generation manifest has an invalid shape')
    declarations = manifest.get('requests')
    if not isinstance(declarations, list):
        raise SetupError('generation manifest requests must be an array')
    declared: dict[PurePosixPath, str] = {}
    seen_ids: set[str] = set()
    for declaration in declarations:
        if not isinstance(declaration, Mapping) or set(declaration) != {'id', 'outputs'}:
            raise SetupError('generation manifest request has an invalid shape')
        request_id = declaration.get('id')
        outputs = declaration.get('outputs')
        if (
            not isinstance(request_id, str)
            or request_id not in expected_requests
            or request_id in seen_ids
            or not isinstance(outputs, list)
            or not outputs
        ):
            raise SetupError('generation manifest request does not match the session request')
        seen_ids.add(request_id)
        primary = expected_requests[request_id]
        paths: list[PurePosixPath] = []
        digests: dict[PurePosixPath, str] = {}
        for output in outputs:
            if (not isinstance(output, Mapping) or set(output) != {'path', 'sha256'}
                    or not isinstance(output['path'], str)
                    or not isinstance(output['sha256'], str)
                    or re.fullmatch(r'[0-9a-f]{64}', output['sha256']) is None):
                raise SetupError('generation manifest output must contain a path and SHA256 digest')
            try:
                path = safe_relative(output['path'], 'generation manifest output path')
            except ContractError as error:
                raise SetupError('generation manifest contains an unsafe output path') from error
            paths.append(path)
            digests[path] = output['sha256']
        if len(paths) != len(set(paths)) or primary not in paths:
            raise SetupError('generation manifest must declare each primary target exactly once')
        mirror = primary.with_suffix(CHINESE_MIRROR_SUFFIX)
        if mirror not in paths:
            raise SetupError(f'generation manifest must declare the requested mirror: {mirror}')
        if any(not is_contract_output(primary, path) for path in paths):
            if primary.parts[:2] == ('.agents', 'rules'):
                raise SetupError('generated Rule request can only add its matching .zh-CN.md mirror')
            raise SetupError('generated Skill supporting output is outside its Skill directory')
        if set(declared).intersection(paths):
            raise SetupError('generation manifest declares one output more than once')
        declared.update(digests)
    if complete and seen_ids != set(expected_requests):
        raise SetupError('generation manifest does not declare every generation request')
    return declared


def _generated_outputs(
    session: Path,
    generation_requests: object,
) -> tuple[Path, dict[PurePosixPath, str]]:
    root = session / _GENERATED_NAME
    try:
        status = root.lstat()
    except OSError as error:
        raise SetupError('generated output directory is missing') from error
    if _is_link_like(root) or not stat.S_ISDIR(status.st_mode):
        raise SetupError('generated output directory is not a safe directory')
    manifest = _read_json(root / _GENERATION_MANIFEST, 'generation manifest')
    declared = _manifest_outputs(manifest, generation_requests, complete=True)
    files: set[str] = set()
    expected_directories = {
        PurePosixPath('.'), PurePosixPath('.agents'),
        PurePosixPath('.agents/rules'), PurePosixPath('.agents/skills'),
    }
    for expected_path in declared:
        parent = expected_path.parent
        while parent != PurePosixPath('.'):
            expected_directories.add(parent)
            parent = parent.parent
    entries: list[Path] = []
    for directory, directories, names in os.walk(
        root, topdown=True, followlinks=False,
    ):
        parent = Path(directory)
        retained: list[str] = []
        for name in directories:
            path = parent / name
            entries.append(path)
            if not _is_link_like(path):
                retained.append(name)
        directories[:] = retained
        entries.extend(parent / name for name in names)
    for path in sorted(entries, key=lambda item: item.relative_to(root).as_posix()):
        try:
            status = path.lstat()
        except OSError as error:
            raise SetupError('generated output cannot be inspected') from error
        if _is_link_like(path):
            raise SetupError('generated output contains a link-like entry')
        relative = PurePosixPath(path.relative_to(root).as_posix())
        if path.is_file() and relative == PurePosixPath(_GENERATION_MANIFEST):
            continue
        if path.is_file():
            files.add(path.relative_to(root).as_posix())
        elif path.is_dir() and relative not in expected_directories:
            raise SetupError(
                'generated output contains an undeclared directory: '
                f'{relative.as_posix()}; declare exact outputs in {_GENERATION_MANIFEST}'
            )
        elif not path.is_dir():
            raise SetupError('generated output contains a non-file entry')
    expected = {path.as_posix() for path in declared}
    if files != expected:
        raise SetupError('generated outputs must match the exact generation manifest')
    for relative, expected_digest in declared.items():
        if hashlib.sha256((root / relative).read_bytes()).hexdigest() != expected_digest:
            raise SetupError(f'registered output changed; cancel and restart: {relative}')
    return root, declared


def _target_link_boundary(
    root: Path,
    relative: PurePosixPath,
) -> PurePosixPath | None:
    current = root
    for part in relative.parts:
        current /= part
        if _is_link_like(current):
            return PurePosixPath(current.relative_to(root).as_posix())
    return None


def _add_target_tree(
    root: Path,
    relative: PurePosixPath,
    paths: dict[PurePosixPath, bool],
) -> None:
    """Add one setup-consumed tree without traversing a link-like boundary."""
    paths[relative] = True
    boundary = _target_link_boundary(root, relative)
    if boundary is not None:
        paths[boundary] = True
        return
    target = root.joinpath(*relative.parts)
    if not target.exists() or not target.is_dir():
        return

    def fail(error: OSError) -> None:
        # Both frozen evidence and writer inputs require the complete consumed tree.
        raise error

    for directory, directories, files in os.walk(
        target, topdown=True, followlinks=False, onerror=fail,
    ):
        parent = Path(directory)
        retained: list[str] = []
        for name in directories:
            child = parent / name
            child_relative = PurePosixPath(child.relative_to(root).as_posix())
            paths[child_relative] = True
            if not _is_link_like(child):
                retained.append(name)
        directories[:] = retained
        for name in files:
            child = parent / name
            paths[PurePosixPath(child.relative_to(root).as_posix())] = True


def _target_evidence_paths(
    root: Path,
    *,
    source_root: Path,
    catalog: Catalog,
    config: ProjectConfig,
) -> dict[PurePosixPath, bool]:
    """Return the closed target surface consumed by setup after prepare.

    The boolean records whether file bytes, rather than only entry presence and type, are
    setup evidence. Native rule-led Skill entries are validated and frozen as content.
    Ordinary project Skill bodies remain project-owned and unconsumed unless another
    declared setup input, such as a managed asset, includes them.
    """
    root = Path(root).absolute()
    source_root = Path(source_root).absolute()
    paths: dict[PurePosixPath, bool] = {PurePosixPath('.'): False}

    def add(relative: PurePosixPath, *, content: bool = True) -> None:
        paths[relative] = paths.get(relative, False) or content

    add(PurePosixPath('.agents/config.json'))
    add(config.rule_entry)
    add(OWNERSHIP_PATH)
    try:
        previous = load_ownership(root, catalog=catalog)
    except OwnershipError as error:
        raise SetupError(str(error)) from error
    if previous is not None:
        for contract in previous.contracts:
            for output in contract.outputs:
                add(output)
            if contract.target.name == 'SKILL.md':
                _add_target_tree(root, contract.target.parent, paths)
        for asset in previous.assets:
            if asset.kind == 'tree':
                _add_target_tree(root, asset.path, paths)
            else:
                add(asset.path)

    assets_by_id = {asset.id: asset for asset in catalog.assets}
    for asset in catalog.assets:
        if asset.control_plane or asset.target is None:
            continue
        if asset.kind == 'wrapper':
            for rule_id in config.selected_rules:
                source = assets_by_id[rule_id]
                wrapper = asset.target.as_posix().replace(
                    '{rule-name}', source.source.stem,
                )
                add(PurePosixPath(wrapper))
            continue
        if asset.kind == 'skill':
            _add_target_tree(root, asset.target, paths)
            continue
        if (
            asset.kind == 'blueprint'
            and asset.target.parts[:2] == ('.agents', 'skills')
        ):
            _add_target_tree(root, asset.target.parent, paths)
            continue
        if asset.kind == 'agent':
            source = source_root.joinpath(*asset.source.parts)
            if source.is_dir():
                for child in source.iterdir():
                    if child.is_file():
                        add(asset.target / child.relative_to(source).as_posix())
            continue
        add(config.rule_entry if asset.id == 'entry-agents' else asset.target)

    rules_root = root / '.agents' / 'rules'
    add(PurePosixPath('.agents/rules'))
    if (
        _target_link_boundary(root, PurePosixPath('.agents/rules')) is None
        and rules_root.exists()
        and rules_root.is_dir()
    ):
        for child in rules_root.iterdir():
            if _is_link_like(child) or (
                child.is_file() and child.suffix == '.md'
            ):
                add(PurePosixPath(child.relative_to(root).as_posix()))

    skills_root = root / '.agents' / 'skills'
    add(PurePosixPath('.agents/skills'), content=False)
    if (
        _target_link_boundary(root, PurePosixPath('.agents/skills')) is None
        and skills_root.exists()
        and skills_root.is_dir()
    ):
        for child in skills_root.iterdir():
            relative = PurePosixPath(child.relative_to(root).as_posix())
            if _is_link_like(child):
                add(relative, content=False)
                continue
            if child.is_dir() and (
                _is_link_like(child / 'SKILL.md') or (child / 'SKILL.md').is_file()
            ):
                add(relative, content=False)
                add(relative / 'SKILL.md', content=child.name.startswith('rule-'))

    for agent in config.agents:
        for source_path in agent.source_paths:
            add(source_path)
        if agent.codex is not None:
            add(PurePosixPath('.codex/agents') / f'{agent.id}.toml')
        if agent.cursor is not None:
            add(PurePosixPath('.cursor/agents') / f'{agent.id}.md')
        if agent.copilot is not None:
            add(PurePosixPath('.github/agents') / f'{agent.id}.agent.md')
        if agent.qoder is not None:
            add(PurePosixPath('.qoder/agents') / f'{agent.id}.md')
    # Use the inventory's exact source set so referenced Agents cannot drift unnoticed.
    for relative, content in discover_native_agents(root).evidence_paths.items():
        add(relative, content=content)
    for skill in config.external_skills:
        _add_target_tree(
            root,
            PurePosixPath('.agents/skills') / skill.name,
            paths,
        )
    native_mcp = {
        Harness.CODEX: PurePosixPath('.codex/config.toml'),
        Harness.CURSOR: PurePosixPath('.cursor/mcp.json'),
        Harness.COPILOT: PurePosixPath('.mcp.json'),
        Harness.QODER: PurePosixPath('.qoder/mcp.json'),
    }
    for server in config.mcp_servers:
        for harness in server.harnesses:
            add(native_mcp[harness])
    for setting in config.settings:
        add(setting.path)
    for relative in tuple(paths):
        for parent in relative.parents:
            if parent != PurePosixPath('.'):
                add(parent, content=False)
    return paths


def _target_fingerprint(
    root: Path,
    *,
    source_root: Path,
    catalog: Catalog,
    config: ProjectConfig,
    excluded_paths: frozenset[PurePosixPath] = frozenset(),
    baseline_paths: Mapping[PurePosixPath, bool] | None = None,
) -> str:
    """Fingerprint only target evidence consumed by the frozen setup request."""
    root = Path(root).absolute()
    paths = _target_evidence_paths(
        root,
        source_root=source_root,
        catalog=catalog,
        config=config,
    )
    for relative, include_content in (baseline_paths or {}).items():
        paths[relative] = paths.get(relative, False) or include_content
    digest = hashlib.sha256()
    digest.update(b'smartkit-setup-target\0v2\0')
    digest.update(config.rule_entry.as_posix().encode('utf-8') + b'\0')
    link_roots: list[PurePosixPath] = []
    for relative_path, include_content in sorted(
        paths.items(), key=lambda item: item[0].as_posix(),
    ):
        if relative_path in excluded_paths:
            continue
        if any(
            parent == relative_path or parent in relative_path.parents
            for parent in link_roots
        ):
            continue
        path = root if relative_path == PurePosixPath('.') else root.joinpath(
            *relative_path.parts
        )
        relative = relative_path.as_posix().encode('utf-8', 'surrogateescape')
        try:
            status = path.lstat()
        except FileNotFoundError:
            digest.update(
                b'M\0' + relative + b'\0' + b'0\0' + hashlib.sha256(b'').digest()
            )
            continue
        except OSError as error:
            raise SetupError('target changed while its setup fingerprint was captured') from error
        if _is_link_like(path):
            kind = b'L'
            link_roots.append(relative_path)
            try:
                content = os.fsencode(os.readlink(path))
            except OSError as error:
                raise SetupError(
                    'target contains a link-like entry that cannot be fingerprinted'
                ) from error
        elif stat.S_ISREG(status.st_mode):
            kind = b'F'
            content = b''
            if include_content:
                try:
                    content = path.read_bytes()
                except OSError as error:
                    raise SetupError(
                        'target changed while its setup fingerprint was captured'
                    ) from error
        elif stat.S_ISDIR(status.st_mode):
            kind, content = b'D', b''
        else:
            kind, content = b'O', b''
        digest.update(kind + b'\0' + relative + b'\0')
        digest.update(str(stat.S_IMODE(status.st_mode)).encode() + b'\0')
        digest.update(hashlib.sha256(content).digest())
    return digest.hexdigest()


def _postcondition_exclusions(root: Path, plan: Plan) -> frozenset[PurePosixPath]:
    excluded = {
        change.path
        for change in plan.changes
        if change.kind is not ChangeKind.UNCHANGED
    }
    for change in plan.changes:
        if change.kind is not ChangeKind.CREATE:
            continue
        for parent in change.path.parents:
            if parent == PurePosixPath('.'):
                continue
            if not root.joinpath(*parent.parts).exists():
                excluded.add(parent)
    return frozenset(excluded)


def _source_fingerprint(root: Path, catalog: Catalog) -> str:
    """Bind every setup-controlled source byte used after prepare."""
    root = Path(root).absolute()
    paths = {
        root / relative
        for relative in (
            'VERSION',
            '.codex-plugin/plugin.json',
            '.cursor-plugin/plugin.json',
            '.qoder-plugin/plugin.json',
            '.claude-plugin/plugin.json',
            'skills/registry.json',
            'setup-assets/catalog/assets.json',
            'setup-assets/catalog/harnesses.json',
            'setup-assets/catalog/project-config.schema.json',
            'setup-assets/catalog/migrations.json',
        )
    }
    paths.update(
        root / 'skills' / skill.path / 'SKILL.md'
        for skill in load_skill_registry(root).custom if skill.name.startswith('rule-')
    )
    for asset in catalog.assets:
        if asset.kind == 'blueprint':
            paths.update(root / relative for relative in blueprint_files(root, asset))
    sources = [root / asset.source.as_posix() for asset in catalog.assets if asset.kind != 'blueprint']
    sources.extend((
        root / 'runtime/project_state',
        root / 'skills/setup-project-agents',
        root / 'skills/write-rules-and-skills',
        root / 'skills/writing-for-agents',
        root / 'skills/maintain-project-config',
    ))
    for source in sources:
        if source.is_file():
            paths.add(source)
        elif source.is_dir():
            paths.update(
                path for path in source.rglob('*')
                if path.is_file()
                and '__pycache__' not in path.parts
                and path.suffix not in {'.pyc', '.pyo'}
            )
        else:
            raise SetupError(
                'setup source dependency is missing: '
                f'{source.relative_to(root).as_posix()}'
            )
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix().encode()
        try:
            content = path.read_bytes()
            mode = stat.S_IMODE(path.stat().st_mode)
        except OSError as error:
            raise SetupError('setup source changed while its fingerprint was captured') from error
        digest.update(relative + b'\0' + str(mode).encode() + b'\0')
        digest.update(hashlib.sha256(content).digest())
    return digest.hexdigest()


def _stable_target_observation(
    target: Path,
    *,
    source_root: Path,
    catalog: Catalog,
):
    """Bind parsed project intent to one stable setup-evidence fingerprint."""
    project = inspect_project(target, catalog=catalog)
    fingerprint = _target_fingerprint(
        project.root,
        source_root=source_root,
        catalog=catalog,
        config=project.config,
    )
    confirmed = inspect_project(target, catalog=catalog)
    confirmed_fingerprint = _target_fingerprint(
        confirmed.root,
        source_root=source_root,
        catalog=catalog,
        config=confirmed.config,
    )
    if project.config != confirmed.config or fingerprint != confirmed_fingerprint:
        raise SetupError('target changed during start; retry from current state')
    return confirmed, confirmed_fingerprint


def _emit_result(
    *,
    phase: str,
    source_commit: str | None,
    changed_paths: Sequence[str],
    harnesses: Sequence[str],
    external_skills: Sequence[str],
    external_sources: Sequence[Mapping[str, object]],
    preserved_paths: Sequence[str],
    setup_config_sha256: str,
) -> None:
    print(json.dumps({
        'phase': phase,
        'source_commit': source_commit,
        'changed_paths': sorted(changed_paths),
        'setup_config_sha256': setup_config_sha256,
        'harnesses': list(harnesses),
        'external_skills': sorted(external_skills),
        'external_sources': list(external_sources),
        'preserved_paths': sorted(preserved_paths),
    }, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            'Implementation CLI for setup bootstrap and workflow only. Direct public use of '
            'prepare or finish is unsupported; use python workflow.py.'
        ),
        allow_abbrev=False,
    )
    phases = parser.add_subparsers(dest='phase', required=True)
    for phase in ('prepare', 'writer-inputs', 'register', 'finish'):
        command = phases.add_parser(phase, allow_abbrev=False)
        command.add_argument('--target', type=Path, required=True)
        command.add_argument('--session', type=Path, required=True)
        command.add_argument('--source-root', type=Path, required=True)
        command.add_argument('--source-commit', required=True)
        command.add_argument('--no-bootstrap', action='store_true', required=True)
        command.add_argument('--completion-protocol',
                             help='Completion contract implemented by the calling public workflow.')
        if phase == 'register':
            command.add_argument('--request-id', required=True)
            command.add_argument('--output', action='append', required=True)
        elif phase == 'writer-inputs':
            command.add_argument('--plan', type=Path, required=True)
    return parser


def _prepare(args: argparse.Namespace, session: Path, source_commit: str | None) -> None:
    catalog = load_catalog(args.source_root)
    load_migrations(args.source_root)
    source_fingerprint = _source_fingerprint(args.source_root, catalog)
    project, target_fingerprint = _stable_target_observation(
        args.target,
        source_root=args.source_root,
        catalog=catalog,
    )
    config = project.config
    project_configuration.require_converged(project.root)
    discovery = discover_native_agents(project.root)
    if discovery.issues:
        raise SetupError('; '.join(discovery.issues))
    validate_project_rule_index(project.root, config.rule_entry)
    discover_project_skills(project.root, catalog)
    try:
        previous = load_ownership(project.root, catalog=catalog)
        verify_ownership(project.root, previous)
    except OwnershipError as error:
        raise SetupError(str(error)) from error
    previous_rules = frozenset(
        [asset.path for asset in (previous.assets if previous else ()) if asset.role == 'rule']
        + [output for contract in (previous.contracts if previous else ()) for output in contract.outputs]
    )
    discover_project_rules(project.root, catalog, previous_managed=previous_rules)
    generated = session / _GENERATED_NAME
    generated_rules = generated / '.agents' / 'rules'
    generated_skills = generated / '.agents' / 'skills'
    try:
        generated_rules.mkdir(parents=True, exist_ok=False)
        generated_skills.mkdir(parents=True, exist_ok=False)
    except OSError as error:
        raise SetupError('cannot create generated output directories') from error
    external_root = snapshot_external_skills(
        config.external_sources,
        session=session,
        existing_manifest=project.root / '.agents/smartkit.lock.json',
    )
    external_snapshot_sha256 = None
    if external_root is not None:
        metadata = external_root / 'sources.json'
        try:
            external_snapshot_sha256 = hashlib.sha256(metadata.read_bytes()).hexdigest()
        except OSError as error:
            raise SetupError('cannot bind external Skill source metadata') from error
    current = inspect_project(args.target, catalog=catalog)
    if config != current.config or target_fingerprint != _target_fingerprint(
        current.root,
        source_root=args.source_root,
        catalog=catalog,
        config=current.config,
    ):
        raise SetupError('target changed during start; retry from current state')
    if source_fingerprint != _source_fingerprint(args.source_root, catalog):
        raise SetupError('setup source changed during start; retry')
    _write_json(
        session / _REQUEST_NAME,
        _request(
            source_commit,
            config,
            catalog,
            target=project.root,
            source_root=Path(args.source_root).absolute(),
            source_fingerprint=source_fingerprint,
            external_snapshot_sha256=external_snapshot_sha256,
            target_fingerprint=target_fingerprint,
        ),
    )
    _write_json(generated / _GENERATION_MANIFEST, {'version': _GENERATION_VERSION, 'requests': []})


def _session_inputs(
    args: argparse.Namespace,
    session: Path,
    source_commit: str | None,
    *,
    verify_target_fingerprint: bool,
):
    catalog = load_catalog(args.source_root)
    project = inspect_project(args.target, catalog=catalog)
    request = _read_json(session / _REQUEST_NAME, 'session request')
    config = _request_config(
        request,
        source_commit,
        target=project.root,
        source_root=Path(args.source_root).absolute(),
        catalog=catalog,
    )
    if (
        verify_target_fingerprint
        and request['target_fingerprint'] != _target_fingerprint(
            project.root,
            source_root=args.source_root,
            catalog=catalog,
            config=config,
        )
    ):
        raise SetupError('target changed after start; cancel and restart from current state')
    if request['source_fingerprint'] != _source_fingerprint(args.source_root, catalog):
        raise SetupError('setup source changed after start; cancel and restart')
    if verify_target_fingerprint and request['configuration_fingerprint'] != project_configuration.require_converged(project.root):
        raise SetupError('project configuration source changed after start; cancel and restart')
    return catalog, project, request, config


def _register(args: argparse.Namespace, session: Path, source_commit: str | None) -> None:
    _, _, request, _ = _session_inputs(
        args, session, source_commit, verify_target_fingerprint=True,
    )
    root = session / _GENERATED_NAME
    if _is_link_like(root) or not root.is_dir():
        raise SetupError('generated output directory is missing or unsafe')
    manifest_path = root / _GENERATION_MANIFEST
    manifest = _read_json(manifest_path, 'generation manifest')
    _manifest_outputs(manifest, request['generation_requests'], complete=False)
    outputs: list[str] = []
    sealed: list[dict[str, str]] = []
    for value in args.output:
        supplied = Path(value)
        if supplied.is_absolute():
            try:
                supplied = supplied.relative_to(root)
            except ValueError as error:
                raise SetupError('registered output must be beneath generated directory') from error
        relative = safe_relative(supplied.as_posix(), 'registered output')
        if _target_link_boundary(root, relative) is not None or not (root / relative).is_file():
            raise SetupError('registered output must be a safe regular file')
        outputs.append(relative.as_posix())
        sealed.append({'path': relative.as_posix(), 'sha256': hashlib.sha256((root / relative).read_bytes()).hexdigest()})
    declaration = {'id': args.request_id, 'outputs': sealed}
    updated = {'version': _GENERATION_VERSION, 'requests': [*manifest['requests'], declaration]}
    _manifest_outputs(updated, request['generation_requests'], complete=False)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=session, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(updated, stream, indent=2)
            stream.write('\n')
        os.replace(temporary, manifest_path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    remaining = sorted(
        item['id'] for item in request['generation_requests']
        if item['id'] not in {entry['id'] for entry in updated['requests']}
    )
    print(json.dumps({
        'phase': 'register', 'request_id': args.request_id,
        'outputs': outputs, 'remaining_requests': remaining, 'ready': not remaining,
    }))


def _external_snapshot(session: Path, request: Mapping[str, object], config: ProjectConfig) -> Path:
    external_root = session / 'external-skills'
    expected_snapshot_digest = request['external_snapshot_sha256']
    if bool(config.external_sources) != (expected_snapshot_digest is not None):
        raise SetupError('session request external Skill snapshot binding is invalid')
    if expected_snapshot_digest is not None:
        try:
            actual_snapshot_digest = hashlib.sha256(
                confined_target(session, PurePosixPath('external-skills/sources.json')).read_bytes()
            ).hexdigest()
        except OSError as error:
            raise SetupError('external Skill source metadata is missing') from error
        if actual_snapshot_digest != expected_snapshot_digest:
            raise SetupError('external Skill source metadata changed after prepare')
    return external_root


def _writer_inputs(args: argparse.Namespace, session: Path, source_commit: str | None) -> None:
    """Copy mechanical writer inputs; the caller still qualifies the plan and each handoff."""
    catalog, project, request, config = _session_inputs(
        args, session, source_commit, verify_target_fingerprint=True,
    )
    _external_snapshot(session, request, config)
    generated = session / _GENERATED_NAME
    if _is_link_like(generated) or not generated.is_dir():
        raise SetupError('generated output directory is missing or unsafe')
    manifest = _read_json(generated / _GENERATION_MANIFEST, 'generation manifest')
    _manifest_outputs(manifest, request['generation_requests'], complete=False)
    if manifest['requests']:
        raise SetupError('writer inputs must be prepared before registration; cancel and restart for semantic corrections')
    plan_path = args.plan.absolute()
    plan_path = confined_target(Path(plan_path.anchor), PurePosixPath(*plan_path.parts[1:]))
    plan = plan_path.read_bytes()
    if not plan.decode('utf-8').strip():
        raise SetupError('common plan must be nonempty UTF-8')
    previous = load_ownership(project.root, catalog=catalog)
    contracts = {item.id: item for item in previous.contracts} if previous else {}
    content: dict[PurePosixPath, bytes] = {}
    blueprint_content: dict[PurePosixPath, bytes] = {}
    assets = {asset.id: asset for asset in catalog.assets}
    inputs: list[dict[str, object]] = []
    for index, item in enumerate(request['generation_requests']):
        primary = safe_relative(item['target'], 'writer target')
        paths: dict[PurePosixPath, bool] = {primary: True}
        old = contracts.get(item['id'])
        if old is not None:
            paths.update({path: True for path in old.outputs})
        for entry in (primary, old.target if old else primary):
            if entry.parent == PurePosixPath('.agents/rules') and entry.suffix == '.md':
                paths[entry.with_suffix(CHINESE_MIRROR_SUFFIX)] = True
            elif entry.name == 'SKILL.md':
                _add_target_tree(project.root, entry.parent, paths)
        existing: list[dict[str, object]] = []
        for relative in sorted(paths):
            path = confined_target(project.root, relative)
            if path.is_dir():
                continue
            if not path.exists():
                existing.append({'path': relative.as_posix(), 'missing': True})
                continue
            if not path.is_file():
                raise SetupError(f'writer input is not a regular file: {relative}')
            value = path.read_bytes()
            content[relative] = value
            existing.append({
                'path': relative.as_posix(), 'copy': f'existing/{relative.as_posix()}',
                'sha256': hashlib.sha256(value).hexdigest(),
            })
        asset = assets[item['id']]
        source_base = blueprint_root(asset)
        if source_base == asset.source:
            source_base = asset.source.parent
        # Catalog IDs are opaque; frozen request positions provide portable, unique names.
        copied_root = PurePosixPath('blueprints') / f'request-{index}'
        resources = []
        for relative in blueprint_files(args.source_root, asset):
            value = (args.source_root / relative).read_bytes()
            resource = relative.relative_to(source_base)
            copy = copied_root / resource
            blueprint_content[copy] = value
            resources.append({
                'path': resource.as_posix(), 'copy': copy.as_posix(),
                'sha256': hashlib.sha256(value).hexdigest(),
            })
        inputs.append({
            'request': dict(item),
            'blueprint': (copied_root / asset.source.relative_to(source_base)).as_posix(),
            'blueprint_root': copied_root.as_posix(), 'blueprint_files': resources,
            'candidate': str(session / _GENERATED_NAME / primary),
            'existing': existing,
        })
    writer = args.source_root / 'skills/write-rules-and-skills/SKILL.md'
    dependency = args.source_root / 'skills/writing-for-agents/SKILL.md'
    if not writer.is_file() or not dependency.is_file():
        raise SetupError('pinned public writer or its writing-for-agents dependency is missing')
    document = {
        'request': dict(request), 'request_path': str(session / _REQUEST_NAME),
        'request_sha256': hashlib.sha256((session / _REQUEST_NAME).read_bytes()).hexdigest(),
        'plan': 'common-plan.md', 'plan_sha256': hashlib.sha256(plan).hexdigest(),
        'writer': str(writer), 'writing_for_agents': str(dependency),
        'generated': str(session / _GENERATED_NAME), 'inputs': inputs,
        'evidence': [
            {'path': str(project.root / path), 'content_frozen': frozen}
            for path, frozen in sorted(_target_evidence_paths(
                project.root, source_root=args.source_root, catalog=catalog, config=config,
            ).items())
        ],
        'external_snapshot': str(session / 'external-skills/sources.json') if config.external_sources else None,
    }
    bundle = Path(tempfile.mkdtemp(prefix='writer-inputs-', dir=session))
    try:
        (bundle / 'common-plan.md').write_bytes(plan)
        for relative, value in content.items():
            destination = bundle / 'existing' / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(value)
        for relative, value in blueprint_content.items():
            destination = bundle / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(value)
        _write_json(bundle / 'inputs.json', document)
        _session_inputs(args, session, source_commit, verify_target_fingerprint=True)
        _external_snapshot(session, request, config)
    except BaseException as error:
        # This operation owns only the new private bundle; failed input preparation is unusable.
        try:
            shutil.rmtree(bundle)
        except OSError as cleanup_error:
            raise SetupError(f'{error}; cannot remove incomplete writer inputs {bundle}: {cleanup_error}') from error
        raise
    print(json.dumps({'phase': 'writer-inputs', 'bundle': str(bundle), 'inputs': str(bundle / 'inputs.json')}))


def _plan(
    args: argparse.Namespace,
    session: Path,
    source_commit: str | None,
    *,
    verify_target_fingerprint: bool,
):
    catalog, project, request, config = _session_inputs(
        args, session, source_commit, verify_target_fingerprint=verify_target_fingerprint,
    )
    external_root = _external_snapshot(session, request, config)
    if verify_target_fingerprint and request['generation_requests'] != generation_requests(
        args.source_root, project.root, catalog,
        load_ownership(project.root, catalog=catalog),
    ):
        raise SetupError('session generation requests do not match contract changes')
    generated, generated_outputs = _generated_outputs(
        session, request['generation_requests']
    )
    rendered = render_desired_state(
        args.source_root,
        project.root,
        catalog,
        config,
        generated,
        external_root if config.external_sources else None,
        generated_outputs=tuple(generated_outputs),
    )
    rendered_files = rendered.files_by_path
    for path, expected_digest in generated_outputs.items():
        content = rendered_files.get(path.as_posix())
        if content is None or hashlib.sha256(content).hexdigest() != expected_digest:
            raise SetupError(f'rendered output differs from registered bytes: {path}')
    validate_rendered_state(rendered)
    plan = build_plan(
        project.root,
        rendered.files,
        rendered.fields,
        delete_paths=rendered.delete_paths,
        replace_roots=rendered.replace_roots,
        protect_agent_references=True,
    )
    return plan, project.root, config, rendered


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return int(error.code)
    try:
        # The installed launcher owns cleanup and the final version write, even with a newer source.
        if args.completion_protocol != 'setup-version-codegraph-v1':
            raise SetupError(
                'setup source requires a launcher that records the successful setup version and verifies CodeGraph readiness; '
                'update the installed SmartKit plugin and start a fresh setup invocation'
            )
        session = _private_session(args.session)
        validate_source(args.source_root)
        source_commit = normalize_source_commit(args.source_commit)
        if args.phase == 'prepare':
            _prepare(args, session, source_commit)
            return 0
        if args.phase == 'register':
            _register(args, session, source_commit)
            return 0
        if args.phase == 'writer-inputs':
            _writer_inputs(args, session, source_commit)
            return 0
        plan, target, config, rendered = _plan(
            args,
            session,
            source_commit,
            verify_target_fingerprint=True,
        )
        result_context = {
            'harnesses': [item.value for item in _HARNESSES],
            'external_skills': [item.name for item in config.external_skills],
            'external_sources': rendered.external_sources,
            'preserved_paths': [item.as_posix() for item in rendered.preserved_paths],
        }
        changed_paths = [
            change.path.as_posix()
            for change in plan.changes
            if change.kind.value != 'unchanged'
        ]
        request = _read_json(session / _REQUEST_NAME, 'session request')
        catalog = load_catalog(args.source_root)
        if request['source_fingerprint'] != _source_fingerprint(
            args.source_root, catalog
        ):
            raise SetupError(
                'setup source changed during planning; cancel and restart'
            )
        if request['target_fingerprint'] != _target_fingerprint(
            target,
            source_root=args.source_root,
            catalog=catalog,
            config=config,
        ):
            raise SetupError(
                'target changed after planning; cancel and restart from current state'
            )
        postcondition_exclusions = _postcondition_exclusions(target, plan)
        protected_paths = _target_evidence_paths(
            target, source_root=args.source_root, catalog=catalog, config=config,
        )
        protected_target_fingerprint = _target_fingerprint(
            target,
            source_root=args.source_root,
            catalog=catalog,
            config=config,
            excluded_paths=postcondition_exclusions,
            baseline_paths=protected_paths,
        )

        def postcondition() -> None:
            project_configuration.require_converged(target)
            check_plan, _, _, _ = _plan(
                args,
                session,
                source_commit,
                verify_target_fingerprint=False,
            )
            drift = [
                change.path.as_posix()
                for change in check_plan.changes
                if change.kind.value != 'unchanged'
            ]
            if drift:
                raise SetupError(
                    'post-apply validation did not converge: ' + ', '.join(drift)
                )
            if protected_target_fingerprint != _target_fingerprint(
                target,
                source_root=args.source_root,
                catalog=catalog,
                config=config,
                excluded_paths=postcondition_exclusions,
                baseline_paths=protected_paths,
            ):
                raise SetupError('target changed during finish')
            project_configuration_cli.sync_git_exclusions(target, catalog, check_only=True)

        # Canonical generated inputs survive a later target failure for explicit recovery.
        _, generated_outputs = _generated_outputs(session, request['generation_requests'])
        rendered_files = rendered.files_by_path
        receipt = project_configuration.save_generated(
            target,
            {str(path): rendered_files[str(path)] for path in generated_outputs},
            [str(path) for path in rendered.delete_paths],
            protect_unselected=tuple(path for path in generated_outputs if is_project_mirror(path)),
            target_outputs={str(change.path): change.content for change in plan.changes
                            if change.content is not None},
        )
        if receipt is not None:
            receipt_plan = build_plan(target, [receipt])
            plan = replace(plan, changes=(*plan.changes, *receipt_plan.changes))
            changed_paths.extend(str(item.path) for item in receipt_plan.changes if item.kind.value != 'unchanged')
        apply_plan(target, plan, postcondition=postcondition)
        _emit_result(
            phase=args.phase,
            source_commit=source_commit,
            changed_paths=changed_paths,
            setup_config_sha256=hashlib.sha256((target / '.agents/config.json').read_bytes()).hexdigest(),
            **result_context,
        )
        return 0
    except (
        ContractError,
        DiscoveryError,
        ExternalSkillError,
        InvalidFetchedSource,
        OSError,
        PlanningError,
        ProjectError,
        RenderError,
        SetupError,
        TransactionError,
        ValueError,
    ) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
