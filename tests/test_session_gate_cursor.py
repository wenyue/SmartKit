from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from session_diagnostics import cursor


class CursorTurnEvidenceTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        state = patch.object(cursor, 'state_root', return_value=self.root)
        state.start()
        self.addCleanup(state.stop)
        self.stop = {
            'hook_event_name': 'stop', 'conversation_id': 'session-1', 'generation_id': 'turn-1',
            'input_tokens': 23666, 'output_tokens': 5, 'cache_read_tokens': 23617,
            'cache_write_tokens': 47,
        }
        self.tool = {
            'hook_event_name': 'postToolUse', 'conversation_id': 'session-1',
            'generation_id': 'turn-1', 'tool_use_id': 'call-1', 'tool_name': 'Shell',
            'tool_input': {'command': 'private-command'},
            'tool_output': '{"exitCode":0,"stdout":"private-output"}',
        }

    def test_stop_uses_inclusive_input_once_and_only_emits_measured_buckets(self):
        self.assertEqual(cursor.collect(self.stop), {
            'session_id': 'session-1', 'turn_id': 'turn-1', 'input_tokens': 23666,
            'output_tokens': 5, 'total_tokens': 23671, 'cache_read': 23617,
            'cache_write': 47, 'tools': [],
        })
        del self.stop['cache_read_tokens'], self.stop['cache_write_tokens']
        self.stop.update(input_tokens=0, output_tokens=0)
        observed = cursor.collect(self.stop)
        self.assertEqual(observed['total_tokens'], 0)
        self.assertNotIn('cache_read', observed)
        self.assertNotIn('cache_write', observed)

    def test_incomplete_or_unattributable_hook_does_not_make_a_measurement(self):
        for changes in (
            {'hook_event_name': 'afterAgentResponse'}, {'conversation_id': None},
            {'generation_id': 'session-1'}, {'generation_id': ''}, {'input_tokens': None},
            {'output_tokens': True}, {'output_tokens': -2}, {'cache_write_tokens': -1},
            {'cache_read_tokens': 23666},
        ):
            with self.subTest(changes=changes):
                self.assertIsNone(cursor.collect({**self.stop, **changes}))
        no_usage = {key: value for key, value in self.stop.items() if not key.endswith('_tokens')}
        self.assertIsNone(cursor.collect({**no_usage, 'context_tokens': 120000}))

    def test_tools_join_by_session_and_generation_and_retries_count_once(self):
        cursor.record_tool(self.tool)
        cursor.record_tool(self.tool)
        cursor.record_tool({**self.tool, 'generation_id': 'another-turn'})
        cursor.record_tool({**self.tool, 'conversation_id': 'another-session'})
        cursor.record_tool({**self.tool, 'tool_use_id': 'call-2',
                            'hook_event_name': 'postToolUseFailure', 'error_message': 'private-error'})
        cursor.record_tool({**self.tool, 'tool_use_id': 'call-3',
                            'tool_input': {'command': 'other-private-command'},
                            'tool_output': '{"exitCode":1,"stderr":"private-output"}'})
        cursor.record_tool({**self.tool, 'tool_use_id': 'call-4', 'tool_name': 'MCP:test',
                            'tool_output': '{"isError":true}'})
        evidence = cursor.collect(self.stop)
        self.assertEqual(evidence, cursor.collect(self.stop))
        tools = evidence['tools']
        self.assertEqual([row['failed'] for row in tools], [False, True, True, True])
        self.assertEqual(tools[0]['signature'], tools[1]['signature'])
        self.assertNotEqual(tools[0]['signature'], tools[2]['signature'])
        self.assertNotIn('private-', json.dumps(evidence))
        self.assertNotIn(b'private-', (self.root / 'cursor-hooks.sqlite3').read_bytes())
        cursor.discard_tools(self.stop)
        cursor.discard_tools(self.stop)
        self.assertEqual(cursor.collect(self.stop)['tools'], [])
        self.assertEqual(len(cursor.collect({**self.stop, 'generation_id': 'another-turn'})['tools']), 1)

    def test_abandoned_turn_tool_rows_expire_without_a_stop(self):
        with patch.object(cursor.time, 'time', return_value=1):
            cursor.record_tool(self.tool)
        with patch.object(cursor.time, 'time', return_value=8 * 86400):
            self.assertEqual(cursor.collect(self.stop)['tools'], [])
            cursor.record_tool({**self.tool, 'tool_use_id': 'fresh-call'})
            self.assertEqual(len(cursor.collect(self.stop)['tools']), 1)

    def test_failed_tool_storage_does_not_hide_stop_counters(self):
        (self.root / 'cursor-hooks.sqlite3').write_bytes(b'unreadable tool evidence')
        measured = cursor.collect(self.stop)
        self.assertEqual(measured['total_tokens'], 23671)
        self.assertNotIn('tools', measured)

    def test_incomplete_stop_can_release_tool_evidence(self):
        cursor.record_tool(self.tool)
        incomplete_stop = {**self.stop, 'output_tokens': None}
        self.assertIsNone(cursor.collect(incomplete_stop))
        cursor.discard_tools(incomplete_stop)
        self.assertEqual(cursor.collect(self.stop)['tools'], [])

    def transcript(self, rows):
        path = self.root / 'agent-transcripts' / self.stop['conversation_id'] / 'session-1.jsonl'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
        self.stop['transcript_path'] = str(path)
        return path

    @staticmethod
    def user_text(text, role='user'):
        return {'role': role, 'message': {'content': [{'type': 'text', 'text': text}]}}

    def submit(self, prompt, **fields):
        cursor.record_prompt({**self.stop, 'hook_event_name': 'beforeSubmitPrompt',
                              'prompt': prompt, **fields})

    def test_context_binds_submitted_digest_to_generation_and_returns_only_user_text(self):
        prompt = 'private-task\nSecond line'
        self.submit(prompt, attachments=[{'type': 'file', 'file_path': '/private-file'}])
        self.submit(prompt)
        self.transcript([self.user_text('older task'),
                         self.user_text('<timestamp>Today</timestamp>\n<user_query>\n'
                                        + prompt + '\n</user_query>'),
                         self.user_text('private-response', role='assistant'),
                         self.user_text('another user message')])
        self.assertEqual(cursor.task_context(self.stop, 'turn-1'), prompt)
        self.assertIsNone(cursor.task_context(self.stop, 'another-generation'))
        self.assertNotIn('private-', json.dumps(cursor.collect(self.stop)))
        self.assertNotIn(b'private-', (self.root / 'cursor-hooks.sqlite3').read_bytes())
        cursor.discard_tools(self.stop)
        self.assertIsNone(cursor.task_context(self.stop, 'turn-1'))

    def test_context_rejects_missing_transcript_attachments_only_or_conflicting_submissions(self):
        self.submit('actual task')
        self.assertIsNone(cursor.task_context(self.stop, 'turn-1'))
        self.transcript([self.user_text('actual task', role='assistant'),
                         self.user_text('unrelated user text')])
        self.assertIsNone(cursor.task_context(self.stop, 'turn-1'))
        self.transcript([self.user_text('actual task')])
        self.submit('other task')
        self.submit('actual task')
        self.assertIsNone(cursor.task_context(self.stop, 'turn-1'))
        self.submit('', generation_id='turn-2', attachments=[{'type': 'file', 'file_path': '/file'}])
        self.assertIsNone(cursor.task_context({**self.stop, 'generation_id': 'turn-2'}, 'turn-2'))

    def test_context_is_bounded_and_other_transcripts_are_never_substituted(self):
        prompt = 'abc' * 5000
        self.submit(prompt)
        path = self.transcript([self.user_text(prompt)])
        self.assertEqual(cursor.task_context(self.stop, 'turn-1'), prompt[:3999] + '…')
        wrong = path.with_name('different-session.jsonl')
        path.rename(wrong)
        self.stop['transcript_path'] = str(wrong)
        self.assertIsNone(cursor.task_context(self.stop, 'turn-1'))
