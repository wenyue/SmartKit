from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Mapping

from project_state.catalog import load_catalog
from project_state.models import ContractError, Catalog
from project_state.ownership import OwnershipError
from project_state.paths import is_link_like as _is_link_like, ProjectError, confined_target, is_project_mirror
from project_state.skill_metadata import RuleMetadataError

from .catalog import parse_rule_entry
from .discovery import DiscoveryError, discover_project_rules
from .markdown import live_headings, live_text
from .models import ChangeKind, DesiredFile, Plan, ProjectConfig, ProjectRuleSpec
from .ownership import load_ownership
from .planner import PlanningError, _read_current, build_plan
from .rule_metadata import reject_conditional_rule
from .transaction import TransactionError, apply_plan


ENTRY_PATH = PurePosixPath('AGENTS.md')
CONFIG_PATH = PurePosixPath('.agents/config.json')
PROJECT_RULES_TITLE = 'Project rules'
_RULE_PATH = re.compile(r'\.agents/rules/([^`|/\r\n]+\.md)(?=[`)\s]|$)')
_INDEX_REFERENCE = re.compile(r'`[^`\r\n]+\.md`')


class ProjectRuleSyncError(ValueError):
    """Raised when the narrow project Rule index cannot converge safely."""


@dataclass(frozen=True)
class ProjectRuleSyncResult:
    check: str
    changed_paths: tuple[str, ...]


def render_rule_index(source_root: Path, required: list[str]) -> str:
    """Render the unconditional Rule path list when it has entries."""
    required = [reference for reference in required
                if (path := _row_path(reference)) is None or not is_project_mirror(path)]
    if not required:
        return ''
    template = (
        source_root / 'setup-assets/templates/entry-files/required-rules.md'
    ).read_text(encoding='utf-8')
    items = (f'- {reference}' for reference in _sort_references(required))
    return template.replace('{{rule_items}}', '\n'.join(items)).strip()


def validate_project_rule_index(
    target_root: Path, entry_path: PurePosixPath = ENTRY_PATH,
) -> None:
    """Refuse legacy conditional or ambiguous declarations before target effects."""
    _index_references(_read_entry(target_root, entry_path))


def render_project_rule_index(
    source_root: Path,
    target_root: Path,
    catalog: Catalog,
    config: ProjectConfig,
    project_rules: tuple[ProjectRuleSpec, ...],
) -> str:
    validate_project_rule_index(target_root, config.rule_entry)
    required = []
    for asset in catalog.assets:
        if (
            asset.kind in {'rule', 'blueprint'}
            and asset.target is not None
            and asset.target.parts[:2] == ('.agents', 'rules')
            and (asset.kind != 'rule' or asset.id in config.selected_rules)
        ):
            required.append(f'`{asset.target}`')
    required.extend(f'`{rule.path}`' for rule in project_rules)
    return render_rule_index(source_root, required)


def project_rules_section_bounds(content: str) -> tuple[int, int] | None:
    headings = live_headings(content)
    matches = [
        index
        for index, item in enumerate(headings)
        if item.level == 2 and item.title == PROJECT_RULES_TITLE
    ]
    if len(matches) > 1:
        raise ProjectRuleSyncError(
            'project AGENTS.md has duplicate ## Project rules sections'
        )
    if not matches:
        return None
    match = matches[0]
    start = headings[match].start
    end = next(
        (item.start for item in headings[match + 1:] if item.level <= 2),
        len(content),
    )
    if end < len(content):
        # The next section's managed-block opener belongs with its heading, not our Rule list.
        marker = re.search(r'(?m)^[ \t]*<!-- [A-Za-z0-9_-]+:START -->[ \t]*\r?\n(?:[ \t]*\r?\n)*\Z',
                           content[start:end])
        if marker and live_text(content)[start + marker.start():end].lstrip().startswith('<!--'):
            end = start + marker.start()
    return start, end


def _read_entry(
    target_root: Path, entry_path: PurePosixPath = ENTRY_PATH,
) -> bytes | None:
    try:
        entry = confined_target(target_root, entry_path)
    except ProjectError as error:
        raise ProjectRuleSyncError(str(error)) from error
    if not entry.exists():
        return None
    if _is_link_like(entry) or not entry.is_file():
        raise ProjectRuleSyncError(f'project {entry_path} is unsafe')
    try:
        content = entry.read_bytes()
        content.decode('utf-8')
    except (OSError, UnicodeDecodeError) as error:
        raise ProjectRuleSyncError(
            f'project {entry_path} is not readable UTF-8'
        ) from error
    return content


def _replace_project_rules_section(current: bytes | None, block: bytes) -> bytes:
    try:
        rendered = block.decode('utf-8')
    except UnicodeDecodeError as error:
        raise ProjectRuleSyncError(
            'entry AGENTS template is not valid UTF-8'
        ) from error
    rendered_bounds = project_rules_section_bounds(rendered)
    if (
        rendered_bounds is None
        or rendered[:rendered_bounds[0]].strip()
        or rendered[rendered_bounds[1]:].strip()
    ):
        raise ProjectRuleSyncError(
            'entry AGENTS template must contain only one Project rules section'
        )
    body = rendered.rstrip('\r\n')
    if current is None:
        return body.encode() + b'\n'
    content = current.decode('utf-8')
    bounds = project_rules_section_bounds(content)
    if bounds is None:
        if not content or content.endswith(('\n\n', '\r\n\r\n')):
            separator = ''
        elif content.endswith(('\n', '\r')):
            separator = '\n'
        else:
            separator = '\n\n'
        return (content + separator + body + '\n').encode()
    start, end = bounds
    suffix = content[end:]
    separator = '\n\n' if suffix else '\n'
    return (content[:start] + body + separator + suffix).encode()


def render_entry_agents(
    target_root: Path, block: bytes, entry_path: PurePosixPath = ENTRY_PATH,
) -> bytes:
    """Replace only the owned Project rules section in the selected safe entry."""
    return _replace_project_rules_section(_read_entry(target_root, entry_path), block)


def _managed_rule_paths(
    target_root: Path,
    catalog: Catalog,
) -> frozenset[PurePosixPath]:
    paths = {
        asset.target
        for asset in catalog.assets
        if asset.target is not None
        and asset.target.parts[:2] == ('.agents', 'rules')
    }
    ownership = load_ownership(target_root, catalog=catalog)
    if ownership is not None:
        paths.update(
            asset.path
            for asset in ownership.assets
            if asset.role == 'rule'
        )
        paths.update(
            output
            for contract in ownership.contracts
            for output in contract.outputs
            if output.parts[:2] == ('.agents', 'rules')
        )
    return frozenset(paths)


def _row_path(row: str) -> PurePosixPath | None:
    match = _RULE_PATH.search(row)
    if match is None:
        return None
    return PurePosixPath('.agents/rules') / match.group(1)


def _table_cells(line: str) -> list[str] | None:
    """Split unescaped Markdown pipes, with either outer delimiter optional."""
    cells = []
    start = 0
    backslashes = 0
    for index, character in enumerate(line):
        if character == '|' and backslashes % 2 == 0:
            cells.append(line[start:index].strip())
            start = index + 1
        backslashes = backslashes + 1 if character == '\\' else 0
    if not cells:
        return None
    cells.append(line[start:].strip())
    if not cells[0]:
        cells.pop(0)
    if cells and not cells[-1]:
        cells.pop()
    return cells


def _index_references(current: bytes | None) -> list[str]:
    if current is None:
        return []
    content = current.decode('utf-8')
    bounds = project_rules_section_bounds(content)
    if bounds is None:
        return []
    section = live_text(content[bounds[0]:bounds[1]])
    references = []
    in_table = False
    table_columns: int | None = None
    for line in section.splitlines():
        cells = _table_cells(line)
        if cells is None or line.startswith(('    ', '\t')):
            in_table = False
            table_columns = None
            item = re.fullmatch(r' {0,3}[-*+]\s+(.+?)\s*', line)
            if item is not None:
                reference = item.group(1)
                if _INDEX_REFERENCE.fullmatch(reference):
                    references.append(reference)
                elif '.agents/rules/' in reference:
                    raise ProjectRuleSyncError(
                        f'ambiguous Rule list item in AGENTS.md: {line.strip()}'
                    )
            continue
        header = len(cells) >= 2 and cells[0] == 'Rule'
        separator = bool(cells) and all(re.fullmatch(r':?-+:?', cell) for cell in cells)
        if not (in_table or header or separator or line.lstrip().startswith('|') or '.agents/rules/' in line):
            continue
        in_table = True
        if header and len(cells) == 2:
            table_columns = 2
            continue
        if (header and len(cells) == 3) or (not separator and len(cells) == 3):
            raise ProjectRuleSyncError(
                f'legacy conditional project Rule declaration in AGENTS.md: {line.strip()}; '
                'separately authorize source authoring into a rule-led Skill before setup'
            )
        if separator:
            if table_columns is not None and len(cells) != table_columns:
                raise ProjectRuleSyncError(f'ambiguous Rule table columns in AGENTS.md: {line.strip()}')
            table_columns = len(cells)
            continue
        if len(cells) != 2 or (table_columns is not None and len(cells) != table_columns):
            raise ProjectRuleSyncError(f'ambiguous Rule table in AGENTS.md: {line.strip()}')
        if '.agents/rules/' in line and _row_path(line) is None:
            raise ProjectRuleSyncError(f'ambiguous Rule path in AGENTS.md: {line.strip()}')
        references.append(cells[0])
    if references and any(re.search(r'\b(?:on[- ]demand|conditional)\b', heading.title, re.IGNORECASE)
                    for heading in live_headings(section)):
        raise ProjectRuleSyncError(
            'legacy conditional project Rule declaration in AGENTS.md; '
            'separately authorize source authoring into a rule-led Skill before setup'
        )
    return references


def _preserved_references(
    current: bytes | None,
    managed: frozenset[PurePosixPath],
) -> list[str]:
    required = []
    for reference in _index_references(current):
        path = _row_path(reference)
        if path is None or path in managed:
            required.append(reference)
    return required


def _sort_references(references: list[str]) -> list[str]:
    def key(reference: str) -> tuple[bool, str]:
        path = _row_path(reference)
        return path is None, reference if path is None else path.as_posix()

    return sorted(references, key=key)


def _changed_paths(plan: Plan) -> tuple[str, ...]:
    return tuple(
        change.path.as_posix()
        for change in plan.changes
        if change.kind is not ChangeKind.UNCHANGED
    )


def _plan_project_rule_sync(
    source_root: Path, target_root: Path, *,
    rule_updates: Mapping[PurePosixPath, bytes | None] | None = None,
) -> Plan:
    """Plan the owned Rule index, optionally against a proposed Rule-file transaction."""
    source = Path(source_root).resolve()
    target = Path(target_root).absolute()
    catalog = load_catalog(source)
    config_content, config_expected = _read_current(target, CONFIG_PATH)
    try:
        document = {} if config_content is None else json.loads(config_content.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProjectRuleSyncError('project config is not readable UTF-8 JSON') from error
    if not isinstance(document, dict):
        raise ProjectRuleSyncError('project config must be an object')
    entry_path = parse_rule_entry(document.get('ruleEntry', 'AGENTS.md'))
    managed = _managed_rule_paths(target, catalog)
    project_rules = discover_project_rules(
        target,
        catalog,
        previous_managed=managed,
    )
    current = _read_entry(target, entry_path)
    required = _preserved_references(current, managed)
    indexed = {_row_path(reference) for reference in required}
    for relative in sorted(managed, key=lambda path: path.as_posix()):
        if relative in indexed or relative.parent != PurePosixPath('.agents/rules') or relative.suffix != '.md':
            continue
        path = confined_target(target, relative)
        if not path.is_file():
            continue
        required.append(f'`{relative}`')
    project_paths = {rule.path for rule in project_rules}
    for path, content in (rule_updates or {}).items():
        if path.parent != PurePosixPath('.agents/rules') or path.suffix != '.md' or path in managed:
            raise ProjectRuleSyncError('unsupported projected Rule path')
        if content is None:
            project_paths.discard(path)
        elif not is_project_mirror(path):
            reject_conditional_rule(content.decode('utf-8'), path.as_posix())
            project_paths.add(path)
    required.extend(f'`{path}`' for path in sorted(project_paths))
    template = (
        source / 'setup-assets/templates/entry-files/AGENTS.md'
    ).read_text(encoding='utf-8')
    index = render_rule_index(source, required)
    block = template.replace('{{project_rule_index}}', index).encode()
    desired = _replace_project_rules_section(current, block)
    plan = build_plan(target, (DesiredFile(entry_path, desired),))
    change = plan.changes[0]
    observed = None if change.expected is None else change.expected.content
    if observed != current:
        raise PlanningError(f'project {entry_path} changed while its Rule index was planned')
    if (config_content, config_expected) != _read_current(target, CONFIG_PATH):
        raise PlanningError('project config changed while its Rule index was planned')
    return Plan(plan.changes, ((CONFIG_PATH, config_expected),))


def synchronize_project_rules(
    source_root: Path,
    target_root: Path,
    *,
    check_only: bool,
    verify_synchronized: Callable[[], None] | None = None,
) -> ProjectRuleSyncResult:
    """Check or atomically converge only a repository's project Rule index."""
    source = Path(source_root).resolve()
    target = Path(target_root).absolute()
    try:
        plan = _plan_project_rule_sync(source, target)
        changed_paths = _changed_paths(plan)
        if not check_only and changed_paths:
            def postcondition() -> None:
                remaining = _changed_paths(_plan_project_rule_sync(source, target))
                if remaining:
                    raise ProjectRuleSyncError(
                        'project Rule index did not converge: ' + ', '.join(remaining)
                    )
                if verify_synchronized is not None:
                    verify_synchronized()

            apply_plan(target, plan, postcondition=postcondition)
        return ProjectRuleSyncResult(
            'drift' if check_only and changed_paths else 'clean',
            changed_paths,
        )
    except (
        ContractError,
        DiscoveryError,
        OSError,
        OwnershipError,
        PlanningError,
        ProjectError,
        RuleMetadataError,
        TransactionError,
    ) as error:
        raise ProjectRuleSyncError(str(error)) from error
