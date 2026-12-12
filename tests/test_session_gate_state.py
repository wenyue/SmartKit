"""Check hook ordering at the shared, persistent manual-report boundary."""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from session_diagnostics import state


class SnapshotOrderTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        settings = self.root / 'smartkit/config.toml'
        settings.parent.mkdir()
        settings.write_text('[session_diagnostics]\nstate_dir = ' + json.dumps(str(self.root / 'shared')), encoding='utf-8')
        environment = patch.dict(os.environ, XDG_CONFIG_HOME=str(self.root), LOCALAPPDATA=str(self.root))
        environment.start()
        self.addCleanup(environment.stop)

    @staticmethod
    def counts(turn, total):
        return {'turn_id': turn, 'total_tokens': total, 'captured_at': 'original-cutoff'}

    def test_cursor_keeps_the_last_newly_observed_generation(self):
        a, b = self.counts('a', 10), self.counts('b', 20)
        # An existing snapshot may have the submission ordinal recorded by an older hook.
        state.remember('cursor', 'chat', a, order=7)
        state.remember('cursor', 'chat', b)
        self.assertIs(state.remember('cursor', 'chat', a), False)
        state.remember('cursor', 'chat', None, turn_id='b')
        self.assertIs(state.remember('cursor', 'chat', self.counts('b', 50)), False)
        self.assertEqual(state.latest('cursor', 'chat'), b)
        state.remember('cursor', 'chat', None, turn_id='c')
        state.remember('cursor', 'chat', b)
        self.assertIsNone(state.latest('cursor', 'chat'))
        c = self.counts('c', 30)
        state.remember('cursor', 'chat', c)
        self.assertEqual(state.latest('cursor', 'chat'), c)
        state.remember('cursor', 'chat', None, turn_id='d')
        state.remember('cursor', 'chat', self.counts('e', 50))
        self.assertIs(state.remember('cursor', 'chat', self.counts('d', 40)), False)

    def test_copilot_uses_native_cutoff_even_when_older_collection_returns_nothing(self):
        first = '2026-01-01T00:00:00Z'
        second = 1767225600500
        third = '2026-01-01T00:00:01Z'
        state.remember('copilot', 'chat', self.counts('b', 20), order=second)
        state.remember('copilot', 'chat', None, order=first)
        state.remember('copilot', 'chat', None, order=second)
        state.remember('copilot', 'chat', None, order='invalid')
        self.assertEqual(state.latest('copilot', 'chat'), self.counts('b', 20))
        state.remember('copilot', 'chat', None, order=third)
        state.remember('copilot', 'chat', self.counts('a', 5), order=first)
        self.assertIsNone(state.latest('copilot', 'chat'))
        state.remember('copilot', 'chat', self.counts('c', 35), order=third)
        self.assertEqual(state.latest('copilot', 'chat'), self.counts('c', 35))

    def test_unordered_qoder_gap_and_old_replay_keep_last_observed_cutoff(self):
        for turn in ('a', 'b'):
            state.remember('qoder', 'chat', self.counts(turn, 10))
        state.remember('qoder', 'chat', None)
        self.assertIs(state.remember('qoder', 'chat', self.counts('a', 100)), False)
        self.assertEqual(state.latest('qoder', 'chat'), self.counts('b', 10))

    def test_concurrent_stops_claim_one_notice_and_preserve_snapshot_order(self):
        barrier = Barrier(4)

        def stop(position):
            barrier.wait()
            state.remember('copilot', 'chat', self.counts(str(position), position), order=position)
            return state.claim_notice('codex', 'chat', 'original')

        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(list(workers.map(stop, (3, 1, 2, 4))).count(True), 1)
        self.assertEqual(state.latest('copilot', 'chat'), self.counts('4', 4))

    def test_existing_report_receipt_suppresses_a_replay(self):
        state.state_root().mkdir()
        database = state.state_root() / 'turns.sqlite3'
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('CREATE TABLE reports (id TEXT PRIMARY KEY, seen INTEGER)')
            db.execute('INSERT INTO reports VALUES (?, ?)', (state._key('codex', 'chat', 'old'), 200))
        self.assertFalse(state.claim_notice('codex', 'chat', 'old'))
        self.assertTrue(state.claim_notice('codex', 'chat', 'new'))
        self.assertTrue(state.claim_notice('codex', 'another-chat', 'old'))

    def test_default_user_state_is_shared_with_a_manual_cli_without_plugin_environment(self):
        user_state = str(self.root / 'user-state')
        with patch.dict(os.environ, clear=True, XDG_STATE_HOME=user_state,
                        XDG_CONFIG_HOME=user_state, LOCALAPPDATA=user_state):
            with patch.dict(os.environ, PLUGIN_DATA='host-only', QODER_PLUGIN_DATA='qoder-only'):
                state.remember('qoder', 'chat', self.counts('a', 5))
            self.assertEqual(state.latest('qoder', 'chat'), self.counts('a', 5))
            self.assertEqual(state.state_root(), Path(user_state) / 'smartkit' / 'session-diagnostics')
