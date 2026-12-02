"""Read turn evidence and separately requested user context from the exact Codex rollout."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any, TextIO


_ID = re.compile(r'[A-Za-z0-9_.:-]+')
_START = ('task_started', 'turn_started')
_COMPLETE = ('task_complete', 'turn_complete', 'turn_completed')
_CALL = ('function_call', 'custom_tool_call')


def _rollout_path(payload: dict, session_id: str) -> Path | None:
    supplied = payload.get('transcript_path')
    if supplied is not None:
        if isinstance(supplied, str) and Path(supplied).is_absolute():
            return Path(supplied)
        return None
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    names = re.compile(
        r'rollout-(?:\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-)?'
        + re.escape(session_id) + r'\.jsonl'
    )
    matches = (path for root in ('sessions', 'archived_sessions')
               for path in (home / root).rglob(f'*{session_id}.jsonl')
               if names.fullmatch(path.name))
    first = next(matches, None)
    return first if next(matches, None) is None else None


def _counts(raw: object) -> dict[str, int]:
    if not isinstance(raw, dict):
        raise ValueError('Missing cumulative counters')
    counts = {
        'input_tokens': raw.get('input_tokens'),
        'output_tokens': raw.get('output_tokens'),
        'cache_read': raw.get('cached_input_tokens', 0),
        'cache_write': raw.get('cache_write_input_tokens', 0),
    }
    reasoning = raw.get('reasoning_output_tokens', 0)
    if any(type(number) is not int or number < 0 for number in (*counts.values(), reasoning)):
        raise ValueError('Invalid token counter')
    if (counts['cache_read'] + counts['cache_write'] > counts['input_tokens']
            or reasoning > counts['output_tokens']):
        raise ValueError('Overlapping token buckets exceed their parent counter')
    return counts


def _tool_failure(output: object) -> bool | None:
    if isinstance(output, str):
        try:
            output = json.loads(output)
        except ValueError:
            # Inspect the command wrapper's header, never match a line in command stdout.
            header = re.split(r'\n(?:Final output|Output):\s*\n', output, maxsplit=1)[0]
            if header == output or not header.startswith(('Chunk ID:', 'Wall time:', 'Process exited')):
                return None
            code = re.search(r'(?m)^Process exited with code (-?\d+)[.!]?$', header)
            return int(code[1]) != 0 if code else None
    if isinstance(output, dict):
        flags = (output.get('isError'), output.get('is_error'))
        if any(flag is True for flag in flags) or output.get('status') in ('failed', 'error'):
            return True
        if type(output.get('exit_code')) is int:
            return output['exit_code'] != 0
        if any(flag is False for flag in flags) or output.get('status') in ('completed', 'success', 'ok'):
            return False
    return None


def _tool_event(calls: dict, item: dict) -> None:
    kind = item.get('type')
    call_id = item.get('call_id')
    if not isinstance(call_id, str) or not call_id:
        return
    if kind in _CALL:
        name = item.get('name')
        if not isinstance(name, str) or not _ID.fullmatch(name):
            return
        if call_id in calls:
            raise ValueError('Ambiguous tool call identity')
        record = {'name': name, 'failed': None}
        arguments = item.get('arguments' if kind == 'function_call' else 'input')
        if arguments is not None:
            if kind == 'function_call' and isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    pass
            signature = json.dumps([item.get('namespace'), name, arguments], sort_keys=True, separators=(',', ':'))
            record['signature'] = hashlib.sha256(signature.encode()).hexdigest()
        calls[call_id] = record
    elif kind in ('function_call_output', 'custom_tool_call_output') and call_id in calls:
        call = calls[call_id]
        call['completed'] = True
        if call['failed'] is None:
            call['failed'] = _tool_failure(item.get('output'))


def _user_text(item: dict, paginated: bool) -> str | None:
    if paginated:
        content = item['item'].get('content')
        if not isinstance(content, list):
            return None
        text = '\n'.join(block['text'] for block in content if isinstance(block, dict)
                         and block.get('type') == 'text' and isinstance(block.get('text'), str))
    else:
        text = item.get('message')
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    return text if len(text) <= 4000 else text[:3999] + '…'


def _observe(stream: TextIO, session_id: str, turn_id: str, *, task_only: bool) -> dict | None:
    header = json.loads(stream.readline())
    if not isinstance(header, dict) or header.get('type') != 'session_meta':
        return None
    meta = header.get('payload')
    if (not isinstance(meta, dict) or not isinstance(meta.get('id'), str)
            or meta.get('session_id', meta['id']) != session_id):
        return None
    source = meta.get('source')
    if (meta.get('parent_thread_id') or source == 'subagent'
            or isinstance(source, dict) and 'subagent' in source):
        return None

    origin_known = not (meta.get('forked_from_id') or meta.get('history_base'))
    active_turn = None
    user_turns = 0
    has_user = False
    task = None
    cumulative = None
    legacy_reset = False
    baseline = None
    turn_counts = thread_counts = None
    seen_usage = False
    calls: dict[str, dict[str, Any]] = {}
    for line in stream:
        event = json.loads(line)
        if not isinstance(event, dict) or not isinstance(event.get('payload'), dict):
            return None
        category = event.get('type')
        item = event['payload']
        kind = item.get('type') if category == 'event_msg' else None
        if category == 'session_meta':
            # Copied ancestor rollouts can contain multiple headers and cumulative histories.
            return None
        if category == 'compacted' and not user_turns:
            origin_known = False
        if kind in _START:
            if active_turn == turn_id:
                return None  # Another turn has started since this Stop was dispatched.
            if origin_known and active_turn is None and not user_turns and cumulative is None:
                baseline = _counts({'input_tokens': 0, 'output_tokens': 0})
            else:
                # A turn without a sample may have spent unrecorded tokens.
                baseline = cumulative if seen_usage else None
            active_turn = item.get('turn_id')
            has_user = seen_usage = False
            continue
        completed_item = None
        if (kind == 'item_completed' and item.get('turn_id') == active_turn
                and item.get('thread_id') == meta['id'] and isinstance(item.get('item'), dict)):
            completed_item = item['item']
        paginated_user = completed_item is not None and completed_item.get('type') == 'UserMessage'
        if kind == 'user_message' or paginated_user:
            if task_only and active_turn == turn_id:
                # A second submission can steer the same native turn toward a different goal.
                if has_user:
                    return None
                task = _user_text(item, paginated_user)
            if not has_user:
                user_turns += 1
                has_user = True
                if seen_usage:
                    baseline = cumulative
                seen_usage = False
            continue
        if category == 'turn_context' and item.get('turn_id') not in (None, active_turn):
            return None
        if kind == 'turn_aborted' or (kind in _COMPLETE and item.get('error') is not None):
            if active_turn == turn_id and item.get('turn_id', active_turn) == active_turn:
                return None
        if task_only:
            continue
        if kind == 'token_count' and item.get('info') is not None:
            info = item['info']
            if not isinstance(info, dict):
                return None
            sample = _counts(info.get('total_token_usage'))
            if cumulative and any(sample[k] < previous for k, previous in cumulative.items()):
                # A reset breaks legacy cumulative attribution; native turn records stand alone.
                legacy_reset = True
            cumulative = sample
            seen_usage = True
        if active_turn != turn_id or not has_user:
            continue
        if category == 'token_usage_record':
            if (item.get('turn_id') != turn_id or item.get('session_id') != session_id
                    or item.get('thread_id') != meta.get('id')):
                return None
            turn_counts = _counts(item.get('turn_token_usage'))
            thread_counts = _counts(item.get('thread_token_usage'))
            if any(turn_counts[k] > thread_counts[k] for k in turn_counts):
                return None
        if category == 'response_item':
            _tool_event(calls, item)
        elif completed_item and completed_item.get('type') == 'CommandExecution':
            call_id = completed_item.get('id')
            status = completed_item.get('status')
            if isinstance(call_id, str) and call_id in calls and status in ('completed', 'failed', 'declined'):
                calls[call_id]['failed'] = status != 'completed'
        elif kind == 'exec_command_end' and isinstance(item.get('call_id'), str):
            call = calls.get(item['call_id'])
            if call is not None and type(item.get('exit_code')) is int:
                call['failed'] = item['exit_code'] != 0

    if active_turn != turn_id or not has_user:
        return None
    if task_only:
        return {'task': task} if task is not None else None
    if turn_counts is None:
        if legacy_reset or not seen_usage or baseline is None or cumulative is None:
            return None
        turn_counts = {key: cumulative[key] - previous for key, previous in baseline.items()}
        if turn_counts['cache_read'] + turn_counts['cache_write'] > turn_counts['input_tokens']:
            return None
        thread_counts = cumulative
    if thread_counts is None:
        return None
    evidence = {
        'session_id': session_id, 'turn_id': turn_id, **turn_counts,
        'total_tokens': turn_counts['input_tokens'] + turn_counts['output_tokens'],
        'tools': list(calls.values()),
    }
    if origin_known:
        evidence['session_tokens'] = thread_counts['input_tokens'] + thread_counts['output_tokens']
        evidence['user_turns'] = user_turns
    return evidence


def _read_stop(payload: dict, *, task_only: bool) -> dict | None:
    session_id = payload.get('session_id')
    turn_id = payload.get('turn_id')
    if not all(isinstance(value, str) and _ID.fullmatch(value) for value in (session_id, turn_id)):
        return None
    if (payload.get('hook_event_name', 'Stop') != 'Stop' or payload.get('stop_hook_active')
            or payload.get('agent_id') or payload.get('agent_type')
            or payload.get('status', 'completed') != 'completed'):
        return None
    try:
        path = _rollout_path(payload, session_id)
        if path is None or not path.is_file():
            return None
        with path.open(encoding='utf-8') as stream:
            return _observe(stream, session_id, turn_id, task_only=task_only)
    except (OSError, ValueError, RecursionError):
        # The gate is optional; no partial estimate or private decoder error escapes it.
        return None


def collect(payload: dict) -> dict | None:
    """Return attributable usage only for the active root Stop; unusable evidence is a no-op."""
    return _read_stop(payload, task_only=False)


def task_context(payload: dict, turn_id: str) -> str | None:
    """After a threshold hit, read just the unambiguous user task for the still-current turn."""
    if payload.get('turn_id') != turn_id:
        return None
    result = _read_stop(payload, task_only=True)
    return result['task'] if result else None
