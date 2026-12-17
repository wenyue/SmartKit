from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath
from typing import Mapping, Literal

from project_state.models import Harness


class OperatingSystem(str, Enum):
    WINDOWS = 'windows'
    LINUX = 'linux'


class McpTransport(str, Enum):
    STDIO = 'stdio'
    HTTP = 'http'


@dataclass(frozen=True)
class McpOverride:
    harnesses: tuple[Harness, ...] | None = None
    operating_systems: tuple[OperatingSystem, ...] | None = None
    command: str | None = None
    args: tuple[str, ...] | None = None
    cwd: str | None = None
    env: tuple[str, ...] | None = None
    url: str | None = None


@dataclass(frozen=True)
class McpReadiness:
    harnesses: tuple[Harness, ...] | None = None
    operating_systems: tuple[OperatingSystem, ...] | None = None
    checks: tuple[Mapping[str, object], ...] | None = None


@dataclass(frozen=True)
class McpServerSpec:
    id: str
    transport: McpTransport
    harnesses: tuple[Harness, ...]
    command: str | None = None
    args: tuple[str, ...] = ()
    cwd: str | None = None
    env: tuple[str, ...] = ()
    url: str | None = None
    overrides: tuple[McpOverride, ...] = ()
    readiness: McpReadiness | None = None


@dataclass(frozen=True)
class CodexAgentConfig:
    sandbox_mode: str
    model: str | None = None
    model_reasoning_effort: str | None = None


@dataclass(frozen=True)
class CursorAgentConfig:
    readonly: bool
    model: str | None = None


@dataclass(frozen=True)
class CopilotAgentConfig:
    disable_model_invocation: bool
    model: str | None = None


@dataclass(frozen=True)
class QoderAgentConfig:
    model: str | None = None


@dataclass(frozen=True)
class NativeAgentConfig:
    native_source: PurePosixPath


@dataclass(frozen=True)
class ProjectAgentSpec:
    id: str
    source: PurePosixPath | None
    description: str
    codex: CodexAgentConfig | NativeAgentConfig | None = None
    cursor: CursorAgentConfig | NativeAgentConfig | None = None
    copilot: CopilotAgentConfig | NativeAgentConfig | None = None
    qoder: QoderAgentConfig | NativeAgentConfig | None = None

    @property
    def source_paths(self) -> tuple[PurePosixPath, ...]:
        return (
            *((self.source,) if self.source is not None else ()),
            *(host.native_source for host in (self.codex, self.cursor, self.copilot, self.qoder)
              if isinstance(host, NativeAgentConfig)),
        )


@dataclass(frozen=True)
class MaintenanceConfig:
    mode: Literal['local', 'local-only', 'repository']
    repository: str | None = None
    branch: str | None = None
    entry: str | None = None
    entry_directory: str | None = None


@dataclass(frozen=True)
class ProjectConfig:
    selected_rules: tuple[str, ...]
    selected_skills: tuple[str, ...]
    external_sources: tuple[ExternalSourceSpec, ...] = ()
    mcp_servers: tuple[McpServerSpec, ...] = ()
    agents: tuple[ProjectAgentSpec, ...] = ()
    maintenance: MaintenanceConfig | None = None
    settings: tuple[DesiredField, ...] = ()
    rule_entry: PurePosixPath = PurePosixPath('AGENTS.md')

    @property
    def external_skills(self) -> tuple[ExternalSkillSpec, ...]:
        return tuple(skill for source in self.external_sources for skill in source.skills)


@dataclass(frozen=True)
class ExternalSkillSpec:
    id: str
    name: str
    path: PurePosixPath


@dataclass(frozen=True)
class ExternalSourceSpec:
    id: str
    url: str
    ref: str | None
    skills: tuple[ExternalSkillSpec, ...]


@dataclass(frozen=True)
class ProjectRuleSpec:
    path: PurePosixPath


@dataclass(frozen=True)
class ProjectSkillSpec:
    name: str
    path: PurePosixPath


class ChangeKind(str, Enum):
    CREATE = 'create'
    UPDATE = 'update'
    DELETE = 'delete'
    DELETE_DIRECTORY = 'delete-directory'
    UNCHANGED = 'unchanged'


@dataclass(frozen=True)
class ExpectedEntry:
    content: bytes | None
    mode: int
    identity: tuple[int, int]


@dataclass(frozen=True)
class DesiredFile:
    path: PurePosixPath
    content: bytes


@dataclass(frozen=True)
class DesiredField:
    path: PurePosixPath
    key: str
    value: object
    format: str


@dataclass(frozen=True)
class Change:
    kind: ChangeKind
    path: PurePosixPath
    content: bytes | None
    expected: ExpectedEntry | None = None


@dataclass(frozen=True)
class Plan:
    changes: tuple[Change, ...]
    read_guards: tuple[tuple[PurePosixPath, ExpectedEntry | None], ...] = ()
