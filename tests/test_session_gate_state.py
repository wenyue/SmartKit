"""Check hook ordering at the shared, persistent manual-report boundary."""

import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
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

    def test_concurrent_receipts_keep_the_order_and_only_one_model_claim(self):
        barrier = Barrier(4)

        def stop(position):
            barrier.wait()
            state.remember('copilot', 'chat', self.counts(str(position), position), order=position)
            return state.claim('copilot', 'chat', 'same-paid-review')

        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(sum(workers.map(stop, (3, 1, 2, 4))), 1)
        self.assertEqual(state.latest('copilot', 'chat'), self.counts('4', 4))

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
