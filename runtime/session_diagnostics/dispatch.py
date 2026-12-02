#!/usr/bin/env python
"""Check a completed turn and deliver its report through the host's Stop contract."""

from __future__ import annotations

import argparse
from collections import Counter
import importlib
import json
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from session_diagnostics import provider, report, reviewer, state


THRESHOLD = 10_000_000
MESSAGES = {
    'review_not_configured': ('The read-only review endpoint and model must be configured.',
                              '需要先配置只读评审模型及其端点。'),
    'review_unavailable': ('The reviewer did not return a usable decision.', '本次未取得有效的模型评审结果。'),
    'missing_task': ('The triggering user task could not be attributed to this turn.', '无法将用户任务准确归属到这一轮。'),
    'insufficient_evidence': ('The available observations cannot establish whether this usage was reasonable.',
                              '现有记录不足以判断这次消耗是否合理。'),
    'failed_retries': ('The reviewer identified repeated failed attempts in relation to the task.',
                       '评审结合本轮任务，发现重复失败的尝试造成了额外消耗。'),
    'redundant_work': ('The reviewer identified repeated work beyond what the task required.',
                       '评审发现本轮重复执行了超出任务所需的工作。'),
    'disproportionate_work': ('The reviewer judged the observed work disproportionate to the assignment.',
                              '评审认为，本轮任务范围不足以解释实际消耗。'),
}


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


def _diagnose(client, task, evidence, counts, chinese):
    facts = _observations(evidence, counts)
    if task and any('\u4e00' <= char <= '\u9fff' for char in task):
        chinese = True
    verdict, reason = reviewer.review(task, facts)
    if verdict == 'reasonable':
        return ''
    explanation = MESSAGES[reason][int(chinese)]
    if verdict == 'inconclusive':
        return (f"末轮消耗 {counts['total_tokens']:,} token，诊断证据不足。" if chinese else
                f"Turn diagnosis inconclusive ({counts['total_tokens']:,} tokens). ") + explanation

    try:
        result = provider.acquire_tokscale_evidence(client, evidence['session_id'], None, None)
        session = report.session_counts(result['rows'])
    except (provider.UsageError, OSError, ValueError, OverflowError, RecursionError):
        result = {'rows': [], 'outcome': 'failed'}
        session = {}
    if not session and 'session_tokens' in counts:
        session['total_tokens'] = counts['session_tokens']
    if 'completed_tools' in counts and 'failed_tools' in counts:
        completed, failed = counts['completed_tools'], counts['failed_tools']
        explanation += (f' 已观察到 {completed:,} 次完成的工具调用，其中 {failed:,} 次失败。' if chinese else
                        f' Of {completed:,} observed completed tool calls, {failed:,} failed.')
    if not result['rows']:
        if result['outcome'] == 'failed':
            explanation += ' Tokscale 取价失败。' if chinese else ' The Tokscale lookup failed.'
        else:
            explanation += ' Tokscale 没有可归属到该会话的费用。' if chinese else ' Tokscale returned no matching session cost.'
    title = '本轮 token 消耗异常。' if chinese else 'Abnormal token use in the completed turn.'
    return report.render(counts, session, title, explanation, chinese=chinese)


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
    key = (client, evidence['session_id'], evidence['turn_id'])
    if client != 'codex':
        if state.remember(client, evidence['session_id'], counts, order=order) is False:
            return ''
    message = ''
    if counts['total_tokens'] > THRESHOLD:
        # Freeze context before the winning Stop can clean up the turn's prompt binding.
        task = adapter.task_context(payload, evidence['turn_id'])
        if state.claim(*key):
            message = _diagnose(client, task, evidence, counts, _chinese())
    return message


def deliver(client, message, restoration):
    if not message:
        return restoration
    if client in ('codex', 'qoder'):
        return {'systemMessage': message}
    # These two Stop APIs expose reports through a single continuation.
    # Preserve a pending Rule restoration in the same response.
    field = 'followup_message' if client == 'cursor' else 'reason'
    parts = [restoration[field]] if restoration.get(field) else []
    parts.append('Present the following completed session diagnostic in the user’s language. '
                 'Do not run the diagnosis again.\n\n' + message)
    reply = {field: '\n\n'.join(parts)}
    if client == 'copilot':
        reply['decision'] = 'block'
    return reply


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
        if args.event != 'stop':
            if args.harness == 'cursor':
                from session_diagnostics import cursor
                if args.event == 'tool':
                    cursor.record_tool(payload)
                else:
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
    reply = deliver(args.harness, message, restore)
    if reply:
        print(json.dumps(reply, ensure_ascii=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
