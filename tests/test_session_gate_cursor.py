import unittest

from runtime.session_diagnostics import cursor


class CursorTurnEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.stop = {
            'hook_event_name': 'stop', 'status': 'completed', 'conversation_id': 'session-1', 'generation_id': 'turn-1',
            'input_tokens': 23666, 'output_tokens': 5, 'cache_read_tokens': 23617,
            'cache_write_tokens': 47,
        }

    def test_stop_uses_inclusive_input_once_and_only_emits_measured_buckets(self):
        self.assertEqual(cursor.collect(self.stop), {
            'session_id': 'session-1', 'turn_id': 'turn-1', 'input_tokens': 23666,
            'output_tokens': 5, 'total_tokens': 23671, 'cache_read': 23617,
            'cache_write': 47,
        })
        del self.stop['cache_read_tokens'], self.stop['cache_write_tokens']
        self.stop.update(input_tokens=0, output_tokens=0)
        observed = cursor.collect(self.stop)
        self.assertEqual(observed['total_tokens'], 0)
        self.assertNotIn('cache_read', observed)
        self.assertNotIn('cache_write', observed)

    def test_incomplete_or_unattributable_hook_does_not_make_a_measurement(self):
        for changes in (
            {'status': 'aborted'}, {'loop_count': 1}, {'stop_hook_active': True},
            {'agent_id': 'child'}, {'parent_conversation_id': 'parent'},
            {'hook_event_name': 'afterAgentResponse'}, {'conversation_id': None},
            {'generation_id': 'session-1'}, {'generation_id': ''}, {'input_tokens': None},
            {'output_tokens': True}, {'output_tokens': -2}, {'cache_write_tokens': -1},
            {'cache_read_tokens': 23666},
        ):
            with self.subTest(changes=changes):
                self.assertIsNone(cursor.collect({**self.stop, **changes}))
        no_usage = {key: value for key, value in self.stop.items() if not key.endswith('_tokens')}
        self.assertIsNone(cursor.collect({**no_usage, 'context_tokens': 120000}))
