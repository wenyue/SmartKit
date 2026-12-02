"""Keep recent turn counters and deduplicate expensive stop-hook diagnoses."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from .provider import SESSION_ID_PATTERN, SUPPORTED_CLIENTS


def state_root() -> Path:
    override = os.environ.get('SMARTKIT_DIAGNOSTICS_STATE_DIR')
    if override:
        path = Path(override)
        if not path.is_absolute():
            raise ValueError('SMARTKIT_DIAGNOSTICS_STATE_DIR must be an absolute path')
        return path
    for variable in ('XDG_STATE_HOME', 'LOCALAPPDATA'):
        base = os.environ.get(variable)
        if base and Path(base).is_absolute():
            return Path(base) / 'smartkit' / 'session-diagnostics'
    return Path.home() / '.local' / 'state' / 'smartkit' / 'session-diagnostics'


@contextmanager
def _database():
    root = state_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(str(root / 'turns.sqlite3'), timeout=3)) as connection:
        with connection:
            connection.execute('CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, seen INTEGER)')
            connection.execute('CREATE TABLE IF NOT EXISTS snapshots '
                               '(id TEXT PRIMARY KEY, seen INTEGER, turn TEXT, position INTEGER, counts TEXT)')
            connection.execute('CREATE TABLE IF NOT EXISTS observed (id TEXT PRIMARY KEY, seen INTEGER)')
            yield connection


def _key(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode()).hexdigest()


def _position(client, value):
    if isinstance(value, str) and client == 'copilot':
        try:
            instant = datetime.fromisoformat(value.replace('Z', '+00:00'))
            value = int(instant.timestamp() * 1000) if instant.tzinfo is not None else None
        except (OSError, ValueError, OverflowError):
            return None
    return value if type(value) is int and 0 <= value < 2**63 else None


def remember(client, session_id, counts, *, turn_id=None, order=None):
    """Keep an immutable observation. False identifies a proven stale or conflicting delivery."""
    position = _position(client, order)
    if counts is None and position is None:
        # An unattributable or unordered failure cannot invalidate an observed turn.
        return
    if counts is not None:
        turn_id = counts['turn_id']
    turn = _key(client, session_id, turn_id) if turn_id else None
    now = int(time.time())
    key = _key(client, session_id)
    with _database() as db:
        db.execute('BEGIN IMMEDIATE')
        expiry = now - 30 * 86400
        db.execute('DELETE FROM snapshots WHERE seen < ?', (expiry,))
        db.execute('DELETE FROM observed WHERE seen < ?', (expiry,))
        prior = db.execute('SELECT turn, position, counts FROM snapshots WHERE id = ?', (key,)).fetchone()
        if prior:
            prior_turn, prior_position, prior_counts = prior
            if position is not None and prior_position is not None:
                if position < prior_position:
                    return False
                if position == prior_position:
                    if prior_turn is not None and turn is not None and turn != prior_turn:
                        return False
                    if prior_counts is not None and turn is None:
                        return
            if prior_counts is not None and prior_turn == turn:
                if counts is not None and json.loads(prior_counts)['total_tokens'] != counts['total_tokens']:
                    return False
                return
            if turn is not None and db.execute('SELECT 1 FROM observed WHERE id = ?', (turn,)).fetchone():
                return None if prior_turn == turn else False
            if position is None and (prior_position is not None or client == 'cursor'):
                return
        # Retain an ordered missing Stop as a watermark against delayed older deliveries.
        saved = json.dumps(counts) if counts is not None else None
        if turn is not None and counts is not None:
            db.execute('INSERT INTO observed VALUES (?, ?)', (turn, now))
        db.execute('INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?, ?)', (key, now, turn, position, saved))


def latest(client, session_id):
    if not (state_root() / 'turns.sqlite3').is_file():
        return None
    with _database() as db:
        row = db.execute('SELECT counts FROM snapshots WHERE id = ? AND seen >= ?',
                         (_key(client, session_id), int(time.time()) - 30 * 86400)).fetchone()
    return json.loads(row[0]) if row and row[0] is not None else None


def _review_data(client, session_id, turn_id, counts, has_task, chinese):
    if (client not in SUPPORTED_CLIENTS or not isinstance(session_id, str)
            or not SESSION_ID_PATTERN.fullmatch(session_id) or not isinstance(turn_id, str)
            or not SESSION_ID_PATTERN.fullmatch(turn_id) or not isinstance(counts, dict)
            or counts.get('turn_id', turn_id) != turn_id
            or type(has_task) is not bool or type(chinese) is not bool):
        raise ValueError('Invalid frozen review identity or flags')
    # Allow only the counters produced by the completion hook. Never serialize its task or tool evidence.
    frozen = {key: counts[key] for key in (
        'total_tokens', 'session_tokens', 'input_tokens', 'output_tokens', 'cache_read', 'cache_write',
        'completed_tools', 'failed_tools',
    ) if key in counts}
    if 'total_tokens' not in frozen or any(type(value) is not int or value < 0 for value in frozen.values()):
        raise ValueError('Invalid frozen review counters')
    frozen['turn_id'] = turn_id
    if 'captured_at' in counts:
        cutoff = counts['captured_at']
        if not isinstance(cutoff, str) or datetime.fromisoformat(cutoff.replace('Z', '+00:00')).tzinfo is None:
            raise ValueError('Invalid frozen review cutoff')
        frozen['captured_at'] = cutoff
    return dict(client=client, session_id=session_id, counts=frozen, has_task=has_task, chinese=chinese)


def prepare_review(client: str, session_id: str, turn_id: str, counts: dict, *,
                   has_task: bool, chinese: bool) -> str | None:
    """Reserve this turn once and issue a 24-hour ticket bound to its frozen counters."""
    data = _review_data(client, session_id, turn_id, counts, has_task, chinese)
    now = int(time.time())
    with _database() as db:
        db.execute('BEGIN IMMEDIATE')
        # Existing reports receipts also cover turns reviewed before tickets were introduced.
        db.execute('CREATE TABLE IF NOT EXISTS pending_reviews '
                   '(id TEXT PRIMARY KEY, seen INTEGER NOT NULL, data TEXT NOT NULL)')
        db.execute('DELETE FROM pending_reviews WHERE seen <= ?', (now - 86400,))
        db.execute('DELETE FROM reports WHERE seen <= ?', (now - 30 * 86400,))
        inserted = db.execute('INSERT OR IGNORE INTO reports VALUES (?, ?)',
                              (_key(client, session_id, turn_id), now))
        if not inserted.rowcount:
            return None
        ticket = secrets.token_hex(16)
        db.execute('INSERT INTO pending_reviews VALUES (?, ?, ?)', (_key(client, session_id, ticket), now, json.dumps(data)))
        return ticket


def take_review(ticket: str, *, client: str, session_id: str) -> dict | None:
    """Consume the issuing native session's ticket once before its caller starts pricing."""
    if (not isinstance(ticket, str) or not re.fullmatch('[0-9a-f]{32}', ticket)
            or client not in SUPPORTED_CLIENTS or not isinstance(session_id, str)
            or not SESSION_ID_PATTERN.fullmatch(session_id)):
        return None
    if not (state_root() / 'turns.sqlite3').is_file():
        return None
    now = int(time.time())
    with _database() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pending_reviews'").fetchone():
            return None
        db.execute('DELETE FROM pending_reviews WHERE seen <= ?', (now - 86400,))
        key = _key(client, session_id, ticket)
        row = db.execute('SELECT data FROM pending_reviews WHERE id = ?', (key,)).fetchone()
        if row is None:
            return None
        db.execute('DELETE FROM pending_reviews WHERE id = ?', (key,))
        try:
            data = json.loads(row[0])
            if data['client'] != client or data['session_id'] != session_id:
                return None
            return _review_data(data['client'], data['session_id'], data['counts']['turn_id'], data['counts'],
                                data['has_task'], data['chinese'])
        except (KeyError, TypeError, ValueError, RecursionError):
            # A malformed frozen record has no authoritative report to price and remains consumed.
            return None
