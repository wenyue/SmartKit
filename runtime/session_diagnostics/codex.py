"""Read turn usage and tool outcomes from the exact Codex rollout."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any, TextIO


_ID = re.compile(r'[A-Za-z0-9_.:-]+')
_START = ('task_started', 'turn_started')
_COMPLETE = ('task_complete', 'turn_complete', 'turn_completed')
_CALL = ('function_call', 'custom_tool_call')
_NATIVE_CALL = ('web_search_call', 'image_generation_call', 'tool_search_call', 'local_shell_call')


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
    }
    # Older rollouts can omit cache writes even when the provider performed them.
    if 'cache_write_input_tokens' in raw:
        counts['cache_write'] = raw['cache_write_input_tokens']
    if 'cached_input_tokens' in raw:
        counts['cache_read'] = raw['cached_input_tokens']
    reasoning = raw.get('reasoning_output_tokens', 0)
    if any(type(number) is not int or number < 0 for number in (*counts.values(), reasoning)):
        raise ValueError('Invalid token counter')
    if (counts.get('cache_read', 0) + counts.get('cache_write', 0) > counts['input_tokens']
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


def _tool_event(calls: dict, item: dict) -> bool:
    """Return whether this response item is covered by the tool counters."""
    kind = item.get('type')
    if kind in _NATIVE_CALL:
        status = item.get('status')
        if status == 'in_progress':
            return True
        if status not in ('completed', 'failed'):
            return False
        call_id = item.get('call_id') or item.get('id')
        if call_id is None:
            # Standalone hosted results can omit their ID. Integer keys cannot
            # collide with the string IDs used for paired calls.
            call_id = len(calls)
        elif not isinstance(call_id, str) or not call_id:
            return False
        calls[call_id] = {'completed': True, 'failed': status == 'failed'}
        return True
    if kind not in (*_CALL, 'function_call_output', 'custom_tool_call_output'):
        return kind in ('message', 'reasoning', 'additional_tools', 'compaction',
                        'configuration_update', 'compaction_trigger', 'context_compaction')
    call_id = item.get('call_id')
    if not isinstance(call_id, str) or not call_id:
        return False
    if kind in _CALL:
        if call_id in calls:
            return False
        calls[call_id] = {'failed': None}
    else:
        call = calls.get(call_id)
        if call is None:
            return False
        call['completed'] = True
        if call['failed'] is None:
            call['failed'] = _tool_failure(item.get('output'))
    return True


def _observe(stream: TextIO, session_id: str, turn_id: str) -> dict | None:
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
    cumulative = None
    legacy_reset = False
    baseline = None
    turn_counts = thread_counts = None
    seen_usage = False
    calls: dict[str | int, dict[str, Any]] = {}
    tools_covered = True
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
                baseline = dict(input_tokens=0, output_tokens=0, cache_read=0, cache_write=0)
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
        if kind == 'token_count' and item.get('info') is not None:
            info = item['info']
            if not isinstance(info, dict):
                return None
            sample = _counts(info.get('total_token_usage'))
            if cumulative and any(sample[k] < cumulative[k] for k in sample.keys() & cumulative.keys()):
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
            if any(turn_counts[k] > thread_counts[k] for k in turn_counts.keys() & thread_counts.keys()):
                return None
        if category == 'response_item':
            if not _tool_event(calls, item):
                tools_covered = False
        elif completed_item and completed_item.get('type') == 'CommandExecution':
            call_id = completed_item.get('id')
            status = completed_item.get('status')
            if not isinstance(call_id, str) or call_id not in calls:
                tools_covered = False
            elif status in ('completed', 'failed', 'declined'):
                calls[call_id]['failed'] = status != 'completed'
        elif kind == 'exec_command_end' and isinstance(item.get('call_id'), str):
            call = calls.get(item['call_id'])
            if call is None:
                tools_covered = False
            elif type(item.get('exit_code')) is int:
                call['failed'] = item['exit_code'] != 0

    if active_turn != turn_id or not has_user:
        return None
    if turn_counts is None:
        if legacy_reset or not seen_usage or baseline is None or cumulative is None:
            return None
        turn_counts = {key: cumulative[key] - baseline[key] for key in cumulative.keys() & baseline.keys()}
        if (any(value < 0 for value in turn_counts.values())
                or turn_counts.get('cache_read', 0) + turn_counts.get('cache_write', 0) > turn_counts['input_tokens']):
            return None
        thread_counts = cumulative
    if thread_counts is None:
        return None
    evidence = {
        'session_id': session_id, 'turn_id': turn_id, **turn_counts,
        'total_tokens': turn_counts['input_tokens'] + turn_counts['output_tokens'],
    }
    evidence['tools'] = list(calls.values())
    if not tools_covered:
        evidence['tools_partial'] = True
    if origin_known:
        evidence['session_tokens'] = thread_counts['input_tokens'] + thread_counts['output_tokens']
        evidence['user_turns'] = user_turns
    return evidence


def collect(payload: dict) -> dict | None:
    """Collect attributable usage for the active root Stop."""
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
            return _observe(stream, session_id, turn_id)
    except (OSError, ValueError, RecursionError):
        # The gate is optional; no partial estimate or private decoder error escapes it.
        return None
