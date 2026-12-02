"""Join Copilot CLI's durable prompt boundaries to its configured local OTel chat spans."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Iterator


def _identifier(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r'[\w.:-]+', value, re.ASCII) is not None


def _milliseconds(value: object) -> int:
    if type(value) is int:
        return value
    if not isinstance(value, str):
        raise ValueError('Missing timestamp')
    instant = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if instant.tzinfo is None:
        raise ValueError('Timestamp has no timezone')
    return int(instant.timestamp() * 1000)


def _user_authored(data: dict) -> bool:
    # Copilot writes hidden Skill/inter-agent messages in the user role. Older human
    # messages omit source and hasSubmittedTask; explicit, unfamiliar sources are not user input.
    source = data.get('source', 'user')
    if not isinstance(source, str) or source.lower() != 'user' or data.get('hasSubmittedTask', True) is not True:
        return False
    if data.get('agentAuthored') or data.get('isAutopilotContinuation') or data.get('parentAgentTaskId'):
        return False
    content = data.get('content')
    return not ('source' not in data and isinstance(content, str)
                and content.lstrip().startswith('<skill-context'))


def _root_events(payload: dict) -> Iterator[dict]:
    session_id = payload.get('sessionId', payload.get('session_id'))
    transcript = payload.get('transcriptPath', payload.get('transcript_path'))
    if (not _identifier(session_id) or not isinstance(transcript, str) or not transcript
            or payload.get('stop_hook_active') or payload.get('agentId') or payload.get('agent_id')
            or payload.get('stopReason', payload.get('stop_reason', 'end_turn')) != 'end_turn'):
        return
    path = Path(transcript)
    if not path.is_file():
        return
    cutoff = _milliseconds(payload.get('timestamp'))
    with path.open(encoding='utf-8') as stream:
        first = json.loads(stream.readline())
        if (not isinstance(first, dict) or first.get('type') != 'session.start'
                or not isinstance(first.get('data'), dict) or first['data'].get('sessionId') != session_id):
            return
        for line in stream:
            if not line.strip():
                continue
            event = json.loads(line)
            if not isinstance(event, dict) or not isinstance(event.get('data'), dict):
                raise ValueError('Invalid transcript event')
            kind, data = event.get('type'), event['data']
            if event.get('agentId') or event.get('checkpoint') or data.get('parentToolCallId'):
                continue
            if kind == 'session.start':
                raise ValueError('Ambiguous session identity')
            if kind == 'user.message':
                if _milliseconds(event.get('timestamp')) > cutoff:
                    raise ValueError('Stale stop event')
                if data.get('delivery') == 'steering':
                    continue
            yield event


def _read_turn(payload: dict) -> tuple | None:
    latest_user = None
    interaction = None
    user_turns = 0
    all_rounds: set = set()
    current_rounds: set = set()
    tools: dict[str, dict] = {}
    complete_history = True
    current_valid = False
    for event in _root_events(payload):
        kind, data = event.get('type'), event['data']
        if kind == 'user.message':
            if latest_user is not None and (not current_valid or not current_rounds):
                complete_history = False
            latest_user = data.get('messageId') or event.get('id')
            interaction = data.get('interactionId')
            current_valid = _user_authored(data)
            if current_valid:
                user_turns += 1
            current_rounds = set()
            tools = {}
        elif kind == 'assistant.turn_start':
            # turnId numbers restart across prompts. The interaction ID disambiguates them.
            key = (data.get('interactionId') or interaction, data.get('turnId'))
            if (not all(_identifier(part) for part in key) or key in all_rounds
                    or interaction is not None and key[0] != interaction):
                current_valid = False
                continue
            current_rounds.add(key)
            all_rounds.add(key)
        elif kind == 'session.compaction_complete':
            # Compaction can bill a separate model request outside the numbered rounds.
            current_valid = False
        elif kind == 'tool.execution_start':
            name, call_id = data.get('toolName'), data.get('toolCallId')
            if _identifier(name) and _identifier(call_id):
                tool = {'name': name, 'completed': False, 'failed': None}
                if 'arguments' in data:
                    args = json.dumps([name, data['arguments']], sort_keys=True, separators=(',', ':'))
                    tool['signature'] = hashlib.sha256(args.encode()).hexdigest()
                tools[call_id] = tool
        elif kind == 'tool.execution_complete':
            call_id, success = data.get('toolCallId'), data.get('success')
            if _identifier(call_id) and call_id in tools:
                tools[call_id]['completed'] = True
                if type(success) is bool:
                    tools[call_id]['failed'] = not success
    if not current_valid or not _identifier(latest_user) or not current_rounds:
        return None
    return latest_user, user_turns, current_rounds, all_rounds if complete_history else set(), list(tools.values())


def _chat_counts(path: Path, session_id: str, expected: set) -> dict:
    # assistant.usage is ephemeral. invoke_agent spans and metrics contain overlapping aggregates.
    records = {}
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            if not line.strip():
                continue
            entry = json.loads(line)
            if not isinstance(entry, dict) or entry.get('type') != 'span':
                continue
            attrs = entry.get('attributes')
            if (not isinstance(attrs, dict) or attrs.get('gen_ai.operation.name') != 'chat'
                    or attrs.get('gen_ai.conversation.id') != session_id
                    or attrs.get('github.copilot.initiator') == 'sub-agent'
                    or attrs.get('github.copilot.request.type') == 'compaction'):
                continue
            interaction = attrs.get('github.copilot.interaction_id')
            round_id = attrs.get('github.copilot.turn_id')
            if type(round_id) is int:
                round_id = str(round_id)
            if not _identifier(interaction) or not _identifier(round_id):
                continue
            key = (interaction, round_id)
            if key not in expected:
                continue
            counts = [attrs.get('gen_ai.usage.input_tokens'), attrs.get('gen_ai.usage.output_tokens')]
            trace, span = entry.get('traceId'), entry.get('spanId')
            if not all(type(n) is int and n >= 0 for n in counts) or not _identifier(trace) or not _identifier(span):
                records[key] = None
                continue
            usage = {'input_tokens': counts[0], 'output_tokens': counts[1]}
            for bucket in ('cache_read', 'cache_write'):
                count = attrs.get('gen_ai.usage.' + bucket + '.input_tokens')
                if type(count) is int and 0 <= count <= counts[0]:
                    usage[bucket] = count
            if usage.get('cache_read', 0) + usage.get('cache_write', 0) > counts[0]:
                del usage['cache_read'], usage['cache_write']
            value = (trace, span, usage)
            # Identical re-exports are harmless. Competing requests for a round are ambiguous.
            if records.setdefault(key, value) != value:
                records[key] = None
    return {key: value[2] for key, value in records.items() if value is not None}


def collect(payload: dict) -> dict | None:
    """Return last-prompt evidence only when every model round has exactly matched usage."""
    session_id = payload.get('sessionId', payload.get('session_id'))
    exporter = os.environ.get('COPILOT_OTEL_FILE_EXPORTER_PATH')
    if not exporter:
        return None
    try:
        spans = Path(exporter)
        if not spans.is_file():
            return None
        turn = _read_turn(payload)
        if turn is None:
            return None
        turn_id, user_turns, current, history, tools = turn
        counts = _chat_counts(spans, session_id, current | history)
    except (OSError, ValueError, OverflowError, RecursionError):
        return None
    if not current <= counts.keys():
        return None
    result = {'session_id': session_id, 'turn_id': turn_id, 'user_turns': user_turns, 'tools': tools}
    for bucket in ('input_tokens', 'output_tokens', 'cache_read', 'cache_write'):
        if all(bucket in counts[key] for key in current):
            result[bucket] = sum(counts[key][bucket] for key in current)
    result['total_tokens'] = result['input_tokens'] + result['output_tokens']
    if history and history <= counts.keys():
        result['session_tokens'] = sum(counts[k]['input_tokens'] + counts[k]['output_tokens'] for k in history)
    return result


def task_context(payload: dict, turn_id: str) -> str | None:
    """Return bounded original user text only for the identified prompt at this root stop."""
    if not _identifier(turn_id):
        return None
    task = None
    matches = 0
    try:
        for event in _root_events(payload):
            if event.get('type') != 'user.message':
                continue
            data = event['data']
            task = None
            if (data.get('messageId') or event.get('id')) != turn_id:
                continue
            matches += 1
            content = data.get('content')
            if isinstance(content, str) and _user_authored(data):
                task = content[:4000].strip()
    except (OSError, ValueError, OverflowError, RecursionError):
        return None
    return task if matches == 1 and task else None
