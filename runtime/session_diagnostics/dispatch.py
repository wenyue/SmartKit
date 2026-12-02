#!/usr/bin/env python
"""Check a completed turn and deliver its report through the host's Stop contract."""

from __future__ import annotations

import argparse
from collections import Counter
import importlib
import json
import os
import shlex
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from session_diagnostics import provider, report, state, finish


THRESHOLD = 10_000_000


def _chinese():
    for key in ('LC_ALL', 'LC_MESSAGES', 'LANG', 'LANGUAGE'):
        if os.environ.get(key):
            return os.environ[key].lower().startswith('zh')
    return False


def _completed(client, payload):
    if payload.get('stop_hook_active') or payload.get('agent_id') or payload.get('agentId'):
        return False
    if client == 'cursor':
        return payload.get('status') == 'completed' and payload.get('loop_count', 0) == 0
    if client == 'copilot':
        return payload.get('stopReason', payload.get('stop_reason')) == 'end_turn'
    return payload.get('status', 'completed') == 'completed'


def _observations(evidence, counts):
    facts = {k: v for k, v in counts.items() if k not in ('turn_id', 'captured_at')}
    if 'tools' in evidence:
        tools = evidence['tools']
        frequencies = Counter(t['signature'] for t in tools if t.get('signature'))
        failures = Counter(t['signature'] for t in tools if t.get('signature') and t.get('failed') is True)
        facts.update(
            observed_tool_calls=len(tools),
            distinct_tool_names=len({t['name'] for t in tools}),
            max_identical_calls=max(frequencies.values(), default=0),
            max_identical_failures=max(failures.values(), default=0),
        )
    return facts


def _handoff(client, adapter, payload, evidence, counts):
    # Read the instructions and evidence before reserving the one-time native continuation.
    prompt = (Path(__file__).parent / 'prompts' / 'review.md').read_text(encoding='utf-8').strip()
    task = adapter.task_context(payload, evidence['turn_id'])
    chinese = _chinese() or bool(task and any('\u4e00' <= char <= '\u9fff' for char in task))
    ticket = state.prepare_review(client, evidence['session_id'], evidence['turn_id'], counts,
                                  has_task=bool(task), chinese=chinese)
    if not ticket:
        return ''
    packet = {'ticket': ticket, 'turn_id': evidence['turn_id'], 'has_task': bool(task),
              'observations': _observations(evidence, counts)}
    command = _command(ticket, 'VERDICT', 'REASON')
    return prompt + '\n\n' + json.dumps(packet, ensure_ascii=True) + '\n\n' + command


def _command(ticket, verdict, reason):
    helper = str(Path(__file__).resolve().with_name('finish.py'))
    quoted = "'" + helper.replace("'", "''") + "'" if os.name == 'nt' else shlex.quote(helper)
    return f'python {quoted} {ticket} {verdict} {reason}'


def _submitted_verdict(client, payload):
    if any(payload.get(key) for key in ('agent_id', 'agentId', 'agent_type', 'parent_conversation_id',
                                        'parent_agent_id', 'parentAgentId', 'parentToolCallId', 'parent_tool_use_id')):
        return None
    event = payload.get('hook_event_name', payload.get('hookEventName'))
    if event not in (None, 'PostToolUse', 'postToolUse'):
        return None
    name = payload.get('tool_name', payload.get('toolName'))
    if name not in ('Bash', 'Shell', 'bash', 'powershell', 'exec_command'):
        return None
    arguments = payload.get('tool_input', payload.get('toolArgs'))
    if client == 'copilot' and isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError:
            return None
    if not isinstance(arguments, dict):
        return None
    command = arguments.get('command', arguments.get('cmd'))
    if not isinstance(command, str) or 'finish.py' not in command:
        return None
    parts = command.strip().rsplit(' ', 3)
    if len(parts) != 4:
        return None
    _, ticket, verdict, reason = parts
    if (len(ticket) != 32 or reason not in finish.REASONS.get(verdict, ())
            or command.strip() != _command(ticket, verdict, reason)):
        return None
    result = payload.get('tool_response', payload.get('tool_output', payload.get('toolResult', payload.get('tool_result'))))
    if client == 'cursor' and isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError:
            return None
    if isinstance(result, dict):
        status = result.get('resultType', result.get('result_type', 'success'))
        if result.get('exitCode', 0) != 0 or status != 'success':
            return None
        if client == 'copilot':
            result = result.get('textResultForLlm', result.get('text_result_for_llm'))
        else:
            result = result.get('stdout', result.get('output'))
    marker = f'SMARTKIT_REVIEW_RESULT {ticket} {verdict} {reason}'
    if not isinstance(result, str) or marker not in result.splitlines():
        return None
    return ticket, verdict, reason


def _post_tool(client, payload):
    verdict = _submitted_verdict(client, payload)
    if verdict is None:
        if client == 'cursor':
            from session_diagnostics import cursor
            cursor.record_tool(payload)
        return {}
    if client == 'cursor':
        session_id = payload.get('conversation_id')
    elif client == 'copilot':
        session_id = payload.get('sessionId', payload.get('session_id'))
    else:
        session_id = payload.get('session_id')
    if not session_id or any(payload[key] != session_id for key in ('session_id', 'sessionId', 'conversation_id')
                             if key in payload):
        return {}
    message = finish.complete(*verdict, client=client, session_id=session_id)
    if not message:
        return {}
    if client == 'copilot':
        return {'additionalContext': message}
    if client == 'cursor':
        return {'additional_context': message}
    return {'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': message}}


def check_stop(client, payload):
    adapter = importlib.import_module('session_diagnostics.' + client)
    session_id = payload.get('session_id') or payload.get('sessionId') or payload.get('conversation_id')
    if not _completed(client, payload):
        return ''
    evidence = adapter.collect(payload)
    if client == 'cursor':
        order = adapter.stop_order(payload)
    elif client == 'copilot':
        order = payload.get('timestamp')
    else:
        order = evidence.get('user_turns') if evidence else None
    if evidence is None:
        if client != 'codex' and isinstance(session_id, str) and session_id:
            turn_id = payload.get('generation_id')
            if client == 'qoder':
                boundary = adapter.turn_boundary(payload)
                if boundary:
                    turn_id, order = boundary
            state.remember(client, session_id, None, turn_id=turn_id, order=order)
        return ''
    counts = report.counters(evidence)
    if client != 'codex':
        if state.remember(client, evidence['session_id'], counts, order=order) is False:
            return ''
    if counts['total_tokens'] <= THRESHOLD:
        return ''
    return _handoff(client, adapter, payload, evidence, counts)


def deliver(client, message, restoration):
    if not message:
        return restoration
    field = 'followup_message' if client == 'cursor' else 'reason'
    combined = restoration.get(field, '')
    combined = combined + '\n\n' + message if combined else message
    if client == 'cursor':
        return {field: combined}
    return {'decision': 'block', field: combined}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--harness', required=True, choices=provider.SUPPORTED_CLIENTS)
    parser.add_argument('--event', required=True, choices=('stop', 'tool', 'prompt'))
    args = parser.parse_args(argv)
    restore = {}
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            return 0
        if args.event == 'tool':
            reply = _post_tool(args.harness, payload)
            if reply:
                print(json.dumps(reply, ensure_ascii=True))
            return 0
        if args.event == 'prompt':
            if args.harness == 'cursor':
                from session_diagnostics import cursor
                try:
                    cursor.record_prompt(payload)
                finally:
                    print(json.dumps({'continue': True}))
            return 0
        if args.harness in ('copilot', 'cursor'):
            from rules.dispatch import RuleConfigError, delivery, plugin_root
            try:
                restore = delivery(plugin_root(), payload, 'stop', args.harness)
            except RuleConfigError as error:
                print(f'ERROR: {error}', file=sys.stderr)
                return 2
        try:
            message = check_stop(args.harness, payload)
        finally:
            if args.harness == 'cursor':
                from session_diagnostics import cursor
                try:
                    cursor.discard_tools(payload)
                except (OSError, sqlite3.Error):
                    # Expiry handles leftover metadata. Keep any already-produced report.
                    pass
    except (OSError, ValueError, RecursionError, sqlite3.Error):
        # An optional diagnostic must not expose private decoder errors or lose Rule delivery.
        message = ''
    if args.harness == 'qoder' and message:
        # Qoder CLI injects stderr as a continuation on Stop exit 2.
        print(message, file=sys.stderr)
        return 2
    reply = deliver(args.harness, message, restore)
    if reply:
        print(json.dumps(reply, ensure_ascii=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
