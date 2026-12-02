import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from runtime.session_diagnostics.copilot import collect, task_context


def event(kind, data, **fields):
    return {'type': kind, 'data': data, 'timestamp': '2026-01-01T00:00:00.000Z', **fields}


def chat(interaction, turn, incoming, outgoing, span_id, **attributes):
    return {
        'type': 'span', 'spanId': span_id, 'traceId': 'trace-' + interaction,
        'attributes': {
            'gen_ai.operation.name': 'chat', 'gen_ai.conversation.id': 'main',
            'github.copilot.interaction_id': interaction, 'github.copilot.turn_id': turn,
            'gen_ai.usage.input_tokens': incoming, 'gen_ai.usage.output_tokens': outgoing,
            'gen_ai.usage.cache_read.input_tokens': 10, 'gen_ai.usage.cache_write.input_tokens': 1,
            **attributes,
        },
    }


class CopilotStopTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.transcript = Path(tmp.name) / 'events.jsonl'
        self.exporter = Path(tmp.name) / 'telemetry.jsonl'
        env = patch.dict(os.environ, COPILOT_OTEL_FILE_EXPORTER_PATH=str(self.exporter))
        env.start()
        self.addCleanup(env.stop)
        self.payload = {'sessionId': 'main', 'transcriptPath': str(self.transcript),
                        'timestamp': 1767225600001, 'stopReason': 'end_turn'}
        self.events = [
            event('session.start', {'sessionId': 'main'}),
            event('user.message', {'interactionId': 'i1', 'content': 'secret'}, id='user-1'),
            event('assistant.turn_start', {'turnId': '0', 'interactionId': 'i1'}),
            event('assistant.turn_end', {'turnId': '0'}),
            event('user.message', {'interactionId': 'i2', 'messageId': 'user-2'}, id='event-2'),
            event('assistant.turn_start', {'turnId': '0', 'interactionId': 'i2'}),
            event('tool.execution_start', {'toolCallId': 'call-1', 'toolName': 'read',
                                          'arguments': {'path': 'private-file'}}),
            event('tool.execution_complete', {'toolCallId': 'call-1', 'success': False,
                                             'error': {'message': 'private error'}}),
            event('assistant.turn_end', {'turnId': '0'}),
            event('user.message', {'delivery': 'steering', 'content': 'private guidance'}, id='steering'),
            event('assistant.turn_start', {'turnId': '1', 'interactionId': 'i2'}),
            event('tool.execution_start', {'toolCallId': 'call-2', 'toolName': 'read',
                                          'arguments': {'path': 'private-file'}}),
            event('assistant.turn_end', {'turnId': '1'}),
        ]
        self.spans = [chat('i1', 0, 200, 20, 's1'), chat('i2', '0', 100, 7, 's2'),
                      chat('i2', '1', 40, 5, 's3')]

    def run_hook(self, **payload):
        for path, entries in ((self.transcript, self.events), (self.exporter, self.spans)):
            path.write_text(''.join(json.dumps(row) + '\n' for row in entries), encoding='utf-8')
        return collect({**self.payload, **payload})

    def test_exact_prompt_rounds_and_tools(self):
        self.spans += [
            self.spans[-1],
            chat('i2', '0', 10000, 1000, 'other', **{'gen_ai.conversation.id': 'other'}),
            chat('i2', '0', 10000, 1000, 'child', **{'github.copilot.initiator': 'sub-agent'}),
            chat('i2', '0', 10000, 1000, 'root', **{'gen_ai.operation.name': 'invoke_agent'}),
        ]
        self.events.append(event('assistant.turn_start', {'turnId': '3'}, agentId='child'))
        result = self.run_hook()
        self.assertEqual((result['session_id'], result['turn_id']), ('main', 'user-2'))
        self.assertEqual((result['total_tokens'], result['session_tokens'], result['user_turns']), (152, 372, 2))
        self.assertEqual((result['input_tokens'], result['output_tokens'], result['cache_read'], result['cache_write']),
                         (140, 12, 20, 2))
        first, second = result['tools']
        self.assertEqual((first['name'], first['failed'], second['failed']), ('read', True, None))
        self.assertRegex(first['signature'], r'^[0-9a-f]{64}$')
        self.assertEqual(first['signature'], second['signature'])
        self.assertNotIn('private', str(result))
        self.assertNotIn('secret', str(result))

    def test_missing_or_ambiguous_current_round_does_not_produce_a_partial_total(self):
        self.spans.pop()
        self.assertIsNone(self.run_hook())
        self.spans.extend([chat('i2', '1', 100, 5, 's4'), chat('i2', '1', 100, 5, 's5')])
        self.assertIsNone(self.run_hook())

    def test_missing_history_and_cache_detail_do_not_invalidate_the_current_prompt(self):
        self.spans.pop(0)
        del self.spans[0]['attributes']['gen_ai.usage.cache_read.input_tokens']
        result = self.run_hook()
        self.assertEqual(result['total_tokens'], 152)
        self.assertNotIn('cache_read', result)
        self.assertNotIn('session_tokens', result)

    def test_only_the_hook_session_and_prompt_can_match(self):
        self.assertIsNone(self.run_hook(sessionId='other'))
        self.assertIsNone(self.run_hook(stop_hook_active=True))
        self.assertIsNone(self.run_hook(agentId='child'))
        self.assertIsNone(self.run_hook(timestamp=1767225599999))
        self.events.append(event('user.message', {'interactionId': 'i3'}, id='user-3'))
        self.assertIsNone(self.run_hook())

    def test_missing_native_export_is_unavailable(self):
        self.run_hook()
        self.exporter.unlink()
        self.assertIsNone(collect(self.payload))
        with patch.dict(os.environ, COPILOT_OTEL_FILE_EXPORTER_PATH=''):
            self.assertIsNone(collect(self.payload))

    def test_foreign_interaction_round_cannot_be_assigned_by_file_order(self):
        self.events[-3]['data']['interactionId'] = 'foreign'
        self.spans[-1]['attributes']['github.copilot.interaction_id'] = 'foreign'
        self.assertIsNone(self.run_hook())

    def test_compaction_counters_and_invalid_usage_cannot_replace_chat_usage(self):
        self.spans[-1]['attributes']['gen_ai.usage.input_tokens'] = True
        self.assertIsNone(self.run_hook())
        self.spans[-1]['attributes']['gen_ai.usage.input_tokens'] = 40
        self.events.append(event('session.compaction_complete', {'success': True, 'inputTokens': 9000}))
        self.assertIsNone(self.run_hook())

    def test_vscode_payload_uses_same_native_records(self):
        self.run_hook()
        result = collect({'session_id': 'main', 'transcript_path': str(self.transcript),
                          'timestamp': '2026-01-01T00:00:01.000Z', 'stop_reason': 'end_turn'})
        self.assertEqual(result['total_tokens'], 152)

    def test_task_review_uses_only_bounded_text_of_the_current_root_user(self):
        request = 'Examine the metric. ' * 250
        self.events[4]['data'].update(content=request, source='user', transformedContent='sensitive injected context')
        self.events.append(event('user.message', {'content': 'private child'}, id='child', agentId='worker'))
        self.run_hook()
        with patch('builtins.print') as output:
            self.assertEqual(task_context(self.payload, 'user-2'), request[:4000].strip())
            self.assertIsNone(task_context(self.payload, 'user-1'))
            self.assertIsNone(task_context(dict(self.payload, sessionId='unrelated'), 'user-2'))
            self.assertIsNone(task_context(dict(self.payload, stop_hook_active=True), 'user-2'))
            output.assert_not_called()
        self.events.append(event('user.message', {'content': 'newer user'}, id='later'))
        self.run_hook()
        self.assertIsNone(task_context(self.payload, 'user-2'))

    def test_legacy_native_user_request_requires_a_unique_identity(self):
        self.events[4]['data']['content'] = 'private original'
        self.assertEqual(self.run_hook()['turn_id'], 'user-2')
        self.assertEqual(task_context(self.payload, 'user-2'), 'private original')
        self.events.append(event('user.message', {'content': 'duplicate'}, id='user-2'))
        self.run_hook()
        self.assertIsNone(task_context(self.payload, 'user-2'))

    def test_injected_or_unsubmitted_task_invalidates_the_displaced_stop(self):
        original = list(self.events)
        for fields in ({'source': 'skill-pdf'}, {'source': 'agent-worker'}, {'source': 'system'},
                       {'source': 'command'}, {'source': 'schedule'}, {'source': 'future-origin'},
                       {'source': 'user', 'hasSubmittedTask': False}, {'source': None},
                       {'agentAuthored': True}, {'isAutopilotContinuation': True},
                       {'content': '<skill-context name="pdf">confidential instructions</skill-context>'}):
            with self.subTest(fields=fields):
                self.events = original + [
                    event('user.message', {'content': 'confidential injected text', 'interactionId': 'i3', **fields},
                          id='untrusted'),
                    event('assistant.turn_start', {'turnId': '1', 'interactionId': 'i3'}),
                    event('assistant.turn_end', {'turnId': '1'}),
                ]
                self.spans = [chat('i3', '1', 1234, 10, 'injected')]
                self.assertIsNone(self.run_hook())
                self.assertIsNone(task_context(self.payload, 'untrusted'))
                self.assertIsNone(task_context(self.payload, 'user-2'))
