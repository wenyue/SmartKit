"""Collect one completed parent turn from native Cursor Stop counters."""
from __future__ import annotations

import re


_IDENTIFIER = re.compile(r'[\w.:-]{1,256}', re.ASCII)


def _identifier(value: object) -> bool:
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def turn_identity(payload: dict) -> tuple[str, str] | None:
    if (payload.get('hook_event_name') != 'stop' or payload.get('status') != 'completed'
            or payload.get('loop_count', 0) != 0 or payload.get('stop_hook_active')
            or payload.get('agent_id') or payload.get('agentId') or payload.get('parent_conversation_id')):
        return None
    session = payload.get('conversation_id')
    generation = payload.get('generation_id')
    if not _identifier(session) or not _identifier(generation):
        return None
    # Some CLI versions repeat the conversation ID on unrelated generations.
    if generation == session:
        return None
    return session, generation


def collect(payload: dict) -> dict | None:
    """Read one generation's stop event. Missing native counters leave its total unknown."""
    turn = turn_identity(payload)
    if turn is None:
        return None
    inputs = payload.get('input_tokens')
    outputs = payload.get('output_tokens')
    if type(inputs) is not int or type(outputs) is not int or min(inputs, outputs) < 0:
        return None
    # Cursor's stop input includes cache reads and writes; it is already inclusive.
    evidence = {
        'session_id': turn[0], 'turn_id': turn[1], 'total_tokens': inputs + outputs,
        'input_tokens': inputs, 'output_tokens': outputs,
    }
    for source, bucket in (('cache_read_tokens', 'cache_read'), ('cache_write_tokens', 'cache_write')):
        if source in payload:
            count = payload[source]
            if type(count) is not int or count < 0:
                return None
            evidence[bucket] = count
    if evidence.get('cache_read', 0) + evidence.get('cache_write', 0) > inputs:
        return None
    return evidence
