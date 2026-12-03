"""Acquire and attribute Tokscale estimates for an exact harness session."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any, Callable


TOKSCALE_TIMEOUT_SECONDS = 30
SUPPORTED_CLIENTS = ('codex', 'cursor', 'copilot', 'qoder')
TOKEN_FIELDS = ('input', 'output', 'reasoning', 'cache_read', 'cache_write')
USAGE_ACTIVITY_FIELDS = ('message_count', 'model_activity_ms')
SESSION_ID_LITERAL = r'[A-Za-z0-9._:\-]+'
SESSION_ID_PATTERN = re.compile(SESSION_ID_LITERAL)
CODEX_TIMESTAMPED_ROLLOUT = re.compile(
    r'rollout-\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-'
    rf'(?P<session_id>{SESSION_ID_LITERAL})'
)
TOKSCALE_EFFECTS = (
    'scan selected client session records in the requested date window or available local history when bounds are unavailable, and read existing Tokscale identity state',
    'may access Tokscale pricing or provider endpoints',
    'may read or write Tokscale-owned config and cache directories',
)


class UsageError(RuntimeError):
    pass


def validate_client(client: str) -> str:
    if client not in SUPPORTED_CLIENTS:
        supported = ', '.join(SUPPORTED_CLIENTS)
        raise UsageError(
            f'Unsupported client {client!r}; supported clients are: {supported}.'
        )
    return client


def validate_session_id(session_id: str) -> str:
    if not isinstance(session_id, str) or SESSION_ID_PATTERN.fullmatch(session_id) is None:
        raise UsageError(
            'Session ID must contain only letters, digits, dot, underscore, colon, or hyphen.'
        )
    return session_id


def _timestamp(now: datetime | None = None) -> datetime:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        raise UsageError('Usage timestamps require timezone information.')
    return value.astimezone(timezone.utc)


def _serialize_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')


def session_id_matches(client: str, candidate: str, requested: str) -> bool:
    """Tokscale's Codex group ID can be the local rollout filename stem."""
    client = validate_client(client)
    if candidate == requested:
        return True
    if client != 'codex':
        return False
    if candidate == f'rollout-{requested}':
        return True
    rollout = CODEX_TIMESTAMPED_ROLLOUT.fullmatch(candidate)
    return rollout is not None and rollout['session_id'] == requested


def _tokscale_session_id(row: dict[str, Any]) -> str:
    has_camel = 'sessionId' in row
    has_snake = 'session_id' in row
    if has_camel and has_snake and row['sessionId'] != row['session_id']:
        raise UsageError(
            'Tokscale fields sessionId and session_id contain conflicting values.'
        )
    value = row['sessionId'] if has_camel else row.get('session_id')
    return _required_text(value, 'sessionId')


def _matching_tokscale_rows(
    client: str,
    requested: str,
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    matching = []
    aliases = set()
    groups = set()
    for row in rows:
        if row.get('client') != client:
            continue
        candidate = _tokscale_session_id(row)
        if not session_id_matches(client, candidate, requested):
            continue
        normalized = normalize_usage_row(row)
        group = (
            normalized['session_id'],
            normalized['model'],
        )
        if group in groups:
            raise UsageError(
                'Tokscale returned duplicate rows for the requested '
                'client/session/model attribution.'
            )
        groups.add(group)
        aliases.add(normalized['session_id'])
        matching.append(row)
    if len(aliases) > 1:
        raise UsageError(
            'Tokscale returned multiple ID forms for the same Codex session; '
            'attribution is ambiguous.'
        )
    return matching


def _integer(
    value: Any,
    field: str,
    *,
    allow_none: bool = True,
    require_json_number: bool = False,
) -> int:
    if value is None:
        if not allow_none:
            raise UsageError(f'Tokscale field {field} must not be null.')
        return 0
    if isinstance(value, bool):
        raise UsageError(f'Tokscale field {field} must be numeric.')
    if require_json_number and not isinstance(value, (int, float)):
        raise UsageError(f'Tokscale field {field} must be numeric.')
    if isinstance(value, float) and not math.isfinite(value):
        raise UsageError(f'Tokscale field {field} must be finite.')
    if isinstance(value, float) and not value.is_integer():
        raise UsageError(f'Tokscale field {field} must be an integer.')
    try:
        result = int(value)
    except OverflowError as error:
        raise UsageError(f'Tokscale field {field} must be finite.') from error
    except (TypeError, ValueError) as error:
        raise UsageError(f'Tokscale field {field} must be numeric.') from error
    if result < 0:
        raise UsageError(f'Tokscale field {field} must not be negative.')
    return result


def _number(
    value: Any,
    field: str,
    *,
    allow_none: bool = True,
    require_json_number: bool = False,
) -> float:
    if value is None:
        if not allow_none:
            raise UsageError(f'Tokscale field {field} must not be null.')
        return 0.0
    if isinstance(value, bool):
        raise UsageError(f'Tokscale field {field} must be numeric.')
    if require_json_number and not isinstance(value, (int, float)):
        raise UsageError(f'Tokscale field {field} must be numeric.')
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise UsageError(f'Tokscale field {field} must be numeric.') from error
    if not math.isfinite(result):
        raise UsageError(f'Tokscale field {field} must be finite.')
    if result < 0:
        raise UsageError(f'Tokscale field {field} must not be negative.')
    return result


def _tokscale_integer_alias(
    representations: tuple[tuple[str, bool, Any], ...],
    field: str,
) -> int:
    values = [
        (
            name,
            _integer(
                value,
                name,
                allow_none=False,
                require_json_number=True,
            ),
        )
        for name, present, value in representations
        if present
    ]
    if not values:
        return _integer(
            None,
            field,
            allow_none=False,
            require_json_number=True,
        )
    if any(value != values[0][1] for _, value in values[1:]):
        names = ' and '.join(name for name, _ in values)
        raise UsageError(f'Tokscale fields {names} contain conflicting values.')
    return values[0][1]


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise UsageError(f'Tokscale field {field} must be a nonempty string.')
    return value


def normalize_usage_row(row: dict[str, Any]) -> dict[str, Any]:
    performance = row.get('performance', {})
    if not isinstance(performance, dict):
        raise UsageError('Tokscale performance data must be an object.')
    provider = row.get('provider')
    return {
        'client': _required_text(row.get('client'), 'client'),
        'session_id': _tokscale_session_id(row),
        'provider': '' if provider is None else _required_text(provider, 'provider'),
        'model': _required_text(row.get('model'), 'model'),
        'input': _integer(
            row.get('input'), 'input', allow_none=False, require_json_number=True
        ),
        'output': _integer(
            row.get('output'), 'output', allow_none=False, require_json_number=True
        ),
        'reasoning': _integer(
            row.get('reasoning'),
            'reasoning',
            allow_none=False,
            require_json_number=True,
        ),
        'cache_read': _tokscale_integer_alias(
            (
                ('cacheRead', 'cacheRead' in row, row.get('cacheRead')),
                ('cache_read', 'cache_read' in row, row.get('cache_read')),
            ),
            'cacheRead',
        ),
        'cache_write': _tokscale_integer_alias(
            (
                ('cacheWrite', 'cacheWrite' in row, row.get('cacheWrite')),
                ('cache_write', 'cache_write' in row, row.get('cache_write')),
            ),
            'cacheWrite',
        ),
        'cost': _number(
            row.get('cost'), 'cost', allow_none=False, require_json_number=True
        ),
        'message_count': _tokscale_integer_alias(
            (
                ('messageCount', 'messageCount' in row, row.get('messageCount')),
                ('message_count', 'message_count' in row, row.get('message_count')),
            ),
            'messageCount',
        ),
        'model_activity_ms': _tokscale_integer_alias(
            (
                (
                    'performance.totalDurationMs',
                    'totalDurationMs' in performance,
                    performance.get('totalDurationMs'),
                ),
                (
                    'model_activity_ms',
                    'model_activity_ms' in row,
                    row.get('model_activity_ms'),
                ),
            ),
            'performance.totalDurationMs',
        ),
    }


def _empty_usage_totals() -> dict[str, int | float]:
    return {
        'input': 0,
        'output': 0,
        'reasoning': 0,
        'cache_read': 0,
        'cache_write': 0,
        'total_tokens': 0,
        'cost': 0.0,
        'message_count': 0,
        'model_activity_ms': 0,
    }


def _aggregate_usage(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int | float]]:
    normalized_rows = [normalize_usage_row(row) for row in rows]
    totals = _empty_usage_totals()
    for row in normalized_rows:
        for field in TOKEN_FIELDS:
            totals[field] += row[field]
        for field in USAGE_ACTIVITY_FIELDS:
            totals[field] += row[field]
        totals['cost'] += row['cost']
    totals['total_tokens'] = sum(int(totals[field]) for field in TOKEN_FIELDS)
    return normalized_rows, totals


def _tokscale_date(value: datetime) -> str:
    return value.astimezone().date().isoformat()


def tokscale_executable(
    *,
    os_name: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> str:
    platform = os_name or os.name
    candidates = ('tokscale.cmd', 'tokscale.exe') if platform == 'nt' else ('tokscale',)
    for candidate in candidates:
        resolved = which(candidate)
        if resolved:
            return resolved
    raise UsageError('Installed Tokscale executable was not found on PATH.')


def _run_tokscale(
    command: list[str],
    runner: Callable[..., subprocess.CompletedProcess[str]],
    operation: str,
) -> subprocess.CompletedProcess[str]:
    try:
        completed = runner(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=TOKSCALE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise UsageError(
            f'Tokscale {operation} timed out after {TOKSCALE_TIMEOUT_SECONDS} seconds.'
        ) from error
    except OSError as error:
        raise UsageError(f'Tokscale {operation} could not run: {error}') from error
    if completed.returncode != 0:
        raise UsageError(
            f'Tokscale {operation} exited with code {completed.returncode}; '
            'provider output was withheld.'
        )
    return completed


def read_tokscale_version(
    executable: str,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> str:
    completed = _run_tokscale([executable, '--version'], runner, 'version probe')
    match = re.fullmatch(
        r'tokscale\s+([0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?)\s*',
        completed.stdout,
    )
    if match is None:
        raise UsageError('Tokscale version output used an unsupported schema.')
    return match.group(1)


def probe_tokscale_identity(
    client: str,
    executable: str,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, str | None]:
    if client != 'cursor':
        return {'status': 'not-required', 'reason': None}
    try:
        completed = runner(
            [executable, 'cursor', 'status'],
            capture_output=True,
            text=True,
            check=False,
            timeout=TOKSCALE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return {
            'status': 'failed',
            'reason': 'Tokscale Cursor identity probe timed out.',
        }
    except OSError:
        return {
            'status': 'failed',
            'reason': 'Tokscale Cursor identity probe could not run.',
        }
    if completed.returncode != 0:
        return {
            'status': 'unavailable',
            'reason': 'No existing valid Tokscale Cursor identity was available.',
        }
    return {'status': 'available', 'reason': None}


def acquire_tokscale_evidence(
    client: str,
    session_id: str,
    started_at: datetime | None,
    ended_at: datetime | None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    *,
    now: Callable[[], datetime] = _timestamp,
) -> dict[str, Any]:
    """Acquire one versioned provider record without retaining provider output."""
    client = validate_client(client)
    session_id = validate_session_id(session_id)
    observed_from = now()
    executable = None
    version = None
    schema_status = 'not-validated'
    identity = {'status': 'unknown', 'reason': None}
    rows: list[dict[str, Any]] = []
    error = None
    try:
        executable = tokscale_executable()
        version = read_tokscale_version(executable, runner)
        identity = probe_tokscale_identity(client, executable, runner)
        rows = capture_tokscale_snapshot(
            client,
            started_at,
            ended_at,
            runner,
            session_id=session_id,
            executable=executable,
        )
        schema_status = 'validated'
        _matching_tokscale_rows(client, session_id, rows)
    except (UnicodeError, RecursionError, OverflowError, ValueError):
        error = 'Tokscale output could not be decoded or validated.'
        rows = []
    except UsageError as caught:
        error = str(caught)
        rows = []
    observed_through = now()
    return {
        'outcome': 'failed' if error else 'succeeded',
        'cause': error,
        'executable': executable,
        'version': version,
        'schema_status': schema_status,
        'identity': identity,
        'observed_from': _serialize_timestamp(observed_from),
        'observed_through': _serialize_timestamp(observed_through),
        'rows': rows,
        'effects': list(TOKSCALE_EFFECTS),
    }


def capture_tokscale_snapshot(
    client: str,
    started_at: datetime | None,
    ended_at: datetime | None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    *,
    session_id: str | None = None,
    executable: str | None = None,
) -> list[dict[str, Any]]:
    client = validate_client(client)
    command = [
        executable or tokscale_executable(),
        '--json',
        '--client',
        client,
    ]
    if started_at is not None and ended_at is not None:
        command.extend(
            [
                '--since',
                _tokscale_date(started_at),
                '--until',
                _tokscale_date(ended_at),
            ]
        )
    command.extend(['--group-by', 'client,session,model', '--no-spinner'])
    completed = _run_tokscale(command, runner, f'collection for client {client}')
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise UsageError(f'Tokscale returned invalid JSON for client {client}.') from error
    if not isinstance(payload, dict) or not isinstance(payload.get('entries'), list):
        raise UsageError(f'Tokscale JSON for client {client} has no entries array.')
    entries = payload['entries']
    selected_entries = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise UsageError(
                f'Tokscale JSON for client {client} contains a non-object entry.'
            )
        entry_client = _required_text(entry.get('client'), 'client')
        if entry_client != client:
            raise UsageError(
                f'Tokscale JSON for client {client} contains a row for '
                f'client {entry_client}.'
            )
        entry_session = _tokscale_session_id(entry)
        if session_id is not None and not session_id_matches(
            client, entry_session, session_id
        ):
            continue
        required = (
            ('client',),
            ('sessionId', 'session_id'),
            ('model',),
            ('input',),
            ('output',),
            ('reasoning',),
            ('cacheRead', 'cache_read'),
            ('cacheWrite', 'cache_write'),
            ('cost',),
            ('messageCount', 'message_count'),
            ('performance', 'model_activity_ms'),
        )
        missing = [
            '/'.join(names) for names in required if not any(name in entry for name in names)
        ]
        if missing:
            raise UsageError(
                'Tokscale JSON is incompatible with session diagnostics; '
                f"missing normalized field(s): {', '.join(missing)}."
            )
        performance = entry.get('performance')
        if (
            'model_activity_ms' not in entry
            and (
                not isinstance(performance, dict)
                or 'totalDurationMs' not in performance
            )
        ):
            raise UsageError(
                'Tokscale JSON is incompatible with session diagnostics; '
                'missing normalized field: performance.totalDurationMs.'
            )
        normalize_usage_row(entry)
        selected_entries.append(entry)
    return selected_entries
