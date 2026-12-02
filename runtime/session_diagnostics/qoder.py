"""Read native usage from the exact Qoder transcript named by its Stop hook."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterator


def _identifier(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.:-]+', value) is not None


def _count(value: object) -> bool:
    return type(value) is int and value >= 0


def _child(event: dict) -> bool:
    return any(event.get(key) for key in ('isSidechain', 'agentId', 'agent_id', 'parent_agent_id', 'parent_tool_use_id'))


def _human_origin(event: dict) -> bool:
    origin = event.get('origin')
    return 'origin' not in event or (isinstance(origin, dict) and origin.get('kind') == 'human')


def _counts(usage: object) -> dict[str, int]:
    if not isinstance(usage, dict):
        return {}
    buckets = {}
    if 'promptTokenCount' in usage or 'candidatesTokenCount' in usage:
        # Native Gemini totals include both cached prompt and thinking tokens.
        inputs, outputs = usage.get('promptTokenCount'), usage.get('candidatesTokenCount')
        if not _count(inputs) or not _count(outputs):
            return {}
        total = usage.get('totalTokenCount')
        thoughts = usage.get('thoughtsTokenCount', 0)
        if not _count(thoughts) or (total is not None and not _count(total)):
            return {}
        if total is None or (total > 0 and total != inputs + outputs) or (total == 0 and outputs == 0):
            outputs += thoughts
        if total and total != inputs + outputs:
            return {}
        if 'cachedContentTokenCount' in usage:
            buckets['cache_read'] = usage['cachedContentTokenCount']
    elif 'prompt_tokens' in usage or 'completion_tokens' in usage:
        # OpenAI prompt/completion counts already include cache and reasoning.
        inputs, outputs = usage.get('prompt_tokens'), usage.get('completion_tokens')
        details = usage.get('prompt_tokens_details')
        if isinstance(details, dict) and 'cached_tokens' in details:
            buckets['cache_read'] = details['cached_tokens']
    else:
        # Qoder's Anthropic-style counters separate fresh, cached and written input.
        inputs, outputs = usage.get('input_tokens'), usage.get('output_tokens')
        if 'cache_read_input_tokens' in usage:
            buckets['cache_read'] = usage['cache_read_input_tokens']
        if 'cache_creation_input_tokens' in usage:
            buckets['cache_write'] = usage['cache_creation_input_tokens']
        cache = usage.get('cache_creation')
        if isinstance(cache, dict) and 'ephemeral_1h_input_tokens' in cache:
            one_hour = cache['ephemeral_1h_input_tokens']
            if not _count(one_hour) or not _count(buckets.get('cache_write', 0)):
                return {}
            buckets['cache_write'] = max(buckets.get('cache_write', 0), one_hour)
        if not _count(inputs) or not all(_count(amount) for amount in buckets.values()):
            return {}
        inputs += sum(buckets.values())
    if not all(_count(value) for value in (inputs, outputs, *buckets.values())):
        return {}
    if sum(buckets.values()) > inputs:
        return {}
    # Managed models can replace usage with credits or all-zero placeholders.
    return dict(buckets, input_tokens=inputs, output_tokens=outputs) if inputs + outputs else {}


def _messages(payload: dict) -> Iterator[tuple[str, dict, dict, list]]:
    session_id, source = payload.get('session_id'), payload.get('transcript_path')
    if (payload.get('stop_hook_active') or payload.get('hook_event_name', 'Stop') != 'Stop'
            or payload.get('status', 'completed') != 'completed' or _child(payload)
            or payload.get('isReplay') or not _human_origin(payload)):
        raise ValueError('Expected initial root Stop event')
    if not _identifier(session_id) or not isinstance(source, str) or not source:
        raise ValueError('Missing transcript identity')
    if payload.get('sessionId', session_id) != session_id:
        raise ValueError('Conflicting Stop session identity')
    path = Path(source)
    if (path.suffix != '.jsonl' or not path.is_absolute() or not path.is_file()
            or path.resolve().parent.name == 'subagents'):
        raise ValueError('Invalid transcript path')
    matches_session = path.stem == session_id
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            if not line.strip():
                continue
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError('Invalid transcript record')
            identities = [event[key] for key in ('sessionId', 'session_id') if key in event]
            if any(identity != session_id for identity in identities):
                raise ValueError('Transcript session mismatch')
            if identities:
                matches_session = True
            kind = event.get('type')
            if _child(event):
                continue
            if kind in ('user', 'result') and (event.get('isReplay') or not _human_origin(event)):
                # These can trigger their own response, making an earlier human task stale.
                yield 'unattributed', event, {}, []
                continue
            if kind == 'result' and (event.get('subtype') != 'success' or event.get('is_error')):
                yield 'unattributed', event, {}, []
                continue
            if kind not in ('user', 'assistant') or event.get('isReplay'):
                continue
            message = event.get('message')
            if not isinstance(message, dict) or message.get('role', kind) != kind:
                raise ValueError('Invalid transcript message')
            content = message.get('content')
            blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
            if kind == 'user':
                results = [b for b in blocks if b.get('type') == 'tool_result']
                if results:
                    yield 'tool_result', event, message, results
                    continue
                if event.get('isSynthetic') or event.get('isMeta'):
                    continue
            yield kind, event, message, blocks
    if not matches_session:
        raise ValueError('Unconfirmed transcript session')


def _usage_buckets(fragments: list) -> dict:
    # Link message and request IDs even if the record containing both arrives last.
    requests = {}
    messages = {}
    for message_id, request_id, _ in fragments:
        if message_id and request_id:
            if (requests.setdefault(message_id, request_id) != request_id
                    or messages.setdefault(request_id, message_id) != message_id):
                return {}
    responses = {}
    unmatched_message = unmatched_request = False
    for message_id, request_id, snapshot in fragments:
        if not message_id and not request_id:
            return {}
        if message_id and message_id not in requests:
            unmatched_message = True
        if request_id and request_id not in messages:
            unmatched_request = True
        key = (message_id or messages.get(request_id), request_id or requests.get(message_id))
        previous = responses.setdefault(key, {})
        if snapshot:
            if any(snapshot[bucket] < previous[bucket] for bucket in previous.keys() & snapshot.keys()):
                return {}
            responses[key] = snapshot
    # An unlinked message ID and request ID may refer to the same model call.
    if (unmatched_message and unmatched_request) or not responses or not all(responses.values()):
        return {}
    keys = ('input_tokens', 'output_tokens', 'cache_read', 'cache_write')
    return {key: sum(c[key] for c in responses.values()) for key in keys
            if all(key in c for c in responses.values())}


def _evidence(payload: dict) -> dict | None:
    turn_id = None
    user_turns = 0
    history_tokens: int | None = 0
    fragments = []
    calls: dict[str, dict] = {}
    for kind, event, message, blocks in _messages(payload):
        if kind == 'tool_result':
            for block in blocks:
                call_id = block.get('tool_use_id')
                if _identifier(call_id) and call_id in calls:
                    calls[call_id]['completed'] = True
                    failed = block.get('is_error', False)
                    calls[call_id]['failed'] = failed if type(failed) is bool else None
            continue
        if kind in ('user', 'unattributed'):
            if kind == 'unattributed':
                history_tokens = None
            elif history_tokens is not None and (user_turns or fragments):
                prior = _usage_buckets(fragments)
                if turn_id and prior:
                    history_tokens += prior['input_tokens'] + prior['output_tokens']
                else:
                    history_tokens = None
            turn_id = event.get('uuid') if kind == 'user' else None
            user_turns += int(kind == 'user')
            fragments.clear()
            calls.clear()
            continue

        if event.get('isApiErrorMessage') or message.get('model') == '<synthetic>':
            continue
        message_id = message.get('id')
        request_id = event.get('requestId', event.get('request_id'))
        if (message_id is not None and not _identifier(message_id)
                or request_id is not None and not _identifier(request_id)
                or event.get('request_id', request_id) != request_id):
            message_id = request_id = None
        fragments.append((message_id, request_id, _counts(message.get('usage'))))
        for block in blocks:
            if block.get('type') != 'tool_use':
                continue
            call_id, name = block.get('id'), block.get('name')
            if not _identifier(call_id) or not _identifier(name):
                continue
            call = calls.setdefault(call_id, {'name': name, 'completed': False, 'failed': None})
            if 'input' in block:
                arguments = json.dumps([name, block['input']], sort_keys=True, separators=(',', ':'))
                call['signature'] = hashlib.sha256(arguments.encode()).hexdigest()

    if not _identifier(turn_id) or payload.get('turn_id', turn_id) != turn_id:
        return None
    buckets = _usage_buckets(fragments)
    if not buckets:
        return None
    total = buckets['input_tokens'] + buckets['output_tokens']
    result = {'session_id': payload['session_id'], 'turn_id': turn_id, 'total_tokens': total,
              'user_turns': user_turns, 'tools': list(calls.values()), **buckets}
    if history_tokens is not None:
        result['session_tokens'] = history_tokens + total
    return result


def collect(payload: dict) -> dict | None:
    """Return count and tool metadata for the final human turn with native counts."""
    try:
        return _evidence(payload)
    except (OSError, ValueError, RecursionError):
        return None


def turn_boundary(payload: dict) -> tuple[str, int] | None:
    """Identify the final human turn when a managed model hides its usage."""
    seen = set()
    turn_id = None
    try:
        for kind, event, _, _ in _messages(payload):
            if kind == 'unattributed':
                turn_id = None
            elif kind == 'user':
                turn_id = event.get('uuid')
                if not _identifier(turn_id) or turn_id in seen:
                    return None
                seen.add(turn_id)
    except (OSError, ValueError, RecursionError):
        return None
    if turn_id and payload.get('turn_id', turn_id) == turn_id:
        return turn_id, len(seen)
    return None


def task_context(payload: dict, turn_id: str) -> str | None:
    """Recheck the final human turn before disclosing its bounded text for review."""
    if not _identifier(turn_id) or payload.get('turn_id', turn_id) != turn_id:
        return None
    matches = 0
    task = None
    try:
        for kind, event, message, blocks in _messages(payload):
            if kind not in ('user', 'unattributed'):
                continue
            task = None
            if kind != 'user' or event.get('uuid') != turn_id:
                continue
            matches += 1
            content = message.get('content')
            if isinstance(content, str):
                task = content[:4000].strip()
            else:
                task = ''
                for block in blocks:
                    if block.get('type') == 'text' and isinstance(block.get('text'), str):
                        text = block['text'][:4000 - len(task)]
                        task = (task + '\n' + text if task else text)[:4000]
                        if len(task) == 4000:
                            break
                task = task.strip()
    except (OSError, ValueError, RecursionError):
        return None
    return task if matches == 1 and task else None
