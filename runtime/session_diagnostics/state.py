"""Keep recent turn counters and deduplicate completed-turn usage notices."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path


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
    if counts is None and position is None and not (client == 'cursor' and turn_id):
        # Cursor orders identifiable generations by first Stop observation. Other
        # hosts need a native position to invalidate a snapshot with missing counters.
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
            if turn != prior_turn and db.execute('SELECT 1 FROM observed WHERE id = ?', (turn,)).fetchone():
                return False
            if position is None and prior_position is not None and client != 'cursor':
                return
        # Retain an ordered missing Stop as a watermark against delayed older deliveries.
        saved = json.dumps(counts) if counts is not None else None
        if turn is not None:
            db.execute('INSERT OR IGNORE INTO observed VALUES (?, ?)', (turn, now))
        db.execute('INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?, ?)', (key, now, turn, position, saved))


def latest(client, session_id):
    if not (state_root() / 'turns.sqlite3').is_file():
        return None
    with _database() as db:
        row = db.execute('SELECT counts FROM snapshots WHERE id = ? AND seen >= ?',
                         (_key(client, session_id), int(time.time()) - 30 * 86400)).fetchone()
    return json.loads(row[0]) if row and row[0] is not None else None


def claim_notice(client: str, session_id: str, turn_id: str) -> bool:
    """Share the original report receipt across upgrades and concurrent Stop deliveries."""
    with _database() as db:
        inserted = db.execute('INSERT OR IGNORE INTO reports VALUES (?, ?)',
                              (_key(client, session_id, turn_id), int(time.time())))
        return inserted.rowcount == 1
