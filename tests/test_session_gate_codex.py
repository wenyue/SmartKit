"""Exercise the Stop adapter with native-shaped, synthetic rollouts."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from runtime.session_diagnostics.codex import collect


def entry(category, **payload):
    return {'timestamp': '2026-03-18T12:00:00Z', 'type': category, 'payload': payload}


def event(kind, **payload):
    return entry('event_msg', type=kind, **payload)


def sample(inputs, outputs, cached=0, writes=0, reasoning=0):
    usage = dict(input_tokens=inputs, cached_input_tokens=cached,
                 cache_write_input_tokens=writes, output_tokens=outputs, reasoning_output_tokens=reasoning)
    return event('token_count', info={'total_token_usage': usage})


def start(turn):
    return event('task_started', turn_id=turn)


USER = event('user_message', message='private-user-text')


class CodexGateTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.path = self.root / 'sessions/2026/03/18/rollout-2026-03-18T12-00-00-session-1.jsonl'
        self.path.parent.mkdir(parents=True)
        self.hook = dict(session_id='session-1', turn_id='second', transcript_path=str(self.path),
                         hook_event_name='Stop', stop_hook_active=False)
        self.header = entry('session_meta', id='session-1', source='cli')

    def write(self, *records):
        self.path.write_text(''.join(json.dumps(r) + '\n' for r in [self.header, *records]),
                             encoding='utf-8')

    def test_cumulative_deltas_and_metadata_are_scoped_to_the_exact_turn(self):
        def call(identity, args):
            return entry('response_item', type='function_call', name='exec_command',
                         call_id=identity, arguments=args)

        def result(identity, output):
            return entry('response_item', type='function_call_output', call_id=identity, output=output)

        self.write(start('first'), USER, call('past', '{}'), sample(100, 20, 40),
                   event('task_complete', turn_id='first'),
                   start('second'), entry('turn_context', turn_id='second'), USER,
                   entry('response_item', type='message', role='user', content=['private-user-text']),
                   call('a', '{"cmd":"private command","cwd":"private path"}'),
                   result('a', 'Wall time: 0.1 s\nProcess exited with code 1\nOutput:\nprivate output'),
                   call('b', '{"cwd":"private path", "cmd":"private command"}'),
                   result('b', {'exit_code': 0}), call('c', '{"cmd":"different"}'),
                   sample(150, 25, 60, 2, 3), sample(250, 36, 90, 5, 8))
        result = collect(self.hook)
        self.assertEqual({k: result[k] for k in ('total_tokens', 'session_tokens', 'user_turns',
                                                 'input_tokens', 'output_tokens', 'cache_read', 'cache_write')},
                         dict(total_tokens=166, session_tokens=286, user_turns=2, input_tokens=150,
                              output_tokens=16, cache_read=50, cache_write=5))
        self.assertEqual([t['failed'] for t in result['tools']], [True, False, None])
        self.assertNotIn('private', json.dumps(result))

    def test_current_user_boundary_and_before_stop_cutoff(self):
        self.write(start('second'), sample(20, 3), USER, sample(30, 5))
        self.assertEqual(collect(self.hook)['total_tokens'], 12)
        self.write(start('second'), USER, event('token_count', info=None), sample(7, 1))
        self.assertEqual(collect(self.hook)['total_tokens'], 8)
        for records in ([start('second'), USER], [start('second'), sample(9, 1), USER],
                        [start('second'), sample(9, 1)],
                        [start('first'), USER, start('second'), USER, sample(11, 1)],
                        [start('second'), USER, sample(10, 1), start('third')],
                        [start('second'), USER, sample(10, 1), event('turn_aborted', turn_id='second')],
                        [start('second'), USER, sample(10, 1), event('task_complete', turn_id='second', error={})]):
            with self.subTest(records=records):
                self.write(*records)
                self.assertIsNone(collect(self.hook))

    def test_paired_tool_output_is_complete_even_without_a_success_flag(self):
        self.write(start('second'), USER,
                   entry('response_item', type='custom_tool_call', name='first', call_id='a'),
                   entry('response_item', type='function_call', name='second', call_id='b'),
                   entry('response_item', type='custom_tool_call_output', call_id='a', output='private result'),
                   sample(20, 3))
        paired, pending = collect(self.hook)['tools']
        self.assertTrue(paired.get('completed'))
        self.assertIsNone(paired['failed'])
        self.assertFalse(pending.get('completed', False))
        self.assertIsNone(pending['failed'])

    def test_native_terminal_items_count_once_alongside_paired_calls(self):
        for kind in ('web_search_call', 'image_generation_call', 'tool_search_call', 'local_shell_call'):
            with self.subTest(kind=kind):
                self.write(start('second'), USER,
                           entry('response_item', type='function_call', name='mcp/my tool', call_id='a'),
                           entry('response_item', type='function_call_output', call_id='a', output={'exit_code': 0}),
                           entry('response_item', type=kind, id='b', status='completed'),
                           entry('response_item', type=kind, id='b', status='completed'),
                           entry('response_item', type=kind, call_id='c', status='failed'),
                           entry('response_item', type=kind, id='d', status='in_progress'),
                           sample(200, 30))
                result = collect(self.hook)
                self.assertEqual(result['total_tokens'], 230)
                self.assertEqual([t['failed'] for t in result['tools'] if t.get('completed')],
                                 [False, False, True])

    def test_extended_tool_names_still_match_by_call_id(self):
        self.write(start('second'), USER,
                   entry('response_item', type='custom_tool_call', name='code mode/tool', call_id='a'),
                   entry('response_item', type='custom_tool_call_output', call_id='a', output={'isError': False}),
                   sample(200, 30))
        self.assertEqual(collect(self.hook)['tools'], [{'completed': True, 'failed': False}])

    def test_native_command_terminal_status_is_scoped_and_counted_once(self):
        def done(status, thread='session-1', turn='second'):
            return event('item_completed', thread_id=thread, turn_id=turn,
                         item={'type': 'CommandExecution', 'id': 'a', 'status': status})

        call = entry('response_item', type='function_call', name='exec_command', call_id='a')
        paired = entry('response_item', type='function_call_output', call_id='a', output='unclassified')
        for status, expected_failure in [('completed', False), ('failed', True), ('declined', True)]:
            with self.subTest(status=status):
                self.write(start('second'), USER, call, done(status), paired, sample(20, 3))
                tool, = collect(self.hook)['tools']
                self.assertIs(tool['failed'], expected_failure)
        self.write(start('second'), USER, call, done('failed', thread='another'),
                   done('failed', turn='first'), done('in_progress'), sample(20, 3))
        tool, = collect(self.hook)['tools']
        self.assertIsNone(tool['failed'])
        self.assertFalse(tool.get('completed', False))

    def test_malformed_records_never_trigger_a_partial_overcount(self):
        for broken in (sample(10, True), sample(10, 0, 11), sample(10, 1, reasoning=3),
                       sample(9, 3), sample(15, 3, 8), [42]):
            with self.subTest(broken=broken):
                self.write(start('first'), USER, sample(10, 1), start('second'), USER, broken)
                self.assertIsNone(collect(self.hook))
        self.write(start('second'), USER, sample(1000, 20))
        with self.path.open('a') as stream:
            stream.write('{')
        self.assertIsNone(collect(self.hook))

    def test_legacy_counter_reset_keeps_exact_native_usage_and_disables_fallback(self):
        records = [start('second'), USER, sample(20_000_000, 5), sample(12, 5)]
        self.write(*records)
        self.assertIsNone(collect(self.hook))
        exact = entry('token_usage_record', thread_id='session-1', session_id='session-1', turn_id='second',
                      turn_token_usage={'input_tokens': 10_000_000, 'output_tokens': 3},
                      thread_token_usage={'input_tokens': 21_000_000, 'output_tokens': 15})
        self.write(*records, exact)
        result = collect(self.hook)
        self.assertIsNotNone(result)
        self.assertEqual((result['total_tokens'], result['session_tokens']), (10_000_003, 21_000_015))

    def test_null_transcript_requires_one_exact_named_rollout(self):
        self.write(start('second'), USER, sample(7, 1))
        with patch.dict(os.environ, {'CODEX_HOME': str(self.root)}):
            hook = dict(self.hook, transcript_path=None)
            self.assertEqual(collect(hook)['total_tokens'], 8)
            backup = self.root / 'archived_sessions' / self.path.name
            backup.parent.mkdir()
            backup.write_bytes(self.path.read_bytes())
            self.assertIsNone(collect(hook))

    def test_wrong_session_secondary_rollout_and_subagent_or_reentry_are_skipped(self):
        self.write(start('second'), USER, sample(7, 1))
        for override in ({'session_id': 'different'}, {'turn_id': 'wrong'}, {'stop_hook_active': True},
                         {'hook_event_name': 'SubagentStop'}, {'agent_id': 'child'}, {'status': 'aborted'}):
            self.assertIsNone(collect(dict(self.hook, **override)))
        for meta in (entry('session_meta', id='session-1', source={'subagent': 'review'}),
                     entry('session_meta', id='session-1', parent_thread_id='parent')):
            self.header = meta
            self.write(start('second'), USER, sample(7, 1))
            self.assertIsNone(collect(self.hook))

    def test_missing_cache_read_is_unknown_at_either_delta_boundary(self):
        before = sample(20, 3, 5)
        after = sample(50, 8, 11)
        for missing in (before, after):
            with self.subTest(missing=missing):
                usage = missing['payload']['info']['total_token_usage']
                cached = usage.pop('cached_input_tokens')
                self.write(start('first'), USER, before, start('second'), USER, after)
                evidence = collect(self.hook)
                self.assertEqual(evidence['total_tokens'], 35)
                self.assertNotIn('cache_read', evidence)
                usage['cached_input_tokens'] = cached

    def test_missing_write_counter_preserves_reads_and_total_without_implying_uncached_input(self):
        usage = sample(200, 30, cached=150)
        del usage['payload']['info']['total_token_usage']['cache_write_input_tokens']
        self.write(start('second'), USER, usage)
        result = collect(self.hook)
        self.assertEqual((result['input_tokens'], result['cache_read'], result['total_tokens']), (200, 150, 230))
        self.assertNotIn('cache_write', result)
        self.assertNotIn('uncached', result)

    def test_cache_delta_cannot_turn_negative_across_a_missing_sample(self):
        incomplete = sample(60, 5)
        del incomplete['payload']['info']['total_token_usage']['cached_input_tokens']
        self.write(start('first'), USER, sample(50, 4, 40),
                   start('second'), USER, incomplete, sample(70, 7, 3))
        self.assertIsNone(collect(self.hook))

    def test_direct_native_turn_record_avoids_an_unobserved_legacy_baseline(self):
        self.header = entry('session_meta', id='thread-1', session_id='session-1')
        record = entry('token_usage_record', thread_id='thread-1', session_id='session-1', turn_id='second',
                       turn_token_usage={'input_tokens': 100, 'output_tokens': 7},
                       thread_token_usage={'input_tokens': 400, 'output_tokens': 20})
        user_item = event('item_completed', thread_id='thread-1', turn_id='second',
                          item={'type': 'UserMessage', 'content': []})
        self.write(start('first'), USER, start('second'), user_item, record)
        evidence = collect(self.hook)
        self.assertEqual((evidence['total_tokens'], evidence['session_tokens']), (107, 420))
        self.assertNotIn('cache_read', evidence)
        self.header['payload']['forked_from_id'] = 'parent'
        self.write(start('second'), user_item, record)
        fork_evidence = collect(self.hook)
        self.assertEqual(fork_evidence['total_tokens'], 107)
        self.assertNotIn('session_tokens', fork_evidence)
        self.assertNotIn('user_turns', fork_evidence)
        self.write(start('second'), user_item, sample(1000, 20))
        self.assertIsNone(collect(self.hook))
        record['payload']['turn_id'] = 'first'
        self.write(start('second'), USER, record)
        self.assertIsNone(collect(self.hook))


if __name__ == '__main__':
    unittest.main()
