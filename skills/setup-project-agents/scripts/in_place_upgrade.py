"""Upgrade an initialized project from the currently installed SmartKit sources."""
from __future__ import annotations

import hashlib
import json
import tempfile
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from agents_setup.agent_discovery import discover_native_agents
from agents_setup.external import snapshot_external_skills
from agents_setup.generation import generation_requests
from agents_setup.renderer import RenderedState, render_desired_state
from agents_setup.validation import validate_rendered_state
from project_config import project_configuration, project_configuration_cli
from project_config.models import ChangeKind, Plan, ProjectConfig
from project_config.ownership import load_ownership, verify_ownership
from project_config.planner import CODEX_CONFIG, build_plan
from project_config.project import inspect_project
from project_config.project_rules import validate_project_rule_index
from project_config.transaction import apply_plan
from project_state import config_backup
from project_state.catalog import load_catalog, safe_relative
from project_state.migrations import SetupVersion, applicable_migrations, project_setup_version, setup_baseline
from project_state.models import Catalog, Harness
from project_state.ownership import OWNERSHIP_PATH
from project_state.paths import confined_target, is_contract_output, is_project_mirror
from setup_project_agents import _source_fingerprint, _target_fingerprint


@dataclass(frozen=True)
class Upgrade:
    source: Path
    target: Path
    catalog: Catalog
    config: ProjectConfig
    outputs: tuple[PurePosixPath, ...]
    report: dict

    def plan(self, external_root: Path | None) -> tuple[RenderedState, Plan]:
        rendered = render_desired_state(
            self.source, self.target, self.catalog, self.config, None, external_root,
            generated_outputs=self.outputs,
        )
        validate_rendered_state(rendered)
        plan = build_plan(
            self.target, rendered.files, rendered.fields,
            delete_paths=rendered.delete_paths, replace_roots=rendered.replace_roots,
            agent_config=CODEX_CONFIG,
        )
        return rendered, plan


def _digest(document: object) -> str:
    return hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def _observe(target: Path, source: Path, requested: Sequence[str], *, preview: bool) -> Upgrade:
    source = source.absolute()
    catalog = load_catalog(source)
    project = inspect_project(target, catalog=catalog)
    target = project.root
    version = project_setup_version(target, source)
    if not isinstance(version, SetupVersion):
        raise ValueError('in-place upgrade requires an initialized project with a successful setup version')
    migrations = applicable_migrations(source, version.version)
    if not migrations:
        raise ValueError('no applicable migrations for this installed SmartKit version')
    previous = load_ownership(target, catalog=catalog)
    if previous is None:
        raise ValueError('missing project ownership record')
    verify_ownership(target, previous)
    validate_project_rule_index(target, project.config.rule_entry)
    discovery = discover_native_agents(target)
    if discovery.issues:
        raise ValueError('; '.join(discovery.issues))
    requests = generation_requests(source, target, catalog, previous)
    primary = {PurePosixPath(item['target']) for item in requests}
    required = primary | {PurePosixPath(item['mirror']) for item in requests}
    old_outputs = {path for item in previous.contracts for path in item.outputs}

    def owner(path: PurePosixPath) -> bool:
        return any(is_contract_output(entry, path) for entry in primary)

    outputs = {safe_relative(path, 'upgrade output') for path in requested}
    if requested:
        if set(requested) != {path.as_posix() for path in outputs}:
            raise ValueError('upgrade outputs must use normalized project-relative paths')
        if len(outputs) != len(requested) or not required.issubset(outputs) or not all(owner(path) for path in outputs):
            raise ValueError('upgrade outputs must list every blueprint entry and mirror, with only their own resources, once each')
    else:
        outputs = required | {path for path in old_outputs if owner(path)}
    for path in outputs:
        if any(parent in outputs for parent in path.parents):
            raise ValueError(f'upgrade output cannot also be a directory: {path}')
        candidate = confined_target(target, path)
        if candidate.exists() and not candidate.is_file():
            raise ValueError(f'upgrade output is not a regular file: {path}')
        if preview and path not in old_outputs and candidate.exists():
            raise ValueError(f'upgrade output collides with an unowned project file: {path}')

    # New output directories may appear during authoring. Confinement is rechecked on every read.
    excluded = frozenset(outputs | {parent for path in outputs for parent in path.parents})
    source_digest = _source_fingerprint(source, catalog)
    protected = _target_fingerprint(target, source_root=source, catalog=catalog,
                                    config=project.config, excluded_paths=excluded)
    binding = project_configuration.binding(target)
    if binding is None:
        raise ValueError('choose the project maintenance mode before upgrading')
    authoring_root = target
    backup_evidence = None
    if binding.mode == 'repository':
        project_configuration.require_converged(target)
        entry = project_configuration.entry_root(target)
        authoring_root = confined_target(entry, PurePosixPath('files'))
        manifest, contents = config_backup.read_backup(entry)
        backup_evidence = {
            'entry': str(entry), 'directories': manifest['directories'],
            'files': sorted(path for path in manifest['files'] if PurePosixPath(path) not in outputs),
            'contents': {path: hashlib.sha256(data).hexdigest() for path, data in contents.items()
                         if PurePosixPath(path) not in outputs},
        }
        for path in outputs:
            candidate = confined_target(authoring_root, path)
            # The target lock does not grant authoring authority over an unselected backup mirror.
            unselected_mirror = is_project_mirror(path) and path.as_posix() not in contents
            if preview and (path not in old_outputs or unselected_mirror) and candidate.exists():
                raise ValueError(f'upgrade output collides with an unowned backup file: {path}')
    paths = tuple(sorted(outputs))
    report = {
        'phase': 'upgrade', 'target': str(target), 'authoring_root': str(authoring_root),
        'source_root': str(source), 'source_mode': 'installed', 'source_fingerprint': source_digest,
        'previous_setup_version': version.version, 'target_setup_version': setup_baseline(catalog.plugin_version),
        'outputs': [str(path) for path in paths],
        'retired_outputs': sorted(str(path) for path in old_outputs - outputs),
        'generation_requests': requests,
        'migrations': [{'version': m.version, 'guide': m.guide} for m in migrations],
        'harnesses': [item.value for item in Harness],
    }
    report['fingerprint'] = _digest([report, protected, backup_evidence])
    return Upgrade(source, target, catalog, project.config, paths, report)


def preview_upgrade(target: Path, source_root: Path, outputs: Sequence[str]) -> dict:
    """Identify the approved authoring paths before the caller starts editing."""
    return _observe(target, source_root, outputs, preview=True).report


def _changed(plan: Plan) -> list[str]:
    return [str(item.path) for item in plan.changes if item.kind is not ChangeKind.UNCHANGED]


def finish_upgrade(target: Path, source_root: Path, outputs: Sequence[str], fingerprint: str,
                   verify_codegraph: Callable[[Path], Mapping],
                   prepare_version: Callable[[Path, str, str], project_configuration.ConfigurationUpdate]) -> dict:
    """Validate the live outputs, converge managed configuration, then advance the version."""
    upgrade = _observe(target, source_root, outputs, preview=False)
    if upgrade.report['fingerprint'] != fingerprint:
        raise ValueError('upgrade preview fingerprint changed; review the current project before finishing')
    target = upgrade.target
    project_configuration_cli.sync_git_exclusions(target, upgrade.catalog, check_only=True)
    codegraph = verify_codegraph(target)
    with ExitStack() as resources:
        external_root = None
        if upgrade.config.external_sources:
            # Only acquisition of independently declared external Skills needs a disposable checkout.
            download = Path(resources.enter_context(tempfile.TemporaryDirectory(prefix='smartkit-external-')))
            external_root = snapshot_external_skills(upgrade.config.external_sources, session=download,
                                                     existing_manifest=target / OWNERSHIP_PATH)
        rendered, plan = upgrade.plan(external_root)
        rendered_files = rendered.files_by_path
        authored = {str(path): rendered_files[str(path)] for path in upgrade.outputs}

        def check_outputs() -> None:
            for path in upgrade.outputs:
                if confined_target(target, path).read_bytes() != authored[str(path)]:
                    raise ValueError(f'authored output changed during finish: {path}')

        check_outputs()
        if _observe(target, source_root, outputs, preview=False).report['fingerprint'] != fingerprint:
            raise ValueError('upgrade inputs changed during planning')
        receipt = project_configuration.save_generated(
            target, authored, [str(path) for path in rendered.delete_paths],
            target_outputs={str(c.path): c.content for c in plan.changes if c.content is not None},
        )
        if receipt is not None:
            plan = replace(plan, changes=(*plan.changes, *build_plan(target, [receipt]).changes))

        def verify() -> None:
            check_outputs()
            project_configuration.require_converged(target)
            _, check_plan = upgrade.plan(external_root)
            drift = _changed(check_plan)
            if drift:
                raise ValueError('upgrade did not converge: ' + ', '.join(drift))
            project_configuration_cli.sync_git_exclusions(target, upgrade.catalog, check_only=True)

        apply_plan(target, plan, postcondition=verify)
    tracked = project_configuration_cli.sync_git_exclusions(target, upgrade.catalog)
    config_bytes = rendered_files['.agents/config.json']
    version = upgrade.report['target_setup_version']
    updated = prepare_version(target, version, hashlib.sha256(config_bytes).hexdigest()).apply()
    return {
        **upgrade.report, 'check': 'clean', 'setup_version': version, 'codegraph': codegraph,
        'changed_paths': sorted(set(_changed(plan)) | set(updated)),
        'tracked_personal_paths': tracked, 'external_sources': list(rendered.external_sources),
        'preserved_paths': [str(path) for path in rendered.preserved_paths],
    }
