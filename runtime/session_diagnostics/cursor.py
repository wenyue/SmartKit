"""Collect parent-agent turn counters and completed tool calls from native Cursor hooks."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Iterator

from session_diagnostics.state import state_root


_IDENTIFIER = re.compile(r'[\w.:-]{1,256}', re.ASCII)
_TOOL_NAME = re.compile(r'[\w.:/-]{1,256}', re.ASCII)
_RETENTION = 7 * 24 * 60 * 60
_USER_QUERY = re.compile(r'(?:<timestamp>[^<]*</timestamp>\s*)?<user_query>(.*)</user_query>\s*', re.S)


def _hook_store() -> Path:
    return state_root() / 'cursor-hooks.sqlite3'


def _identifier(value: object) -> bool:
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def _turn(payload: dict) -> tuple[str, str] | None:
    session = payload.get('conversation_id')
    generation = payload.get('generation_id')
    if not _identifier(session) or not _identifier(generation):
        return None
    # Some CLI versions repeat the conversation ID on unrelated generations.
    if generation == session:
        return None
    return session, generation


def _failed(payload: dict) -> bool | None:
    if payload['hook_event_name'] == 'postToolUseFailure':
        return True
    name = payload['tool_name']
    if name != 'Shell' and not name.startswith('MCP:'):
        return False
    # A successful tool dispatch can still carry a failed command or MCP result.
    result = payload.get('tool_output')
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (ValueError, RecursionError):
            return None
    if not isinstance(result, dict):
        return None
    if name == 'Shell':
        code = result.get('exitCode')
        return code != 0 if type(code) is int else None
    return result.get('isError') is True


def record_tool(payload: dict) -> None:
    """Keep one metadata row per completed call, including redelivered hooks."""
    if payload.get('hook_event_name') not in ('postToolUse', 'postToolUseFailure'):
        return
    turn = _turn(payload)
    name = payload.get('tool_name')
    call = payload.get('tool_use_id')
    if turn is None or not _identifier(call):
        return
    if not isinstance(name, str) or not _TOOL_NAME.fullmatch(name):
        return
    signature = None
    if isinstance(payload.get('tool_input'), dict):
        arguments = json.dumps(payload['tool_input'], sort_keys=True, separators=(',', ':'))
        signature = hashlib.sha256('\0'.join((*turn, name, arguments)).encode()).hexdigest()
    path = _hook_store()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS tools (
                session TEXT, turn TEXT, call TEXT, name TEXT, failed INTEGER,
                signature TEXT, recorded INTEGER, PRIMARY KEY (session, turn, call)
            )
        """)
        db.execute('CREATE INDEX IF NOT EXISTS tools_recorded ON tools (recorded)')
        now = int(time.time())
        db.execute('DELETE FROM tools WHERE recorded < ?', (now - _RETENTION,))
        db.execute(
            'INSERT OR IGNORE INTO tools VALUES (?, ?, ?, ?, ?, ?, ?)',
            (*turn, call, name, _failed(payload), signature, now),
        )


def _has_table(db: sqlite3.Connection, name: str) -> bool:
    # A concurrent first writer may have opened the file before creating its table.
    query = "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?"
    return db.execute(query, (name,)).fetchone() is not None


def _prompt_digest(turn: tuple[str, str], prompt: str) -> str:
    return hashlib.sha256('\0'.join((*turn, prompt)).encode()).hexdigest()


def record_prompt(payload: dict) -> None:
    """Bind the submitted text to its generation without retaining the prompt or attachments."""
    turn = _turn(payload)
    if turn is None or payload.get('hook_event_name') != 'beforeSubmitPrompt':
        return
    prompt = payload.get('prompt')
    digest = _prompt_digest(turn, prompt) if isinstance(prompt, str) and prompt.strip() else None
    path = _hook_store()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS prompts (
                ordinal INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT, turn TEXT,
                digest TEXT, recorded INTEGER, UNIQUE (session, turn)
            )
        """)
        now = int(time.time())
        db.execute('DELETE FROM prompts WHERE recorded < ?', (now - 30 * 86400,))
        db.execute('UPDATE prompts SET digest = NULL WHERE digest IS NOT NULL AND recorded < ?', (now - _RETENTION,))
        db.execute('INSERT OR IGNORE INTO prompts(session, turn, digest, recorded) VALUES (?, ?, ?, ?)',
                   (*turn, digest, now))
        # Two different submissions claiming the same generation make its attribution ambiguous.
        db.execute('UPDATE prompts SET digest = NULL WHERE session = ? AND turn = ? AND digest IS NOT ?',
                   (*turn, digest))


def stop_order(payload: dict) -> int | None:
    """Get this generation's submission position even after its diagnostic metadata was released."""
    turn = _turn(payload)
    path = _hook_store()
    try:
        if turn is None or not path.is_file():
            return None
        with closing(sqlite3.connect(path.absolute().as_uri() + '?mode=ro', uri=True)) as db:
            if not _has_table(db, 'prompts'):
                return None
            row = db.execute('SELECT ordinal FROM prompts WHERE session = ? AND turn = ? AND recorded >= ?',
                             (*turn, int(time.time()) - 30 * 86400)).fetchone()
            return row[0] if row else None
    except (OSError, sqlite3.Error):
        # An unavailable submission order does not invalidate the native Stop counters.
        return None


def _user_texts(entry: object) -> Iterator[str]:
    if not isinstance(entry, dict) or entry.get('role') != 'user':
        return
    message = entry.get('message')
    blocks = message.get('content') if isinstance(message, dict) else None
    if not isinstance(blocks, list):
        return
    for block in blocks:
        if not isinstance(block, dict) or block.get('type') != 'text':
            continue
        text = block.get('text')
        if not isinstance(text, str):
            continue
        yield text
        # Cursor can wrap user text in timestamp and user_query tags.
        wrapped = _USER_QUERY.fullmatch(text)
        if wrapped:
            body = wrapped.group(1)
            yield body
            yield body.strip('\r\n')


def task_context(payload: dict, turn_id: str) -> str | None:
    """Return only digest-matched native user text for a review of this stop."""
    turn = _turn(payload)
    if turn is None or turn[1] != turn_id or payload.get('hook_event_name') != 'stop':
        return None
    source = payload.get('transcript_path')
    if not isinstance(source, str) or not Path(source).is_absolute():
        return None
    try:
        path = Path(source).resolve(strict=True)
    except (OSError, ValueError, RuntimeError):
        # Resolving a symlink loop raises RuntimeError on older Python versions.
        return None
    transcript_dir = path.parent.parent if path.parent.name == turn[0] else path.parent
    if path.name != turn[0] + '.jsonl' or transcript_dir.name != 'agent-transcripts':
        return None
    try:
        store = _hook_store()
        if not store.is_file() or not path.is_file():
            return None
        with closing(sqlite3.connect(store.absolute().as_uri() + '?mode=ro', uri=True)) as db:
            if not _has_table(db, 'prompts'):
                return None
            row = db.execute(
                'SELECT digest FROM prompts WHERE session = ? AND turn = ? AND recorded >= ?',
                (*turn, int(time.time()) - _RETENTION),
            ).fetchone()
        if not row or not row[0]:
            return None
        with path.open(encoding='utf-8') as transcript:
            for line in transcript:
                for text in _user_texts(json.loads(line)):
                    if _prompt_digest(turn, text) == row[0]:
                        return text if len(text) <= 4000 else text[:3999] + '…'
    except (OSError, ValueError, sqlite3.Error, RecursionError):
        # An inaccessible or undecodable native record leaves only task context unavailable.
        return None
    return None


def _tools(path: Path, turn: tuple[str, str]) -> list[dict]:
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.absolute().as_uri() + '?mode=ro', uri=True)) as db:
        if not _has_table(db, 'tools'):
            return []
        rows = db.execute(
            'SELECT name, failed, signature FROM tools WHERE session = ? AND turn = ? '
            'AND recorded >= ? ORDER BY rowid',
            (*turn, int(time.time()) - _RETENTION),
        )
        tools = []
        for name, failed, signature in rows:
            tool = {'name': name, 'failed': None if failed is None else bool(failed)}
            if failed is None:
                tool['completed'] = True
            if signature is not None:
                tool['signature'] = signature
            tools.append(tool)
        return tools


def collect(payload: dict) -> dict | None:
    """Read one generation's stop event. Missing native counters leave its total unknown."""
    turn = _turn(payload)
    if turn is None or payload.get('hook_event_name') != 'stop':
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
    try:
        evidence['tools'] = _tools(_hook_store(), turn)
    except (OSError, sqlite3.Error):
        # The host's measured turn usage is independent of the optional tool ledger.
        pass
    return evidence


def discard_tools(payload: dict) -> None:
    """Release this turn's evidence once the stop handler has a final disposition."""
    turn = _turn(payload)
    if turn is None:
        return
    path = _hook_store()
    if path.is_file():
        with closing(sqlite3.connect(path)) as db, db:
            if _has_table(db, 'tools'):
                db.execute('DELETE FROM tools WHERE session = ? AND turn = ?', turn)
            if _has_table(db, 'prompts'):
                db.execute('UPDATE prompts SET digest = NULL WHERE session = ? AND turn = ?', turn)
