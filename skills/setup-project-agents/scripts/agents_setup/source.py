"""Validate the installed SmartKit resources used by Setup."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path, PurePosixPath
from typing import Mapping

from project_state.catalog import load_catalog
from project_state.paths import is_link_like as _is_link_like
from project_state.models import AssetSpec, Catalog, ContractError
from project_state.skill_metadata import RuleMetadataError, read_policy, validate_rule_skill
from .generation import blueprint_root


_CONTROL_PLANE_SKILL_ID = 'smartkit/setup-project-agents'
_CONTROL_PLANE_ENTRYPOINT = PurePosixPath('scripts/setup_project_agents.py')
_RUNTIME_VENDORED_FILES = tuple(
    PurePosixPath('runtime/project_state/_vendor') / relative
    for relative in (
        '__init__.py',
        'tomli/LICENSE',
        'tomli/__init__.py',
        'tomli/_parser.py',
        'tomli/_re.py',
        'tomli/_types.py',
    )
)
_PROJECT_STATE_FILES = tuple(
    PurePosixPath('runtime/project_state') / name
    for name in (
        '__init__.py', 'catalog.py', 'config_backup.py', 'migrations.py', 'models.py', 'ownership.py',
        'paths.py', 'skill_metadata.py', 'skill_registry.py', 'sources.py', 'structured.py',
        'worktree_configuration.py',
    )
)
_MANIFESTS = (
    PurePosixPath('.codex-plugin/plugin.json'),
    PurePosixPath('.cursor-plugin/plugin.json'),
    PurePosixPath('.claude-plugin/plugin.json'),
    PurePosixPath('.qoder-plugin/plugin.json'),
)
_SOURCE_CONTRACT_FILES = (
    *_PROJECT_STATE_FILES,
    PurePosixPath('VERSION'),
    PurePosixPath('skills/registry.json'),
    PurePosixPath('setup-assets/catalog/assets.json'),
    PurePosixPath('setup-assets/catalog/harnesses.json'),
    PurePosixPath('setup-assets/catalog/project-config.schema.json'),
    PurePosixPath('skills/maintain-project-config/SKILL.md'),
    PurePosixPath('skills/maintain-project-config/scripts/maintain.py'),
    PurePosixPath('skills/maintain-project-config/scripts/project_config/__init__.py'),
    PurePosixPath('skills/maintain-project-config/scripts/project_config/project_configuration.py'),
    PurePosixPath('skills/maintain-project-config/scripts/project_config/project_configuration_cli.py'),
    PurePosixPath('skills/maintain-project-config/scripts/project_config/repository.py'),
)
_AUTHORING_DEPENDENCY_TREES = (
    PurePosixPath('runtime/project_state'),
    PurePosixPath('skills/setup-project-agents'),
    PurePosixPath('skills/write-rules-and-skills'),
    PurePosixPath('skills/writing-for-agents'),
    PurePosixPath('skills/maintain-project-config'),
)
_ROOT_FIELDS = frozenset({'skills', 'rules', 'agents'})


class InvalidSource(ValueError):
    """The installed plugin does not meet the Setup source contract."""


def _safe_root(value: Path, label: str) -> Path:
    root = Path(value).absolute()
    current = Path(root.anchor)
    for part in root.parts[1:]:
        current /= part
        if _is_link_like(current):
            raise InvalidSource(f'{label} contains a symlink: {current}')
    if not root.is_dir():
        raise InvalidSource(f'{label} is not a directory: {root}')
    return root


def _safe_required(root: Path, relative: PurePosixPath, *, directory: bool = False) -> Path:
    current = root
    for part in relative.parts:
        current /= part
        if _is_link_like(current):
            raise InvalidSource(f'source path contains a symlink: {current}')
    if directory:
        if not current.is_dir():
            raise InvalidSource(f'source directory is missing: {relative.as_posix()}')
    elif not current.is_file():
        raise InvalidSource(f'source file is missing: {relative.as_posix()}')
    return current


def _validate_source_tree(root: Path, relative: PurePosixPath) -> Path:
    tree = _safe_required(root, relative, directory=True)

    def failed(error: OSError) -> None:
        raise InvalidSource(
            f'cannot inspect source directory: {relative.as_posix()}'
        ) from error

    for directory, directories, files in os.walk(
        tree, followlinks=False, onerror=failed,
    ):
        parent = Path(directory)
        for name in directories:
            candidate = parent / name
            try:
                status = candidate.lstat()
            except OSError as error:
                failed(error)
            if _is_link_like(candidate) or not stat.S_ISDIR(status.st_mode):
                raise InvalidSource(f'source path is unsafe: {candidate}')
        for name in files:
            candidate = parent / name
            try:
                status = candidate.lstat()
            except OSError as error:
                failed(error)
            if _is_link_like(candidate) or not stat.S_ISREG(status.st_mode):
                raise InvalidSource(f'source path is unsafe: {candidate}')
    return tree


def _load_manifest(path: Path, version: str, expected_roots: Mapping[str, str]) -> None:
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as error:
        raise InvalidSource(f'invalid native manifest: {path}') from error
    if not isinstance(document, Mapping):
        raise InvalidSource(f'invalid native manifest: {path}')
    if document.get('name') != 'smartkit' or document.get('version') != version:
        raise InvalidSource(f'native manifest identity/version mismatch: {path}')
    for field, expected in expected_roots.items():
        if document.get(field) != expected:
            raise InvalidSource(f'native manifest root mismatch: {path}:{field}')
    if any(field in document for field in _ROOT_FIELDS - set(expected_roots)):
        raise InvalidSource(f'native manifest has unsupported root: {path}')


def _validate_catalog_sources(root: Path, catalog_assets: tuple[AssetSpec, ...]) -> None:
    for asset in catalog_assets:
        relative = asset.source
        if asset.kind == 'blueprint':
            scope = blueprint_root(asset)
            if scope != relative:
                _validate_source_tree(root, scope)
            current = _safe_required(root, relative)
        elif asset.kind in {'agent', 'skill'}:
            try:
                current = _validate_source_tree(root, relative)
            except InvalidSource as error:
                if asset.kind == 'agent' and 'source directory is missing' in str(error):
                    raise InvalidSource(
                        f'Plugin Agent source is not a directory: {relative.as_posix()}'
                    ) from error
                raise
        else:
            current = _safe_required(root, relative)
        if asset.kind == 'skill' and current.name.startswith('rule-'):
            try:
                validate_rule_skill(read_policy(current / 'SKILL.md'), current.name, str(current))
            except RuleMetadataError as error:
                raise InvalidSource(str(error)) from error
        if asset.kind == 'agent':
            children = tuple(current.iterdir())
            if not children or any(
                _is_link_like(child)
                or not child.is_file()
                or child.suffix != '.toml'
                for child in children
            ):
                raise InvalidSource(
                    f'Plugin Agent source must contain only direct TOML adapters: '
                    f'{relative.as_posix()}'
                )


def _control_plane_source(catalog: Catalog) -> PurePosixPath:
    control_plane = [
        asset
        for asset in catalog.assets
        if asset.control_plane and asset.skill_id == _CONTROL_PLANE_SKILL_ID
    ]
    if len(control_plane) != 1:
        raise InvalidSource('source catalog must declare one setup control plane')
    return control_plane[0].source


def validate_source(source_root: Path) -> Path:
    """Validate the loaded plugin before freezing or using a setup request."""
    root = _safe_root(source_root, 'source root')
    for relative in _SOURCE_CONTRACT_FILES:
        _safe_required(root, relative)
    # A linked checkout uses a regular gitfile. Setup never reads its destination.
    git = root / '.git'
    if _is_link_like(git) or (git.exists() and not (git.is_dir() or git.is_file())):
        raise InvalidSource(f'source path is unsafe: {git}')

    try:
        catalog = load_catalog(root)
    except ContractError as error:
        raise InvalidSource(f'invalid source catalog: {error}') from error
    if catalog.plugin_id != 'smartkit':
        raise InvalidSource('source catalog identity mismatch')
    for relative in _MANIFESTS:
        _load_manifest(_safe_required(root, relative), catalog.plugin_version, {'skills': './skills/'})
    _validate_catalog_sources(root, catalog.assets)
    for relative in _AUTHORING_DEPENDENCY_TREES:
        _validate_source_tree(root, relative)
    control_plane_source = _control_plane_source(catalog)
    _safe_required(root, control_plane_source / _CONTROL_PLANE_ENTRYPOINT)
    for relative in _RUNTIME_VENDORED_FILES:
        _safe_required(root, relative)
    return root
