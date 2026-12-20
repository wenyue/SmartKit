"""Discover versioned project migrations; never infer them from version inequality."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath

from .catalog import _SEMVER, load_catalog
from .models import ContractError
from .ownership import OWNERSHIP_PATH, _target, load_ownership_file
from .paths import confined_target, is_link_like


@dataclass(frozen=True)
class Migration:
    version: str
    guide: str
    script: str | None = None


class SetupStatus(Enum):
    UNINITIALIZED = 'uninitialized'
    BASELINE_REQUIRED = 'baseline-required'


@dataclass(frozen=True)
class SetupVersion:
    version: str


def setup_series(value: str) -> tuple[int, int]:
    """Compare project baselines by major and minor while validating the full record."""
    match = _SEMVER.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ContractError('setup version must be a semantic version')
    return int(match[1]), int(match[2])


def setup_baseline(plugin_version: str) -> str:
    major, minor = setup_series(plugin_version)
    return f'{major}.{minor}.0'


MIGRATION_DIRECTORY = PurePosixPath('skills/setup-project-agents/references/migrations')
_MIGRATION_FILE = re.compile(r'([0-9]+_[0-9]+_0)(\.md|\.zh-CN\.md|\.py)')


def load_migrations(source_root: Path) -> tuple[Migration, ...]:
    current = setup_series(load_catalog(source_root).plugin_version)
    directory = confined_target(source_root, MIGRATION_DIRECTORY)
    files: dict[str, set[str]] = {}
    try:
        for path in directory.iterdir():
            if path.name == '__pycache__':
                continue
            match = _MIGRATION_FILE.fullmatch(path.name)
            if not match or is_link_like(path) or not path.is_file():
                raise ContractError(f'invalid project migration file: {path}')
            stem, suffix = match.groups()
            files.setdefault(stem, set()).add(suffix)
    except OSError as error:
        raise ContractError(f'cannot read migration directory: {directory}') from error

    result = []
    for stem, suffixes in files.items():
        version = stem.replace('_', '.')
        if '.md' not in suffixes:
            raise ContractError(f'missing migration guide: {stem}.md')
        # master can contain the next guide before the release job advances VERSION.
        if setup_series(version) > current:
            continue
        try:
            (directory / (stem + '.md')).read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError) as error:
            raise ContractError(f'project migration guide is unavailable: {stem}.md') from error
        base = f'references/migrations/{stem}'
        result.append(Migration(version, base + '.md', base + '.py' if '.py' in suffixes else None))
    return tuple(sorted(result, key=lambda item: setup_series(item.version)))


def applicable_migrations(source_root: Path, setup_version: str | None) -> tuple[Migration, ...]:
    migrations = load_migrations(source_root)
    if setup_version is None:
        return migrations
    baseline = setup_series(setup_version)
    return tuple(item for item in migrations if setup_series(item.version) > baseline)


def project_setup_version(target_root: Path, source_root: Path) -> SetupStatus | SetupVersion:
    """Return initialization evidence and baseline; malformed evidence remains an error."""
    lock = confined_target(target_root, PurePosixPath('.agents/smartkit.lock.json'))
    if not lock.exists():
        return SetupStatus.UNINITIALIZED
    load_catalog(source_root)
    load_ownership_file(_target(target_root, OWNERSHIP_PATH))
    config = confined_target(target_root, PurePosixPath('.agents/config.json'))
    if not config.exists():
        return SetupStatus.BASELINE_REQUIRED
    try:
        document = json.loads(config.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ContractError(f'cannot read project setup version: {config}') from error
    if not isinstance(document, dict):
        raise ContractError('project config must contain an object')
    value = document.get('setupVersion')
    if value is not None:
        setup_series(value)
        return SetupVersion(value)
    return SetupStatus.BASELINE_REQUIRED
