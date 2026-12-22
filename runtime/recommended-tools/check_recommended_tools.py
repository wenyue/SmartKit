#!/usr/bin/env python
"""Check harness recommendations and user configuration."""

from __future__ import annotations

import argparse
import glob
import hashlib
import http.client
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hook_language import chinese, text
from readiness_messages import translated


_DEFAULT_VERSION_PATTERN = r'(\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.-]+)?)'
# Codex's feature list plus startup warnings can exceed 16 KiB.
_MAX_COMMAND_OUTPUT = 65_536
_MAX_CONFIG_RPC_OUTPUT = 1_048_576
_LOCK_STALE_SECONDS = 300
_SMARTKIT_VERSION_URL = 'https://raw.githubusercontent.com/wenyue/SmartKit/HEAD/VERSION'
_SMARTKIT_VERSION_TIMEOUT_SECONDS = 10
_SMARTKIT_UPDATE_GUIDANCE = {
    'codex': (
        'Run `codex plugin marketplace upgrade wenyue`, update smartkit@wenyue in the '
        'Codex Plugins interface, then start a new session.'
    ),
    'copilot': 'Run `copilot plugin update smartkit@wenyue`, then start a new session.',
    'cursor': (
        'Update the SmartKit plugin (for the local clone: '
        '`git -C ~/.cursor/plugins/local/smartkit pull`), then reload the Cursor window.'
    ),
    'qoder': 'Update smartkit@wenyue through Qoder plugin management, then start a new session.',
}
_SMARTKIT_UPDATE_GUIDANCE_ZH = {
    'codex': ('请运行 `codex plugin marketplace upgrade wenyue`，在 Codex 插件界面更新 '
              'smartkit@wenyue，然后新建会话。'),
    'copilot': '请运行 `copilot plugin update smartkit@wenyue`，然后新建会话。',
    'cursor': ('请更新 SmartKit 插件。若使用本地克隆，请运行 '
               '`git -C ~/.cursor/plugins/local/smartkit pull`。更新后重新加载 Cursor 窗口。'),
    'qoder': '请在 Qoder 插件管理中更新 smartkit@wenyue，然后新建会话。',
}
_RUNTIME_PROBES = {
    'node': (('node', '--version'), _DEFAULT_VERSION_PATTERN),
}
_MCP_CHECK_FIELDS = {
    'command-exists': frozenset({'kind', 'command'}),
    'runtime-version': frozenset({'kind', 'runtime', 'minimum'}),
    'workspace-path': frozenset({'kind', 'path', 'executable'}),
    'environment-variable': frozenset({'kind', 'name'}),
}


class PolicyError(RuntimeError):
    """Raised when a tool policy cannot be evaluated safely."""


class DetectorError(PolicyError):
    """Raised when a detector exists but cannot complete."""


class VersionUnreadable(PolicyError):
    """Raised when a detector responds without a usable version."""


@dataclass(frozen=True)
class Finding:
    code: str
    tool: str
    message: str
    guidance: str
    target_kind: str | None = None
    target_id: str | None = None
    action: str | None = None
    automatic_configuration: bool = False
    message_zh: str = ''
    guidance_zh: str = ''


@dataclass(frozen=True)
class HookResult:
    ran: bool
    findings: tuple[Finding, ...] = ()
    internal_error: bool = False
    notices: tuple[str, ...] = ()
    configuration_context: str = ''

    @property
    def requires_user_prompt(self) -> bool:
        return any(finding.code.startswith('project-config-') for finding in self.findings) or (not self.internal_error and any(
            not finding.automatic_configuration
            and finding.code not in {'detector-error', 'local-web-autostart-state', 'local-web-autostart-unsupported'}
            for finding in self.findings
        ))

    @property
    def requires_automatic_configuration(self) -> bool:
        return not self.internal_error and any(finding.automatic_configuration for finding in self.findings)


def parse_version(value: str) -> tuple[int, ...]:
    match = re.search(r'\d+(?:\.\d+)+', value)
    if match is None:
        raise ValueError('version contains no ordered numeric components')
    return tuple(int(part) for part in match.group(0).split('.'))


def is_strictly_greater(installed: str, target: str) -> bool:
    installed_parts = parse_version(installed)
    target_parts = parse_version(target)
    width = max(len(installed_parts), len(target_parts))
    return installed_parts + (0,) * (width - len(installed_parts)) > target_parts + (0,) * (
        width - len(target_parts)
    )


def _json_path(value: Any, dotted_path: str) -> Any:
    current = value
    for part in dotted_path.split('.'):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _expand(value: str) -> str:
    return value.format(home=str(Path.home()))


def _parse_json_command_output(output: str) -> Any:
    decoder = json.JSONDecoder()
    for match in re.finditer(r'(?m)^[ \t]*(?=[{\[])', output):
        try:
            value, _ = decoder.raw_decode(output, match.end())
        except json.JSONDecodeError:
            continue
        return value
    raise VersionUnreadable('JSON command output is invalid')


def _run_command(command: list[str], timeout: float) -> str | None:
    expanded = [_expand(argument) for argument in command]
    resolved = shutil.which(expanded[0])
    if resolved is not None:
        expanded[0] = resolved
    try:
        process = subprocess.Popen(
            expanded,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    except (FileNotFoundError, PermissionError):
        return None
    except OSError as error:
        raise DetectorError('detector command failed to start') from error
    if process.stdout is None:
        process.kill()
        raise DetectorError('detector command output is unavailable')

    captured = bytearray()
    overflow = threading.Event()

    def read_output() -> None:
        while True:
            chunk = process.stdout.read(4096)
            if not chunk:
                return
            remaining = _MAX_COMMAND_OUTPUT - len(captured)
            if remaining > 0:
                captured.extend(chunk[:remaining])
            if len(chunk) > remaining:
                overflow.set()
                process.kill()
                return

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    try:
        try:
            returncode = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            process.kill()
            process.wait()
            reader.join(timeout=1)
            raise DetectorError('detector command timed out') from error
        reader.join(timeout=1)
        if reader.is_alive():
            process.kill()
            process.wait()
            raise DetectorError('detector output reader did not finish')
        if overflow.is_set():
            raise DetectorError('detector command output exceeded the limit')
        if returncode != 0:
            raise DetectorError('detector command returned a failure status')
        return captured.decode('utf-8', errors='replace')
    finally:
        process.stdout.close()


def load_user_shell_path() -> None:
    """Use the user's initialized PATH for checks launched outside their terminal."""
    shell = os.environ.get('SHELL')
    if os.name != 'posix' or not shell:
        return
    # Version managers often initialize only in interactive shell startup files.
    output = _run_command(
        [shell, '-ilc', 'printf \'\\000SMARTKIT_PATH\\000%s\\000\' "$PATH"'],
        5,
    )
    if output is None:
        raise DetectorError('user shell is unavailable')
    _, marker, remainder = output.rpartition('\0SMARTKIT_PATH\0')
    path, terminator, _ = remainder.partition('\0')
    if not marker or not terminator or not path:
        raise DetectorError('user shell PATH is unavailable')
    os.environ['PATH'] = path


def _read_manifest_version(pattern: str, json_path: str) -> str | None:
    candidates = sorted(glob.glob(_expand(pattern)), reverse=True)
    unreadable = False
    for candidate in candidates:
        try:
            parsed = json.loads(Path(candidate).read_text(encoding='utf-8'))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            unreadable = True
            continue
        value = _json_path(parsed, json_path)
        if isinstance(value, (str, int, float)):
            return str(value)
        unreadable = True
    if unreadable:
        raise VersionUnreadable('manifest contains no usable version')
    return None


def run_detector(
    detector: dict[str, Any], *, project_root: Path | None = None,
    codex_config: dict[str, Any] | None = None,
) -> str | None:
    if not isinstance(detector, dict):
        raise PolicyError('detector must be an object')
    kind = detector.get('kind')
    if kind == 'codex-multi-agent':
        if codex_config is None:
            codex_config = _codex_user_config()
        _, enabled = codex_multi_agent_setting({'config': codex_config}, project_root=project_root)
        return str(enabled).lower()
    if kind == 'fixed':
        value = detector.get('value')
        return value if isinstance(value, str) and value else None
    if kind == 'json-manifest-glob':
        pattern = detector.get('glob')
        json_path = detector.get('json_path')
        if not isinstance(pattern, str) or not isinstance(json_path, str):
            raise PolicyError('manifest detector requires glob and json_path')
        return _read_manifest_version(pattern, json_path)
    if kind in {'command-regex', 'json-command', 'json-command-item'}:
        command = detector.get('command')
        if (
            not isinstance(command, list)
            or not command
            or not all(isinstance(argument, str) and argument for argument in command)
        ):
            raise PolicyError('command detector requires a non-empty command array')
        timeout = detector.get('timeout_seconds', 5)
        if not isinstance(timeout, (int, float)) or timeout <= 0 or timeout > 30:
            raise PolicyError('command detector timeout must be between 0 and 30 seconds')
        output = _run_command(command, float(timeout))
        if output is None:
            return None
        if kind in {'json-command', 'json-command-item'}:
            parsed_output = _parse_json_command_output(output)
        if kind == 'json-command':
            json_path = detector.get('json_path')
            if not isinstance(json_path, str):
                raise PolicyError('JSON command detector requires json_path')
            value = _json_path(parsed_output, json_path)
            if not isinstance(value, (str, int, float)):
                raise VersionUnreadable('JSON command output contains no usable version')
            return str(value)
        if kind == 'json-command-item':
            fields = ('items_path', 'match_path', 'match_value', 'value_path')
            if any(
                not isinstance(detector.get(field), str) or not detector[field]
                for field in fields
            ):
                raise PolicyError(
                    'JSON command item detector requires items_path, match_path, '
                    'match_value, and value_path'
                )
            items = _json_path(parsed_output, detector['items_path'])
            if not isinstance(items, list):
                raise VersionUnreadable('JSON command output contains no usable item list')
            fallback_glob = detector.get('fallback_manifest_glob')
            fallback_json_path = detector.get('fallback_manifest_json_path')
            if (fallback_glob is None) != (fallback_json_path is None) or (
                fallback_glob is not None
                and (
                    not isinstance(fallback_glob, str)
                    or not fallback_glob
                    or not isinstance(fallback_json_path, str)
                    or not fallback_json_path
                )
            ):
                raise PolicyError(
                    'JSON command item manifest fallback requires glob and json path'
                )
            matched = False
            for item in items:
                if _json_path(item, detector['match_path']) != detector['match_value']:
                    continue
                matched = True
                value = _json_path(item, detector['value_path'])
                if isinstance(value, (str, int, float)):
                    rendered = str(value)
                    try:
                        parse_version(rendered)
                        return rendered
                    except ValueError:
                        pass
                if fallback_glob is not None:
                    fallback = _read_manifest_version(fallback_glob, fallback_json_path)
                    if fallback is not None:
                        return fallback
            if matched:
                raise VersionUnreadable('matching JSON command item contains no usable version')
            return None
        pattern = detector.get('pattern', _DEFAULT_VERSION_PATTERN)
        if not isinstance(pattern, str):
            raise PolicyError('command detector pattern must be a string')
        match = re.search(pattern, output)
        if match is None:
            raise VersionUnreadable('command output contains no usable version')
        return match.group(1)
    raise PolicyError('unsupported detector kind')


def _validate_tool(tool: Any) -> dict[str, Any]:
    if not isinstance(tool, dict):
        raise PolicyError('each tool must be an object')
    for field in ('id', 'name', 'target_version', 'install', 'upgrade'):
        if not isinstance(tool.get(field), str) or not tool[field]:
            raise PolicyError(f'tool field {field} must be a non-empty string')
    if tool.get('comparison') != '>':
        raise PolicyError('tool comparison must be >')
    detectors = tool.get('detectors')
    if not isinstance(detectors, list) or not detectors:
        raise PolicyError('tool detectors must be a non-empty array')
    parse_version(tool['target_version'])
    return tool


def _validate_required_value(requirement: Any) -> dict[str, Any]:
    if not isinstance(requirement, dict):
        raise PolicyError('each required value must be an object')
    for field in ('id', 'name', 'expected', 'guidance'):
        if not isinstance(requirement.get(field), str) or not requirement[field]:
            raise PolicyError(f'required value field {field} must be a non-empty string')
    detectors = requirement.get('detectors')
    if not isinstance(detectors, list) or not detectors:
        raise PolicyError('required value detectors must be a non-empty array')
    if 'automatic_configuration' in requirement and type(requirement['automatic_configuration']) is not bool:
        raise PolicyError('automatic_configuration must be a boolean')
    maintenance = requirement.get('maintenance')
    if maintenance is not None:
        validated_maintenance = _validate_maintenance(maintenance)
        if validated_maintenance['kind'] != 'config-write':
            raise PolicyError('required value maintenance kind is invalid')
    return requirement


def _check_required_values(
    policy: dict[str, Any], *, project_root: Path | None = None,
    codex_config: dict[str, Any] | None = None,
) -> list[Finding]:
    requirements = policy.get('required_values', [])
    if not isinstance(requirements, list):
        raise PolicyError('policy required_values must be an array')
    findings: list[Finding] = []
    for raw_requirement in requirements:
        requirement = _validate_required_value(raw_requirement)
        actual = None
        for detector in requirement['detectors']:
            try:
                actual = run_detector(detector, project_root=project_root, codex_config=codex_config)
            except (PolicyError, re.error):
                continue
            if actual is not None:
                break
        if actual is None:
            findings.append(
                Finding(
                    'detector-error',
                    requirement['name'],
                    'could not determine the configured value',
                    'Check the configuration and retry.',
                )
            )
            continue
        if actual != requirement['expected']:
            findings.append(
                Finding(
                    'required-value-mismatch',
                    requirement['name'],
                    f'is {actual}; it must be {requirement["expected"]} for this project',
                    requirement['guidance'],
                    'setting' if requirement.get('maintenance') else None,
                    requirement['id'] if requirement.get('maintenance') else None,
                    'configure' if requirement.get('maintenance') else None,
                    message_zh=f'当前值为 {actual}，项目要求为 {requirement["expected"]}',
                    automatic_configuration=(
                        policy.get('harness') == 'codex'
                        and bool(requirement.get('maintenance'))
                        and requirement.get('automatic_configuration', True)
                    ),
                )
            )
    return findings


def _validate_maintenance(maintenance: Any) -> dict[str, Any]:
    if not isinstance(maintenance, dict):
        raise PolicyError('setting maintenance is invalid')
    kind = maintenance.get('kind')
    if kind == 'config-write':
        if set(maintenance) != {'kind', 'write_key_path', 'write_value'}:
            raise PolicyError('configuration maintenance is invalid')
        if (
            not isinstance(maintenance['write_key_path'], str)
            or not maintenance['write_key_path']
            or maintenance['write_value'] is None
        ):
            raise PolicyError('configuration maintenance is invalid')
        return maintenance
    raise PolicyError('setting maintenance kind is invalid')


def _validate_config_requirement(requirement: Any) -> dict[str, Any]:
    if not isinstance(requirement, dict):
        raise PolicyError('each configuration requirement must be an object')
    expected_fields = {
        'id',
        'name',
        'minimum_total_threads',
        'primary_threads',
        'read_key_paths',
        'maintenance',
        'guidance',
    }
    if set(requirement) != expected_fields:
        raise PolicyError('configuration requirement fields are invalid')
    for field in (
        'id',
        'name',
        'guidance',
    ):
        if not isinstance(requirement[field], str) or not requirement[field]:
            raise PolicyError(
                f'configuration requirement field {field} must be a non-empty string'
            )
    minimum = requirement['minimum_total_threads']
    primary = requirement['primary_threads']
    if (
        type(minimum) is not int
        or type(primary) is not int
        or minimum <= primary
        or primary < 1
    ):
        raise PolicyError('configuration requirement thread counts are invalid')
    key_paths = requirement['read_key_paths']
    maintenance = _validate_maintenance(requirement['maintenance'])
    if (
        not isinstance(key_paths, list)
        or not key_paths
        or not all(isinstance(path, str) and path for path in key_paths)
        or len(key_paths) != len(set(key_paths))
        or maintenance['kind'] != 'config-write'
        or maintenance['write_key_path'] not in key_paths
        or type(maintenance['write_value']) is not int
        or maintenance['write_value'] != minimum - primary
    ):
        raise PolicyError('configuration requirement key paths are invalid')
    return requirement


class _CodexConfigRpcClient:
    def __init__(self, cwd: Path, timeout: float = 4) -> None:
        executable = shutil.which('codex')
        if executable is None:
            raise DetectorError('Codex configuration RPC is unavailable')
        try:
            self._process = subprocess.Popen(
                [executable, 'app-server'],
                cwd=cwd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except (FileNotFoundError, PermissionError, OSError) as error:
            raise DetectorError('Codex configuration RPC failed to start') from error
        if self._process.stdin is None or self._process.stdout is None:
            self.close()
            raise DetectorError('Codex configuration RPC pipes are unavailable')
        self._timeout = timeout
        self._next_id = 1
        self._output_size = 0
        self._overflow = threading.Event()
        self._lines: queue.Queue[bytes | None] = queue.Queue()
        self._reader = threading.Thread(target=self._read_output, daemon=True)
        self._reader.start()
        try:
            self._send({
                'method': 'initialize',
                'id': 0,
                'params': {
                    'clientInfo': {
                        'name': 'smartkit_hook',
                        'title': 'SmartKit Hook',
                        'version': '1',
                    }
                },
            })
            self._wait_for_response(0)
            self._send({'method': 'initialized', 'params': {}})
        except Exception:
            self.close()
            raise

    def _read_output(self) -> None:
        process = self._process
        output = process.stdout
        if output is None:
            self._lines.put(None)
            return
        try:
            while True:
                line = output.readline()
                if not line:
                    return
                self._output_size += len(line)
                if self._output_size > _MAX_CONFIG_RPC_OUTPUT:
                    self._overflow.set()
                    process.kill()
                    return
                self._lines.put(line)
        finally:
            self._lines.put(None)

    def _send(self, message: dict[str, Any]) -> None:
        if self._process.stdin is None:
            raise DetectorError('Codex configuration RPC input is unavailable')
        payload = (json.dumps(message, separators=(',', ':')) + '\n').encode('utf-8')
        try:
            self._process.stdin.write(payload)
            self._process.stdin.flush()
        except (BrokenPipeError, OSError) as error:
            raise DetectorError('Codex configuration RPC input failed') from error

    def _wait_for_response(self, request_id: int) -> dict[str, Any]:
        deadline = time.monotonic() + self._timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise DetectorError('Codex configuration RPC timed out')
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty as error:
                raise DetectorError('Codex configuration RPC timed out') from error
            if line is None:
                if self._overflow.is_set():
                    raise DetectorError(
                        'Codex configuration RPC output exceeded the limit'
                    )
                raise DetectorError('Codex configuration RPC ended unexpectedly')
            try:
                message = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(message, dict) or message.get('id') != request_id:
                continue
            if 'error' in message:
                raise DetectorError('Codex configuration RPC returned an error')
            result = message.get('result')
            if not isinstance(result, dict):
                raise DetectorError(
                    'Codex configuration RPC returned an invalid result'
                )
            return result

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request_id = self._next_id
        self._next_id += 1
        self._send({'method': method, 'id': request_id, 'params': params})
        return self._wait_for_response(request_id)

    def close(self) -> None:
        process = getattr(self, '_process', None)
        if process is None:
            return
        if process.stdin is not None:
            try:
                process.stdin.close()
            except OSError:
                pass
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if process.stdout is not None:
            process.stdout.close()
        reader = getattr(self, '_reader', None)
        if reader is not None:
            reader.join(timeout=1)
        self._process = None

    def __enter__(self) -> '_CodexConfigRpcClient':
        return self

    def __exit__(self, *_error: object) -> None:
        self.close()


def codex_multi_agent_setting(
    response: dict[str, Any], *, project_root: Path | None = None,
) -> tuple[str, bool]:
    """Resolve the setting from the supplied configuration and CLI capability."""
    config = response.get('config')
    if not isinstance(config, dict):
        raise DetectorError('Codex effective configuration is unavailable')
    features = config.get('features')
    if features is not None and not isinstance(features, dict):
        raise DetectorError('Codex feature configuration is invalid')
    v2 = features.get('multi_agent_v2') if isinstance(features, dict) else None
    if v2 is not None and type(v2) is not bool:
        raise DetectorError('Codex multi_agent_v2 is invalid')
    agents = config.get('agents')
    if agents is not None and not isinstance(agents, dict):
        raise DetectorError('Codex agent configuration is invalid')
    if isinstance(agents, dict) and 'enabled' in agents:
        enabled = agents['enabled']
        if enabled is not None and type(enabled) is not bool:
            raise DetectorError('Codex agents.enabled is invalid')
        return 'agents.enabled', v2 is True or enabled is not False

    if v2 is True:
        return 'agents.enabled', True

    # An absent agents table is also valid on modern Codex. Its deprecated V1
    # flag identifies the new default without guessing a version boundary.
    feature = run_detector({
        'kind': 'command-regex',
        'command': ['codex', '-C', str(resolve_project_root(project_root)), 'features', 'list'],
        'pattern': r'(?m)^multi_agent\s+((?:stable|deprecated)\s+(?:true|false))\s*$',
    })
    if feature is None:
        raise DetectorError('Codex multi-agent capability is unavailable')
    stage, enabled = feature.split()
    if stage == 'deprecated':
        return 'agents.enabled', True
    return 'features.multi_agent', enabled == 'true'


def _effective_spawned_threads(
    response: dict[str, Any],
    key_paths: list[str],
) -> int | None:
    config = response.get('config')
    if not isinstance(config, dict):
        raise DetectorError('Codex effective configuration is unavailable')
    for key_path in key_paths:
        value = _json_path(config, key_path)
        if value is None:
            continue
        if type(value) is not int or value < 1:
            raise DetectorError('Codex parallel-agent configuration is invalid')
        return value
    return None


def _codex_user_config() -> dict[str, Any]:
    # Starting a second app-server for a read can require writable SQLite state.
    # Only the maintenance runner needs the layered RPC snapshot before a write.
    runtime = str(Path(__file__).resolve().parents[1])
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from project_state.structured import tomllib

    path = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'config.toml'
    try:
        config = tomllib.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise DetectorError('could not read the user config.toml') from error
    except (UnicodeError, tomllib.TOMLDecodeError) as error:
        raise DetectorError('invalid TOML in the user config.toml') from error
    if not isinstance(config.get('agents', {}), dict):
        raise DetectorError('invalid agents table in the user config.toml')
    return config


def _config_requirements(policy: dict[str, Any]) -> list[dict[str, Any]]:
    raw_requirements = policy.get('config_requirements', [])
    if not isinstance(raw_requirements, list):
        raise PolicyError('policy config_requirements must be an array')
    return [_validate_config_requirement(item) for item in raw_requirements]


def check_config_requirements(
    policy: dict[str, Any], project_root: Path,
) -> list[Finding]:
    requirements = _config_requirements(policy)
    if policy.get('harness') != 'codex' or not (requirements or policy.get('required_values')):
        return _check_required_values(policy, project_root=project_root)

    try:
        config = _codex_user_config()
    except DetectorError as error:
        return [Finding('detector-error', 'Codex agent settings', str(error),
                        'Check the user configuration and retry.')]
    findings = _check_required_values(policy, project_root=project_root, codex_config=config)
    for requirement in requirements:
        try:
            spawned = _effective_spawned_threads({'config': config}, requirement['read_key_paths'])
        except DetectorError as error:
            findings.append(Finding('detector-error', requirement['name'], str(error),
                                    'Check the agent limit in the user config.toml.'))
            continue
        target = requirement['minimum_total_threads'] - requirement['primary_threads']
        if spawned is None:
            findings.append(Finding(
                'config-default', requirement['name'], 'no user limit set',
                'Codex chooses the default unless another configuration layer overrides it.',
            ))
        elif spawned < target:
            findings.append(Finding(
                'required-value-mismatch', requirement['name'],
                f'user config.toml sets a limit of {spawned} subagents; this project needs at least {target}',
                requirement['guidance'], 'setting', requirement['id'], 'configure',
                message_zh=f'用户的 config.toml 最多允许 {spawned} 个子 Agent，项目至少需要 {target} 个',
            ))
    return findings


def check_policy(
    policy: dict[str, Any], *, project_root: Path | None = None,
) -> list[Finding]:
    tools = policy.get('tools')
    if not isinstance(policy.get('harness'), str) or not isinstance(tools, list):
        raise PolicyError('policy requires harness and tools')
    findings: list[Finding] = []
    for raw_tool in tools:
        tool = _validate_tool(raw_tool)
        installed = None
        detector_failed = False
        version_unreadable = False
        for detector in tool['detectors']:
            try:
                installed = run_detector(detector)
            except VersionUnreadable:
                version_unreadable = True
                continue
            except (PolicyError, re.error):
                detector_failed = True
                continue
            if installed is not None:
                break
        if installed is None:
            if version_unreadable:
                findings.append(
                    Finding(
                        'version-unreadable',
                        tool['name'],
                        'has an unreadable installed version',
                        tool['upgrade'],
                        'tool',
                        tool['id'],
                        'upgrade',
                    )
                )
            else:
                code = 'detector-error' if detector_failed else 'tool-missing'
                message = (
                    'version detection failed'
                    if detector_failed
                    else 'is not installed for this harness'
                )
                findings.append(Finding(
                    code,
                    tool['name'],
                    message,
                    tool['install'],
                    'tool' if code == 'tool-missing' else None,
                    tool['id'] if code == 'tool-missing' else None,
                    'install' if code == 'tool-missing' else None,
                ))
            continue
        try:
            greater = is_strictly_greater(installed, tool['target_version'])
        except ValueError:
            findings.append(
                Finding(
                    'version-unreadable',
                    tool['name'],
                    'has an unreadable installed version',
                    tool['upgrade'],
                    'tool',
                    tool['id'],
                    'upgrade',
                )
            )
            continue
        if not greater:
            installed_parts = parse_version(installed)
            target_parts = parse_version(tool['target_version'])
            width = max(len(installed_parts), len(target_parts))
            normalized_installed = installed_parts + (0,) * (width - len(installed_parts))
            normalized_target = target_parts + (0,) * (width - len(target_parts))
            relation = (
                'equals the target version'
                if normalized_installed == normalized_target
                else 'is older than the target version'
            )
            findings.append(
                Finding(
                    'version-not-greater',
                    tool['name'],
                    f'{relation}; it must be newer than {tool["target_version"]}',
                    tool['upgrade'],
                    'tool',
                    tool['id'],
                    'upgrade',
                    message_zh=f'已安装 {installed}，需高于 {tool["target_version"]}',
                )
            )
    if 'required_values' in policy or 'config_requirements' in policy:
        findings.extend(check_config_requirements(policy, resolve_project_root(project_root)))
    return findings


def default_mcp_registry_path() -> Path:
    runtime_root = Path(__file__).resolve().parents[1]
    for ancestor in runtime_root.parents:
        candidate = ancestor / 'mcp' / 'registry.json'
        if candidate.is_file():
            return candidate
    raise PolicyError('plugin MCP registry is unavailable')


def resolve_project_root(cwd: Path | None = None) -> Path:
    current = (cwd or Path.cwd()).resolve()
    candidates = (current, *current.parents)
    for candidate in candidates:
        if (candidate / '.agents' / 'config.json').is_file():
            return candidate
    for candidate in candidates:
        if (candidate / '.git').exists():
            return candidate
    return current


def _load_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PolicyError(f'unable to load {label}') from error
    if not isinstance(value, dict):
        raise PolicyError(f'{label} must contain an object')
    return value


def _mcp_servers_from_registry(path: Path, harness: str) -> list[dict[str, Any]]:
    if harness not in {'codex', 'cursor', 'copilot', 'qoder'}:
        raise PolicyError('MCP harness is invalid')
    document = _load_json_object(path, 'plugin MCP registry')
    if set(document) != {'servers'} or not isinstance(document.get('servers'), list):
        raise PolicyError('plugin MCP registry is invalid')
    servers: list[dict[str, Any]] = []
    for raw_server in document['servers']:
        if not isinstance(raw_server, dict):
            raise PolicyError('plugin MCP registry is invalid')
        harnesses = raw_server.get('harnesses')
        if (
            not isinstance(harnesses, list)
            or not harnesses
            or not all(isinstance(item, str) for item in harnesses)
            or len(harnesses) != len(set(harnesses))
            or set(harnesses) - {'codex', 'cursor', 'copilot', 'qoder'}
        ):
            raise PolicyError('plugin MCP registry is invalid')
        if harness in harnesses:
            checks = _effective_readiness_checks(
                raw_server,
                raw_server,
                harness=harness,
                enabled_harnesses=harnesses,
                label='plugin MCP registry',
            )
            if checks is not None:
                servers.append({
                    'id': raw_server.get('id'),
                    'readiness': {'checks': checks},
                })
    return servers


def _current_operating_system() -> str:
    if sys.platform == 'win32':
        return 'windows'
    if sys.platform.startswith('linux'):
        return 'linux'
    raise PolicyError(f'MCP operating system is unsupported: {sys.platform}')


def _inferred_readiness_checks(effective: dict[str, Any]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    command = effective.get('command')
    if isinstance(command, str):
        if '/' in command or '\\' in command:
            workspace_prefix = '${workspaceFolder}/'
            path = (
                command[len(workspace_prefix):]
                if command.startswith(workspace_prefix)
                else command
            )
            checks.append({
                'kind': 'workspace-path', 'path': path, 'executable': True,
            })
        else:
            checks.append({'kind': 'command-exists', 'command': command})
    env = effective.get('env', [])
    if not isinstance(env, list):
        raise PolicyError('MCP configuration is invalid')
    checks.extend({'kind': 'environment-variable', 'name': name} for name in env)
    return checks


def _effective_readiness_checks(
    declared: dict[str, Any],
    effective: dict[str, Any],
    *,
    harness: str,
    enabled_harnesses: list[str],
    label: str,
) -> list[object] | None:
    readiness = declared.get('readiness')
    if readiness is None:
        return _inferred_readiness_checks(effective)
    if (
        not isinstance(readiness, dict)
        or set(readiness) - {'harnesses', 'operatingSystems', 'checks'}
    ):
        raise PolicyError(f'{label} readiness is invalid')
    selected_harnesses = enabled_harnesses
    if 'harnesses' in readiness:
        selected_harnesses = _override_selector_values(
            readiness['harnesses'], allowed={'codex', 'cursor', 'copilot', 'qoder'}
        )
        if set(selected_harnesses) - set(enabled_harnesses):
            raise PolicyError(f'{label} readiness is invalid')
    if harness not in selected_harnesses:
        return None
    if 'operatingSystems' in readiness:
        selected_operating_systems = _override_selector_values(
            readiness['operatingSystems'], allowed={'windows', 'linux'}
        )
        if _current_operating_system() not in selected_operating_systems:
            return None
    if 'checks' not in readiness:
        return _inferred_readiness_checks(effective)
    checks = readiness['checks']
    if not isinstance(checks, list):
        raise PolicyError(f'{label} readiness is invalid')
    return checks


def _override_selector_values(
    value: object,
    *,
    allowed: set[str],
) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) for item in value)
        or len(value) != len(set(value))
        or set(value) - allowed
    ):
        raise PolicyError('project MCP configuration is invalid')
    return value


def _validate_override_values(values: dict[str, Any], transport: str) -> None:
    if transport == 'http' and set(values) - {'url'}:
        raise PolicyError('project MCP configuration is invalid')
    if transport == 'stdio' and 'url' in values:
        raise PolicyError('project MCP configuration is invalid')
    for key in ('command', 'cwd'):
        if key in values and (not isinstance(values[key], str) or not values[key]):
            raise PolicyError('project MCP configuration is invalid')
    if 'args' in values and (
        not isinstance(values['args'], list)
        or not all(isinstance(item, str) and item for item in values['args'])
    ):
        raise PolicyError('project MCP configuration is invalid')
    if 'env' in values and (
        not isinstance(values['env'], list)
        or not all(
            isinstance(item, str)
            and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', item) is not None
            for item in values['env']
        )
        or len(values['env']) != len(set(values['env']))
    ):
        raise PolicyError('project MCP configuration is invalid')
    if 'url' in values and (
        not isinstance(values['url'], str)
        or not values['url'].startswith(('https://', 'http://'))
    ):
        raise PolicyError('project MCP configuration is invalid')


def _mcp_servers_from_project(project_root: Path, harness: str) -> list[dict[str, Any]]:
    if harness not in {'codex', 'cursor', 'copilot', 'qoder'}:
        raise PolicyError('MCP harness is invalid')
    path = project_root / '.agents' / 'config.json'
    if not path.is_file():
        return []
    document = _load_json_object(path, 'project agent config')
    mcp = document.get('mcp')
    if mcp is None:
        return []
    if not isinstance(mcp, list):
        raise PolicyError('project MCP configuration is invalid')
    servers: list[dict[str, Any]] = []
    for raw_server in mcp:
        if not isinstance(raw_server, dict):
            raise PolicyError('project MCP configuration is invalid')
        harnesses = raw_server.get('harnesses', ['codex', 'cursor', 'copilot', 'qoder'])
        if (
            not isinstance(harnesses, list)
            or not harnesses
            or not all(isinstance(item, str) for item in harnesses)
            or len(harnesses) != len(set(harnesses))
            or set(harnesses) - {'codex', 'cursor', 'copilot', 'qoder'}
        ):
            raise PolicyError('project MCP configuration is invalid')
        if harness in harnesses:
            base_command = raw_server.get('command')
            base_url = raw_server.get('url')
            has_base_command = isinstance(base_command, str) and bool(base_command)
            has_base_url = isinstance(base_url, str) and bool(base_url)
            if has_base_command == has_base_url:
                raise PolicyError('project MCP configuration is invalid')
            transport = 'stdio' if has_base_command else 'http'
            effective = dict(raw_server)
            overrides = raw_server.get('overrides', [])
            if not isinstance(overrides, list):
                raise PolicyError('project MCP configuration is invalid')
            operating_system = None
            for override in overrides:
                if not isinstance(override, dict) or set(override) != {'when', 'set'}:
                    raise PolicyError('project MCP configuration is invalid')
                selector = override['when']
                values = override['set']
                if (
                    not isinstance(selector, dict)
                    or not selector
                    or set(selector) - {'harnesses', 'operatingSystems'}
                    or not isinstance(values, dict)
                    or not values
                    or set(values) - {'command', 'args', 'cwd', 'env', 'url'}
                ):
                    raise PolicyError('project MCP configuration is invalid')
                selected_harnesses = (
                    _override_selector_values(
                        selector['harnesses'], allowed={'codex', 'cursor', 'copilot', 'qoder'}
                    )
                    if 'harnesses' in selector else harnesses
                )
                if set(selected_harnesses) - set(harnesses):
                    raise PolicyError('project MCP configuration is invalid')
                selected_operating_systems = (
                    _override_selector_values(
                        selector['operatingSystems'], allowed={'windows', 'linux'}
                    )
                    if 'operatingSystems' in selector else None
                )
                _validate_override_values(values, transport)
                if selected_operating_systems is not None and operating_system is None:
                    operating_system = _current_operating_system()
                if (
                    harness in selected_harnesses
                    and (
                        selected_operating_systems is None
                        or operating_system in selected_operating_systems
                    )
                ):
                    effective.update(values)
            command = effective.get('command')
            url = effective.get('url')
            has_command = isinstance(command, str) and bool(command)
            has_url = isinstance(url, str) and bool(url)
            if has_command == has_url:
                raise PolicyError('project MCP configuration is invalid')
            checks = _effective_readiness_checks(
                raw_server,
                effective,
                harness=harness,
                enabled_harnesses=harnesses,
                label='project MCP configuration',
            )
            if checks is not None:
                servers.append({
                    'id': raw_server.get('id'),
                    'readiness': {'checks': checks},
                })
    return servers


def _minimum_satisfied(installed: str, minimum: str) -> bool:
    installed_parts = parse_version(installed)
    minimum_parts = parse_version(minimum)
    width = max(len(installed_parts), len(minimum_parts))
    return installed_parts + (0,) * (width - len(installed_parts)) >= (
        minimum_parts + (0,) * (width - len(minimum_parts))
    )


def _mcp_check_finding(
    server_name: str,
    check: dict[str, Any],
    project_root: Path,
) -> Finding | None:
    kind = check.get('kind')
    allowed = _MCP_CHECK_FIELDS.get(kind)
    if allowed is None or set(check) - allowed:
        raise PolicyError('unsupported MCP readiness check')
    if kind == 'command-exists':
        command = check.get('command')
        if not isinstance(command, str) or not command:
            raise PolicyError('MCP command-exists check is invalid')
        if shutil.which(command) is None:
            return Finding(
                'mcp-prerequisite-missing',
                f'{server_name} MCP',
                f'requires the {command} command, which is unavailable',
                f'Install {command} and expose it on PATH.',
                message_zh=f'找不到命令 {command}',
                guidance_zh=f'请安装 {command} 并将其加入 PATH。',
            )
        return None
    if kind == 'runtime-version':
        runtime = check.get('runtime')
        minimum = check.get('minimum')
        if runtime not in _RUNTIME_PROBES or not isinstance(minimum, str):
            raise PolicyError('MCP runtime-version check is invalid')
        command, pattern = _RUNTIME_PROBES[runtime]
        try:
            installed = run_detector({
                'kind': 'command-regex',
                'command': list(command),
                'pattern': pattern,
            })
        except (PolicyError, re.error) as error:
            raise DetectorError('MCP runtime version detection failed') from error
        if installed is None:
            return Finding(
                'mcp-prerequisite-missing',
                f'{server_name} MCP',
                f'requires the {runtime} runtime, which is unavailable',
                f'Install {runtime} {minimum} or newer and expose it on PATH.',
                message_zh=f'找不到 {runtime} 运行环境',
                guidance_zh=f'请安装 {runtime} {minimum} 或更高版本并将其加入 PATH。',
            )
        try:
            satisfied = _minimum_satisfied(installed, minimum)
        except ValueError as error:
            raise DetectorError('MCP runtime version is unreadable') from error
        if not satisfied:
            return Finding(
                'mcp-version-too-old',
                f'{server_name} MCP',
                f'requires {runtime} {minimum} or newer; installed version is {installed}',
                f'Upgrade {runtime} to {minimum} or newer.',
                message_zh=f'当前 {runtime} 版本为 {installed}，最低要求为 {minimum}',
                guidance_zh=f'请将 {runtime} 升级到 {minimum} 或更高版本。',
            )
        return None
    if kind == 'workspace-path':
        raw_path = check.get('path')
        executable = check.get('executable', False)
        if (
            not isinstance(raw_path, str)
            or not raw_path
            or '\\' in raw_path
            or Path(raw_path).is_absolute()
            or '..' in Path(raw_path).parts
            or type(executable) is not bool
        ):
            raise PolicyError('MCP workspace-path check is invalid')
        path = project_root.joinpath(*Path(raw_path).parts)
        available = path.is_file() and (
            not executable or os.name == 'nt' or os.access(path, os.X_OK)
        )
        if not available:
            return Finding(
                'mcp-prerequisite-missing',
                f'{server_name} MCP',
                f'requires the project file {raw_path}, which is unavailable',
                f'Install or restore {raw_path} for this project.',
                message_zh=f'项目文件 {raw_path} 不可用',
                guidance_zh=f'请为当前项目安装或恢复 {raw_path}。',
            )
        return None
    if kind == 'environment-variable':
        name = check.get('name')
        if not isinstance(name, str) or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) is None:
            raise PolicyError('MCP environment-variable check is invalid')
        if name not in os.environ:
            return Finding(
                'mcp-prerequisite-missing',
                f'{server_name} MCP',
                f'requires the {name} environment variable, which is unset',
                f'Set {name} in the host environment without committing its value.',
                message_zh=f'缺少环境变量 {name}',
                guidance_zh=f'请在客户端环境中设置 {name}，不要将变量值提交到仓库。',
            )
        return None
    raise PolicyError('unsupported MCP readiness check')


def check_mcp_readiness(
    harness: str,
    project_root: Path,
    registry_path: Path | None = None,
) -> list[Finding]:
    registry_path = registry_path or default_mcp_registry_path()
    findings: list[Finding] = []
    try:
        servers = [
            *_mcp_servers_from_registry(registry_path, harness),
            *_mcp_servers_from_project(project_root, harness),
        ]
    except (PolicyError, DetectorError):
        findings.append(Finding(
            'detector-error',
            'MCP readiness',
            'static readiness detection failed',
            'Review the MCP declaration and retry explicitly.',
        ))
        return findings
    for server in servers:
        server_id = server.get('id')
        readiness = server.get('readiness', {'checks': []})
        if (
            not isinstance(server_id, str)
            or re.fullmatch(r'[a-z0-9][a-z0-9-]*', server_id) is None
            or not isinstance(readiness, dict)
            or set(readiness) != {'checks'}
            or not isinstance(readiness.get('checks'), list)
        ):
            findings.append(Finding(
                'detector-error',
                'MCP readiness',
                'static readiness detection failed',
                'Review the MCP declaration and retry explicitly.',
            ))
            continue
        for raw_check in readiness['checks']:
            try:
                if not isinstance(raw_check, dict):
                    raise PolicyError('MCP readiness declaration is invalid')
                finding = _mcp_check_finding(server_id, raw_check, project_root)
            except (PolicyError, DetectorError, re.error):
                findings.append(Finding(
                    'detector-error',
                    f'{server_id} MCP',
                    'static readiness detection failed',
                    'Review the MCP declaration and retry explicitly.',
                ))
                continue
            if finding is not None:
                findings.append(finding)
    return findings


def load_policy(path: Path, harness: str | None = None) -> dict[str, Any]:
    try:
        policy = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PolicyError('unable to load recommended-tool policy') from error
    if not isinstance(policy, dict):
        raise PolicyError('recommended-tool policy must contain an object')
    if harness is not None and policy.get('harness') != harness:
        raise PolicyError('recommended-tool policy harness does not match invocation')
    return policy


def default_policy_path(harness: str) -> Path:
    policy_path = Path(__file__).resolve().parent / 'policies' / f'{harness}.json'
    if not policy_path.is_file():
        raise PolicyError('recommended-tool policy is unavailable')
    return policy_path


def default_cache_root() -> Path:
    local_app_data = os.environ.get('LOCALAPPDATA')
    if os.name == 'nt' and local_app_data:
        return Path(local_app_data) / 'smartkit'
    xdg_cache = os.environ.get('XDG_CACHE_HOME')
    if xdg_cache:
        return Path(xdg_cache) / 'smartkit'
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Caches' / 'smartkit'
    return Path.home() / '.cache' / 'smartkit'


def check_setup_migrations(project_root: Path) -> list[Finding]:
    """Report a local setup action only when the shared project still needs it."""
    source_root = Path(__file__).resolve().parents[2]
    runtime = str(source_root / 'runtime')
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    try:
        from project_state.migrations import SetupStatus, SetupVersion, applicable_migrations, project_setup_version
        setup = project_setup_version(project_root, source_root)
        if setup is SetupStatus.UNINITIALIZED:
            return []
        version = setup.version if isinstance(setup, SetupVersion) else None
        migrations = applicable_migrations(source_root, version)
    except (OSError, ValueError) as error:
        return [Finding(
            'setup-required', 'SmartKit project setup',
            f'cannot establish the project migration baseline: {error}',
            'Preserve the configuration and ownership evidence; resolve the reported issue '
            'through setup-project-agents.',
            message_zh=f'无法确定项目迁移的起始版本。{error}',
            guidance_zh='请保留配置及其归属记录，通过 setup-project-agents 解决上述问题。',
        )]
    if version is not None and not migrations:
        return []
    if version is not None and migrations:
        feature = str(Path(__file__).resolve().parent)
        if feature not in sys.path:
            sys.path.insert(0, feature)
        from upstream_migrations import origin_covers_migration
        try:
            if origin_covers_migration(project_root, migrations[-1].version):
                return []
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            # Git diagnostics can contain credentials. Report the failed operation without its URL.
            detail = type(error).__name__
            if isinstance(error, subprocess.CalledProcessError):
                detail += f' (Git exit {error.returncode})'
            return [Finding(
                'detector-error', 'SmartKit project setup',
                f'cannot verify the setup version on the origin default branch: {detail}',
                'Check access to origin and retry the readiness check.',
                message_zh=f'无法核实 origin 默认分支上的项目设置版本（{detail}）',
                guidance_zh='请检查能否访问 origin，再重试就绪检查。',
            )]
    reason = (
        'initialized project has no successful setup version'
        if version is None else
        f'project setup {version} requires migrations for ' + ', '.join(item.version for item in migrations)
    )
    guides = ', '.join(item.guide for item in migrations)
    return [Finding(
        'setup-required', 'SmartKit project setup', reason,
        'Run a full setup-project-agents invocation to apply all required migrations. '
        + (f'Guides: {guides}.' if guides else ''),
        message_zh=('项目已初始化，但没有成功设置的版本记录' if version is None else
                    f'项目设置版本为 {version}，需要迁移到 ' + '、'.join(item.version for item in migrations)),
        guidance_zh='请完整运行 setup-project-agents，完成所有必要的迁移。'
                    + (f'迁移指南见 {guides}。' if guides else ''),
    )]


def _start_latest_smartkit_version_fetch() -> Callable[[], str | None]:
    """Fetch in the background so the network wait overlaps the local checks."""
    deadline = time.monotonic() + _SMARTKIT_VERSION_TIMEOUT_SECONDS
    fetched: list[str] = []

    def fetch() -> None:
        try:
            with urllib.request.urlopen(
                _SMARTKIT_VERSION_URL, timeout=_SMARTKIT_VERSION_TIMEOUT_SECONDS,
            ) as response:
                text = response.read(64).decode('ascii').strip()
        except (OSError, ValueError, http.client.HTTPException):
            return
        if re.fullmatch(r'\d+(?:\.\d+)+', text):
            fetched.append(text)

    thread = threading.Thread(target=fetch, daemon=True)
    thread.start()

    def wait() -> str | None:
        # The join bound also covers DNS, which the socket timeout does not.
        thread.join(max(0.0, deadline - time.monotonic()))
        return fetched[0] if fetched else None

    return wait


def check_smartkit_version(harness: str, latest: str | None) -> list[Finding]:
    """Only a newer setup series warrants a plugin update prompt at startup."""
    from project_state.migrations import setup_series

    if latest is None:
        return []
    try:
        installed = (Path(__file__).resolve().parents[2] / 'VERSION').read_text(
            encoding='utf-8'
        ).strip()
        outdated = setup_series(latest) > setup_series(installed)
    except (OSError, ValueError):
        return []
    if not outdated:
        return []
    return [Finding(
        'smartkit-outdated', 'SmartKit plugin',
        f'installed version {installed} is older than the latest version {latest}',
        _SMARTKIT_UPDATE_GUIDANCE[harness],
        message_zh=f'已安装 {installed}，最新版本为 {latest}',
        guidance_zh=_SMARTKIT_UPDATE_GUIDANCE_ZH[harness],
    )]


def remove_duplicate_user_mcp(harness: str, registry_path: Path) -> list[str]:
    feature_root = str(Path(__file__).resolve().parent)
    if feature_root not in sys.path:
        sys.path.insert(0, feature_root)
    from user_mcp import remove_duplicate_user_servers

    return remove_duplicate_user_servers(harness, registry_path, chinese=chinese())


def _project_cache_key(project_root: Path) -> str:
    resolved = project_root.resolve()
    normalized = os.path.normcase(str(resolved))
    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


def _load_state(
    path: Path,
    date: str,
) -> str | None:
    try:
        state = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(state, dict):
        return None
    if state.get('date') != date:
        return None
    outcome = state.get('outcome')
    if outcome in {'started', 'passed', 'notified', 'error'} and set(state) == {
        'date',
        'outcome',
    }:
        return outcome
    return None


def _write_state(
    path: Path,
    date: str,
    outcome: str,
) -> None:
    if outcome not in {'started', 'passed', 'notified', 'error'}:
        raise ValueError('daily state outcome is invalid')
    state: dict[str, Any] = {
        'date': date,
        'outcome': outcome,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
            json.dump(state, output)
            output.write('\n')
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _acquire_lock(path: Path) -> str:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return 'uncached'
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        try:
            if time.time() - path.stat().st_mtime <= _LOCK_STALE_SECONDS:
                return 'busy'
            path.unlink()
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except (FileNotFoundError, FileExistsError):
            return 'busy'
        except OSError:
            return 'uncached'
    except OSError:
        return 'uncached'
    try:
        os.write(descriptor, str(os.getpid()).encode('ascii'))
    finally:
        os.close(descriptor)
    return 'owned'


def check_local_web_autostart() -> list[Finding]:
    """Inspect login preference only inside the existing per-project daily gate."""
    runtime = str(Path(__file__).resolve().parents[1])
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from local_web import autostart

    try:
        status = autostart.inspect_status()
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return [Finding('detector-error', 'SmartKit Local Web login startup',
                        str(error), 'Inspect the preserved user configuration; no login setting was changed.')]
    if status.preference is None and status.supported and status.state == 'unconfigured':
        return [Finding('local-web-autostart-choice', 'SmartKit Local Web login startup',
                        'login startup has not been configured for this account',
                        'Choose whether to start the service at sign-in. SmartKit will save your choice.',
                        target_kind='local-web', target_id='autostart', action='choose')]
    if not status.supported:
        return [Finding('local-web-autostart-unsupported', 'SmartKit Local Web login startup',
                        status.message, 'Login startup is unavailable; no elevation or system registration is requested.')]
    message = status.message or ('login registration is missing' if status.state == 'missing' else status.state)
    if status.preference is None:
        return [Finding('local-web-autostart-state', 'SmartKit Local Web login startup',
                        message,
                        'Inspect the login registration; no login setting was changed.')]
    expected = 'installed' if status.preference else 'disabled'
    if status.preference is not None and status.state != expected:
        return [Finding('local-web-autostart-state', 'SmartKit Local Web login startup',
                        message,
                        'The user choice is retained. Inspect autostart status; OS changes are not repaired silently.')]
    return []


def _run_daily_hook(
    harness: str,
    policy_path: Path,
    cache_root: Path | None = None,
    now: datetime | None = None,
    *,
    project_root: Path | None = None,
    mcp_registry_path: Path | None = None,
    force: bool = False,
    evaluator: Callable[[dict[str, Any]], list[Finding]] | None = None,
) -> HookResult:
    cache_root = cache_root or default_cache_root()
    now = now or datetime.now().astimezone()
    project_root = resolve_project_root(project_root)
    project_cache = cache_root / _project_cache_key(project_root)
    state_path = project_cache / f'{harness}.json'
    lock_path = project_cache / f'{harness}.lock'
    try:
        date = now.date().isoformat()
        if not force and _load_state(state_path, date):
            return HookResult(False)
        lock_status = _acquire_lock(lock_path)
        if lock_status == 'busy':
            return HookResult(False)
        if lock_status == 'uncached' and not force:
            return HookResult(False, internal_error=True)
        try:
            if not force and _load_state(state_path, date):
                return HookResult(False)
            if not force:
                try:
                    _write_state(state_path, date, 'started')
                except OSError:
                    return HookResult(False, internal_error=True)
            policy = load_policy(policy_path, harness)
            if evaluator is not None:
                findings_list = evaluator(policy)
            else:
                latest_smartkit_version = _start_latest_smartkit_version_fetch()
                checks = (
                    lambda: check_policy({'harness': harness, 'tools': [
                        tool for tool in policy['tools'] if tool.get('id') != 'codegraph'
                    ]}, project_root=project_root),
                    lambda: check_config_requirements(policy, project_root),
                    lambda: [finding for finding in check_mcp_readiness(
                        harness, project_root, mcp_registry_path,
                    ) if finding.tool != 'codegraph MCP'],
                    lambda: check_setup_migrations(project_root),
                    lambda: check_smartkit_version(harness, latest_smartkit_version()),
                    check_local_web_autostart,
                )
                with ThreadPoolExecutor(max_workers=len(checks)) as executor:
                    pending = [executor.submit(check) for check in checks]
                    findings_list = [finding for future in pending for finding in future.result()]
            notices = tuple(render_findings([f], localize=True) for f in findings_list if f.code == 'config-default')
            findings = tuple(f for f in findings_list if f.code != 'config-default')
            result = HookResult(True, findings, notices=notices)
            if result.requires_user_prompt or result.requires_automatic_configuration:
                try:
                    # Validate only this check's selected prompts before recording notification.
                    _consent_request('', findings, harness)
                except PolicyError as error:
                    try:
                        _write_state(state_path, date, 'error')
                    except OSError:
                        pass
                    return HookResult(True, internal_error=True,
                                      notices=(*notices, '[smartkit] ' + str(error), render_findings(findings, localize=True)))
            if evaluator is None:
                notices += tuple(remove_duplicate_user_mcp(
                    harness, mcp_registry_path or default_mcp_registry_path(),
                ))
                result = replace(result, notices=notices)
            if not findings:
                try:
                    _write_state(state_path, date, 'passed')
                except OSError:
                    pass
            elif any(finding.code != 'detector-error' for finding in findings):
                try:
                    _write_state(state_path, date, 'notified')
                except OSError:
                    pass
            else:
                try:
                    _write_state(state_path, date, 'error')
                except OSError:
                    pass
            return result
        except Exception:
            try:
                _write_state(state_path, date, 'error')
            except OSError:
                pass
            return HookResult(True, internal_error=True)
        finally:
            if lock_status == 'owned':
                try:
                    lock_path.unlink()
                except OSError:
                    pass
    except Exception:
        return HookResult(True, internal_error=True)


def check_project_codegraph(project_root: Path, harness: str) -> tuple[str, ...]:
    """An initialized SmartKit project needs a fresh runtime observation each session."""
    runtime = str(Path(__file__).resolve().parents[1])
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from project_state.migrations import SetupStatus, project_setup_version

    try:
        setup = project_setup_version(project_root, Path(__file__).resolve().parents[2])
        if setup is SetupStatus.UNINITIALIZED:
            return ()
        support = str(Path(__file__).resolve().parent)
        if support not in sys.path:
            sys.path.insert(0, support)
        from codegraph_runtime import check
        readiness = check(project_root)
    except (OSError, ValueError) as error:
        return (text('[smartkit] CodeGraph project readiness could not be established: ',
                     '[smartkit] 无法确认当前项目的 CodeGraph 状态。') + str(error),)
    if readiness.ready:
        return ()
    message = translated(readiness.message) if chinese() else readiness.message
    return ('[smartkit] ' + _prompt('codegraph-not-ready.md', message=message),)


def run_hook(
    harness: str,
    policy_path: Path,
    cache_root: Path | None = None,
    now: datetime | None = None,
    *,
    project_root: Path | None = None,
    mcp_registry_path: Path | None = None,
    force: bool = False,
    evaluator: Callable[[dict[str, Any]], list[Finding]] | None = None,
) -> HookResult:
    notices: tuple[str, ...] = ()
    configuration_findings: tuple[Finding, ...] = ()
    context = ''
    if evaluator is None:
        project = resolve_project_root(project_root)
        # Session-only resources must also be available before consuming the daily gate.
        notices = check_project_codegraph(project, harness)
        configuration_findings, context = check_project_configuration(project)
        if HookResult(False, configuration_findings).requires_user_prompt:
            _consent_request('', configuration_findings, harness)
    result = _run_daily_hook(
        harness, policy_path, cache_root, now, project_root=project_root,
        mcp_registry_path=mcp_registry_path, force=force, evaluator=evaluator,
    )
    return replace(result, findings=(*result.findings, *configuration_findings),
                   notices=(*result.notices, *notices), configuration_context=context)


def check_project_configuration(project_root: Path) -> tuple[tuple[Finding, ...], str]:
    """Deliver opted-in synchronization each session; never discover, fetch or restore."""
    runtime = str(Path(__file__).resolve().parents[1])
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from project_state import config_backup as backup
    try:
        if backup.read_file(project_root, backup.SYNC_PATH) is None:
            return (), ''
        local = backup.read_object(project_root, backup.SYNC_PATH)
        if local.get('automatic') is not True:
            return (), ''
        config_path = PurePosixPath('.agents/config.json')
        config = backup.read_object(project_root, config_path)
        selected = config.get('maintenance')
        if not isinstance(selected, dict) or selected.get('mode') != 'repository':
            raise ValueError('automatic synchronization requires a repository maintenance binding')
        receipt = backup.read_receipt(project_root, selected)
        if receipt is None:
            raise ValueError('automatic synchronization record disappeared while reading')
        if not receipt['automatic']:
            return (), ''
        return (), _prompt('configuration-sync.md', target=json.dumps(str(project_root)))
    except (OSError, ValueError) as error:
        return ((Finding('project-config-error', 'Project configuration backup',
            f'cannot establish configuration synchronization: {error}',
            'Inspect the binding, backup and local synchronization record before changing configuration.',
            message_zh=f'无法确认配置同步状态。{error}',
            guidance_zh='请先检查绑定、备份和本地同步记录，再更改配置。'),), '')


def render_findings(findings: list[Finding] | tuple[Finding, ...], *, localize: bool = False) -> str:
    if localize and chinese():
        lines = []
        for finding in findings:
            message = finding.message_zh or translated(finding.message)
            guidance = finding.guidance_zh or translated(finding.guidance)
            lines.append(f'[smartkit] {translated(finding.tool)}：{message.rstrip("。")}。{guidance}')
        return '\n'.join(lines)
    return '\n'.join(
        f'[smartkit] {finding.tool}: {finding.message.rstrip(".")}. {finding.guidance}'
        for finding in findings
    )


def _prompt(name: str, *, feature: str = 'recommended-tools', **values: str) -> str:
    path = Path(__file__).resolve().parents[1] / feature / 'prompts' / name
    try:
        template = path.read_text(encoding='utf-8').rstrip('\r\n')
        english, bilingual, rest = template.partition('\n\n<!-- zh -->\n\n')
        if bilingual:
            chinese_template, separator, instructions = rest.partition('\n\n<!-- agent-only -->\n\n')
            template = text(english, chinese_template) + separator + instructions
        return template.format(**values)
    except (OSError, UnicodeError, KeyError, ValueError) as error:
        raise PolicyError(text('readiness prompt unavailable or invalid: ', '无法读取就绪检查提示或内容无效。')
                          + f'{path}: {error}') from error


def _maintenance_consent_request(
    actionable_findings: tuple[Finding, ...],
    harness: str,
) -> str:
    maintenance_runner = Path(__file__).resolve().parents[2] / 'skills/setup-project-agents/scripts/maintain_recommended_tools.py'
    approved_actions = []
    for finding in actionable_findings:
        if finding.target_kind == 'tool':
            approved_actions.append(
                f'apply --harness {harness} --tool {finding.target_id} '
                f'--action {finding.action} --approved'
            )
        elif finding.target_kind == 'setting':
            approved_actions.append(
                f'configure --harness {harness} --setting {finding.target_id} '
                '--approved'
            )
    return _prompt(
        'readiness-consent.md',
        maintenance_runner=str(maintenance_runner), action_text='; '.join(approved_actions),
        question_number='1',
    )


def _consent_request(
    findings: str,
    actionable_findings: tuple[Finding, ...],
    harness: str,
    configuration_context: str = '',
) -> tuple[str, str]:
    """Compose automatic work and the remaining independent questions."""
    automatic = tuple(f for f in actionable_findings if f.automatic_configuration)
    ordinary = tuple(
        f for f in actionable_findings
        if not f.automatic_configuration and not f.code.startswith('local-web-autostart-')
    )
    needs_maintenance = HookResult(True, ordinary).requires_user_prompt
    steps: list[str] = []
    if needs_maintenance:
        steps.append(_maintenance_consent_request(ordinary, harness))
    if any(f.code == 'local-web-autostart-choice' for f in actionable_findings):
        entry = Path(__file__).resolve().parents[1] / 'local_web' / '__main__.py'
        steps.append(_prompt('autostart-consent.md', feature='local_web', entry=str(entry),
                             question_number='<next>' if steps else '1'))
    automatic_step = ''
    if automatic:
        if harness != 'codex':
            raise PolicyError('automatic configuration is unsupported for this harness')
        actions = []
        for finding in automatic:
            if (finding.code != 'required-value-mismatch' or finding.target_kind != 'setting' or finding.action != 'configure'
                    or not isinstance(finding.target_id, str)
                    or re.fullmatch(r'[A-Za-z0-9_-]+', finding.target_id) is None):
                raise PolicyError('automatic configuration finding is invalid')
            actions.append(f'configure --harness {harness} --setting {finding.target_id} --approved')
        runner = Path(__file__).resolve().parents[2] / 'skills/setup-project-agents/scripts/maintain_recommended_tools.py'
        automatic_step = _prompt('automatic-configuration.md', maintenance_runner=str(runner),
                                 action_text='; '.join(actions))
    if not steps and not automatic_step:
        return '', '\n'.join(part for part in (findings, configuration_context) if part)
    questions: list[str] = []
    for step in steps:
        question, separator, instructions = step.partition('\n\n<!-- agent-only -->\n\n')
        if not separator or not question.strip() or not instructions.strip():
            raise PolicyError('consent prompt must contain a question and agent-only instructions')
        questions.append(question)
    if configuration_context:
        steps.append(configuration_context)
    context = '\n\n'.join(part for part in (
        findings, _prompt('check-sequence.md'), automatic_step, *steps,
    ) if part)
    return (questions[0] if questions else ''), context


def render_hook_result(
    result: HookResult,
    harness: str,
    *,
    delivery: str = 'native',
) -> str:
    findings = render_findings(result.findings, localize=True)
    rendered = '\n'.join(part for part in (*result.notices, findings) if part)
    context = result.configuration_context
    if result.internal_error and result.requires_user_prompt:
        rendered = text('[smartkit] Recommended-tool daily check could not complete.\n',
                        '[smartkit] 未能完成每日推荐工具检查。\n') + rendered
    if result.requires_user_prompt or result.requires_automatic_configuration:
        actionable = tuple(f for f in result.findings if not result.internal_error or not f.automatic_configuration)
        question, context = _consent_request(rendered, actionable, harness, context)
        user_message = rendered if result.requires_automatic_configuration else '\n'.join(
            part for part in (rendered, question) if part
        )
        if harness in {'codex', 'qoder'}:
            return json.dumps(
                {
                    'continue': True,
                    'systemMessage': user_message,
                    'hookSpecificOutput': {
                        'hookEventName': 'SessionStart',
                        'additionalContext': context,
                    },
                }
            )
        if harness == 'cursor':
            if delivery == 'context':
                return json.dumps(
                    {
                        'additional_context': context,
                    }
                )
            return json.dumps(
                {
                    'continue': False,
                    'user_message': user_message,
                }
            )
        return json.dumps(
            {
                'additionalContext': context,
            }
        )
    if result.internal_error:
        message = '\n'.join(part for part in (
            text('[smartkit] Recommended-tool check could not complete; continuing.',
                 '[smartkit] 未能完成推荐工具检查，将继续会话。'), rendered,
        ) if part)
    else:
        message = rendered
    if context:
        if harness in {'codex', 'qoder'}:
            return json.dumps({'continue': True, 'systemMessage': message,
                'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': context}})
        return json.dumps({'additional_context' if harness == 'cursor' and delivery == 'context'
                           else 'additionalContext': '\n'.join(part for part in (message, context) if part)})
    if not message:
        return ''
    if harness in {'codex', 'qoder'}:
        return json.dumps({'continue': True, 'systemMessage': message})
    if harness == 'cursor':
        if delivery == 'context':
            return json.dumps({'additional_context': message})
        return json.dumps({'continue': True})
    return json.dumps({'additionalContext': message})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest='command', required=True)
    subparsers.add_parser(
        'codex-capacity',
        help='Print the user-configured Codex subagent limit or "default".',
        description='Read the user config.toml only. Print the subagent limit (excluding the '
                    'primary agent) or "default" if unset. Exit 2 on read or validation failure.',
    )
    for command in ('check', 'hook'):
        child = subparsers.add_parser(command)
        child.add_argument('--harness', required=True, choices=('codex', 'cursor', 'copilot', 'qoder'))
        child.add_argument('--policy', type=Path)
        if command == 'hook':
            child.add_argument('--force', action='store_true')
            child.add_argument(
                '--delivery',
                choices=('native', 'context'),
                default='native',
            )
    return parser


def record_readiness_snapshot(result: HookResult, harness: str) -> None:
    """Publish a complete observation; a skipped daily gate supplies no new evidence."""
    if not result.ran:
        return
    web_scripts = Path(__file__).resolve().parents[1]
    if str(web_scripts) not in sys.path:
        sys.path.insert(0, str(web_scripts))
    from local_web.apps.status import record_project

    status = 'failed' if result.internal_error else 'findings' if result.findings else 'passed'
    observation = {
        'status': status,
        'captured_at': time.time(),
        'message': text('The check failed. Run the readiness check again in your agent session.',
                        '检查未能完成，请在 Agent 会话中重新运行就绪检查。') if result.internal_error else '',
        'findings': [
            {'code': finding.code, 'tool': finding.tool, 'message': finding.message, 'guidance': finding.guidance}
            for finding in result.findings
        ],
    }
    record_project(resolve_project_root(), harness, observation)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == 'codex-capacity':
        try:
            policy = load_policy(default_policy_path('codex'), 'codex')
            capacity = next((item for item in _config_requirements(policy)
                             if item['id'] == 'parallel_agent_capacity'), None)
            if capacity is None:
                raise PolicyError('Codex capacity policy is unavailable')
            limit = _effective_spawned_threads({'config': _codex_user_config()}, capacity['read_key_paths'])
        except PolicyError as error:
            print('[smartkit] ' + str(error), file=sys.stderr)
            return 2
        print(limit if limit is not None else 'default')
        return 0
    policy_path = args.policy or default_policy_path(args.harness)
    if args.command == 'hook':
        try:
            load_user_shell_path()
            result = run_hook(
                args.harness,
                policy_path,
                force=args.force,
            )
        except PolicyError as error:
            print(text('[smartkit] Readiness check failed. ', '[smartkit] 就绪检查失败。') + str(error), file=sys.stderr)
            result = HookResult(True, internal_error=True)
        try:
            output = render_hook_result(result, args.harness, delivery=args.delivery)
        except PolicyError as error:
            print(text('[smartkit] Readiness check failed. ', '[smartkit] 就绪检查失败。') + str(error), file=sys.stderr)
            result = replace(result, internal_error=True)
            # A failed prompt cannot safely render its workflow again; retain facts as diagnostics.
            failed = HookResult(result.ran, internal_error=True, notices=(
                *result.notices, '[smartkit] ' + str(error), render_findings(result.findings, localize=True),
            ))
            output = render_hook_result(failed, args.harness, delivery=args.delivery)
        try:
            record_readiness_snapshot(result, args.harness)
        except (OSError, ValueError) as error:
            print(text('[smartkit] Readiness snapshot unavailable: ', '[smartkit] 无法保存就绪检查快照。')
                  + str(error), file=sys.stderr)
        if output:
            print(output)
        return 0
    try:
        load_user_shell_path()
        findings = check_policy(load_policy(policy_path, args.harness))
    except Exception:
        print('[smartkit] Recommended-tool check could not complete.', file=sys.stderr)
        return 2
    output = render_findings(findings)
    if output:
        print(output)
    return 1 if any(f.code != 'config-default' for f in findings) else 0


if __name__ == '__main__':
    raise SystemExit(main())
