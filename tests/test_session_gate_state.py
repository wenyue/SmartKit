"""Check hook ordering at the shared, persistent manual-report boundary."""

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
from session_diagnostics import cursor, state


class SnapshotOrderTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        environment = patch.dict(os.environ, SMARTKIT_DIAGNOSTICS_STATE_DIR=str(self.root / 'shared'))
        environment.start()
        self.addCleanup(environment.stop)

    @staticmethod
    def counts(turn, total):
        return {'turn_id': turn, 'total_tokens': total, 'captured_at': 'original-cutoff'}

    def test_cursor_delayed_and_duplicate_stops_keep_the_newer_immutable_snapshot(self):
        def prompt(turn):
            event = {'conversation_id': 'chat', 'generation_id': turn,
                     'hook_event_name': 'beforeSubmitPrompt', 'prompt': 'task'}
            cursor.record_prompt(event)
            return dict(event, hook_event_name='stop')

        a = prompt('a')
        b = prompt('b')
        old_order = cursor.stop_order(a)
        new_order = cursor.stop_order(b)
        self.assertLess(old_order, new_order)
        expected = self.counts('b', 30)
        state.remember('cursor', 'chat', expected, order=new_order)
        cursor.discard_tools(b)
        self.assertEqual(cursor.stop_order(b), new_order)
        # A's Stop is delivered for the first time after B's Stop; its receipt does not yet exist.
        self.assertIs(state.remember('cursor', 'chat', self.counts('a', 10_000_001), order=old_order), False)
        self.assertIs(state.remember('cursor', 'chat', None, turn_id='a', order=old_order), False)
        self.assertIs(state.remember('cursor', 'chat', self.counts('unexpected', 120), order=new_order), False)
        self.assertIs(state.remember('cursor', 'chat', self.counts('b', 10_000_001), order=new_order), False)
        state.remember('cursor', 'chat', None, turn_id='b', order=new_order)
        state.remember('cursor', 'chat', self.counts('unbound', 200))
        self.assertEqual(state.latest('cursor', 'chat'), expected)
        # A later generation with missing counters invalidates B, and its native
        # position stops a delayed earlier success from resurrecting a stale value.
        c = prompt('c')
        state.remember('cursor', 'chat', None, turn_id='c', order=cursor.stop_order(c))
        state.remember('cursor', 'chat', self.counts('a', 10), order=old_order)
        self.assertIsNone(state.latest('cursor', 'chat'))
        measured = self.counts('c', 33)
        state.remember('cursor', 'chat', measured, order=cursor.stop_order(c))
        self.assertEqual(state.latest('cursor', 'chat'), measured)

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

    def test_concurrent_receipts_keep_the_order_and_issue_and_redeem_a_single_ticket(self):
        barrier = Barrier(4)
        expected = {'turn_id': 'original', 'total_tokens': 10_000_001, 'captured_at': '2026-01-01T00:00:00Z'}

        def stop(position):
            barrier.wait()
            state.remember('copilot', 'chat', self.counts(str(position), position), order=position)
            return state.prepare_review('copilot', 'chat', 'original', expected, has_task=True, chinese=False)

        with ThreadPoolExecutor(max_workers=4) as workers:
            tickets = [item for item in workers.map(stop, (3, 1, 2, 4)) if item is not None]
            self.assertEqual(len(tickets), 1)
            self.assertRegex(tickets[0], r'^[0-9a-f]{32}$')

            def redeem(_):
                barrier.wait()
                return state.take_review(tickets[0], client='copilot', session_id='chat')

            results = [item for item in workers.map(redeem, range(4)) if item is not None]
        self.assertEqual(results, [dict(client='copilot', session_id='chat', counts=expected,
                                        has_task=True, chinese=False)])
        self.assertIsNone(state.prepare_review('copilot', 'chat', 'original', expected, has_task=True, chinese=False))
        self.assertEqual(state.latest('copilot', 'chat'), self.counts('4', 4))

    def test_pending_and_receipt_expiry_have_separate_boundaries(self):
        counts = {'turn_id': 'a', 'total_tokens': 10_000_001}

        def issue():
            return state.prepare_review('codex', 'chat', 'a', counts, has_task=False, chinese=True)

        with patch.object(state.time, 'time', return_value=100):
            ticket = issue()
        with patch.object(state.time, 'time', return_value=100 + 86400):
            self.assertIsNone(state.take_review(ticket, client='codex', session_id='chat'))
            self.assertIsNone(issue())
        with patch.object(state.time, 'time', return_value=100 + 30 * 86400):
            renewed = issue()
            self.assertIsNotNone(renewed)
            self.assertNotEqual(renewed, ticket)

    def test_ticket_survives_a_later_turn_without_capturing_private_evidence(self):
        counts = {'turn_id': 'a', 'total_tokens': 10_000_002, 'tools': ['PRIVATE-TOOL'],
                  'user_task': 'PRIVATE-PROMPT', 'verdict': 'PRIVATE-VERDICT'}
        ticket = state.prepare_review('cursor', 'chat', 'a', counts, has_task=True, chinese=True)
        counts['total_tokens'] = 1
        state.remember('cursor', 'chat', self.counts('b', 20), order=3)
        db_bytes = (state.state_root() / 'turns.sqlite3').read_bytes()
        self.assertNotIn(b'PRIVATE-', db_bytes)
        self.assertNotIn(ticket.encode(), db_bytes)
        self.assertEqual(state.take_review(ticket, client='cursor', session_id='chat'), {
            'client': 'cursor', 'session_id': 'chat', 'has_task': True, 'chinese': True,
            'counts': {'turn_id': 'a', 'total_tokens': 10_000_002},
        })
        self.assertIsNone(state.take_review(ticket, client='cursor', session_id='chat'))

    def test_wrong_native_session_and_client_cannot_burn_a_valid_ticket(self):
        ticket = state.prepare_review('codex', 'root-chat', 'a', {'total_tokens': 10_000_007},
                                      has_task=True, chinese=False)
        for client, session in (('codex', 'child-chat'), ('codex', 'ROOT-chat'),
                                ('cursor', 'root-chat'), ('unknown', 'root-chat')):
            with self.subTest(client=client, session=session):
                self.assertIsNone(state.take_review(ticket, client=client, session_id=session))
        result = state.take_review(ticket, client='codex', session_id='root-chat')
        self.assertEqual(result['counts']['total_tokens'], 10_000_007)
        self.assertIsNone(state.take_review(ticket, client='codex', session_id='root-chat'))

    def test_malformed_identifiers_are_rejected_before_state_io(self):
        with patch.object(state, 'state_root', side_effect=AssertionError('unexpected state access')):
            for ticket, client, session in (('bad', 'codex', 'chat'), ('a' * 32, None, 'chat'),
                                            ('a' * 32, 'codex', '../chat'), ('a' * 32, 'cursor', '')):
                self.assertIsNone(state.take_review(ticket, client=client, session_id=session))

    def test_unknown_and_malformed_tickets_and_pre_ticket_schema(self):
        for ticket in (None, 'invalid', 'A' * 32, 'a' * 32):
            self.assertIsNone(state.take_review(ticket, client='qoder', session_id='chat'))
        self.assertFalse(state.state_root().exists())
        state.state_root().mkdir()
        database = state.state_root() / 'turns.sqlite3'
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('CREATE TABLE reports (id TEXT PRIMARY KEY, seen INTEGER)')
            db.execute('INSERT INTO reports VALUES (?, ?)', (state._key('qoder', 'chat', 'old'), 200))
        with patch.object(state.time, 'time', return_value=201):
            self.assertIsNone(state.take_review('a' * 32, client='qoder', session_id='chat'))
            self.assertIsNone(state.prepare_review('qoder', 'chat', 'old', {'total_tokens': 123},
                                                   has_task=True, chinese=False))
            ticket = state.prepare_review('qoder', 'chat', 'new', {'total_tokens': 456},
                                          has_task=False, chinese=False)
            self.assertEqual(state.take_review(ticket, client='qoder', session_id='chat')['counts'],
                             {'turn_id': 'new', 'total_tokens': 456})

    def test_malformed_frozen_record_is_consumed_without_returning_pricing_inputs(self):
        state.remember('cursor', 'chat', self.counts('a', 10))
        database = state.state_root() / 'turns.sqlite3'
        with closing(sqlite3.connect(database)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='pending_reviews'").fetchone())
        ticket = state.prepare_review('cursor', 'chat', 'b', {'total_tokens': 10_000_001},
                                      has_task=False, chinese=False)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE pending_reviews SET data='invalid frozen data'")
        self.assertIsNone(state.take_review(ticket, client='cursor', session_id='chat'))
        with closing(sqlite3.connect(database)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM pending_reviews').fetchone()[0], 0)

    def test_cursor_successful_dispatch_without_command_status_is_still_completed(self):
        event = dict(conversation_id='chat', generation_id='turn', hook_event_name='postToolUse',
                     tool_use_id='call', tool_name='Shell', tool_output='{}')
        cursor.record_tool(event)
        evidence = cursor.collect(dict(event, hook_event_name='stop', input_tokens=4, output_tokens=1))
        self.assertEqual(evidence['tools'], [{'name': 'Shell', 'failed': None, 'completed': True}])

    def test_default_user_state_is_shared_with_a_manual_cli_without_plugin_environment(self):
        user_state = str(self.root / 'user-state')
        with patch.dict(os.environ, clear=True, XDG_STATE_HOME=user_state):
            with patch.dict(os.environ, PLUGIN_DATA='host-only', QODER_PLUGIN_DATA='qoder-only'):
                state.remember('qoder', 'chat', self.counts('a', 5))
            self.assertEqual(state.latest('qoder', 'chat'), self.counts('a', 5))
            self.assertEqual(state.state_root(), Path(user_state) / 'smartkit' / 'session-diagnostics')
