#!/usr/bin/env python
"""Check a completed turn and deliver its report through the host's Stop contract."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from session_diagnostics import provider, report, state


THRESHOLD = 20_000_000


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


def check_stop(client: str, payload: dict) -> str:
    if not _completed(client, payload):
        return ''
    adapter = importlib.import_module('session_diagnostics.' + client)
    evidence = adapter.collect(payload)
    order = payload.get('timestamp') if client == 'copilot' else None
    if evidence is None:
        if client == 'cursor':
            identity = adapter.turn_identity(payload)
            if identity:
                state.remember(client, identity[0], None, turn_id=identity[1])
        elif client == 'qoder':
            boundary = adapter.turn_boundary(payload)
            if boundary:
                state.remember(client, payload['session_id'], None, turn_id=boundary[0], order=boundary[1])
        elif client == 'copilot':
            session_id = payload.get('sessionId') or payload.get('session_id')
            if isinstance(session_id, str) and session_id:
                state.remember(client, session_id, None, order=order)
        return ''
    counts = report.counters(evidence)
    session_id = evidence['session_id']
    if client != 'codex':
        if client == 'qoder':
            order = evidence.get('user_turns')
        if state.remember(client, session_id, counts, order=order) is False:
            return ''
    # Cursor's only Stop message starts another turn; keep its counters for manual diagnosis.
    if counts['total_tokens'] <= THRESHOLD or client == 'cursor':
        return ''
    message = report.usage_summary(counts, chinese=_chinese())
    return message if state.claim_notice(client, session_id, evidence['turn_id']) else ''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--harness', required=True, choices=provider.SUPPORTED_CLIENTS)
    parser.add_argument('--event', required=True, choices=('stop',))
    args = parser.parse_args(argv)
    reply = {}
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            return 0
        if args.harness in ('copilot', 'cursor'):
            from rules.dispatch import RuleConfigError, delivery, plugin_root
            try:
                reply = delivery(plugin_root(), payload, 'stop', args.harness)
            except RuleConfigError as error:
                print(f'ERROR: {error}', file=sys.stderr)
                return 2
        message = check_stop(args.harness, payload)
        if message:
            if args.harness == 'copilot':
                # Copilot consumes each progress line before parsing the Rule restoration response.
                print(json.dumps({'type': 'progress', 'message': message}, ensure_ascii=True))
            else:
                reply['systemMessage'] = message
    except (OSError, ValueError, RecursionError, sqlite3.Error):
        # An optional diagnostic must not expose private decoder errors or lose Rule delivery.
        pass
    if reply:
        print(json.dumps(reply, ensure_ascii=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
