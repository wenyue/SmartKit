import json
import tempfile
import unittest
from pathlib import Path

from runtime.session_diagnostics.qoder import collect, task_context, turn_boundary


def prompt(turn):
    return {'type': 'user', 'sessionId': 'session-1', 'uuid': turn,
            'message': {'role': 'user', 'content': 'private prompt'}}


def assistant(response, usage=None, content=None):
    message = {'role': 'assistant', 'id': response, 'content': content or []}
    if usage is not None:
        message['usage'] = usage
    return {'type': 'assistant', 'sessionId': 'session-1', 'message': message}


class QoderGateTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.transcript = Path(directory.name) / 'session-1.jsonl'
        self.payload = {'hook_event_name': 'Stop', 'session_id': 'session-1', 'stop_hook_active': False,
                        'transcript_path': str(self.transcript), 'last_assistant_message': 'private response'}

    def collect_records(self, *records):
        self.transcript.write_text(''.join(json.dumps(record) + '\n' for record in records), encoding='utf-8')
        return collect(self.payload)

    def test_human_boundary_usage_fragments_cache_and_tool_outcomes(self):
        previous = assistant('m0', {'input_tokens': 3, 'output_tokens': 12})
        usage = {'input_tokens': 60, 'cache_read_input_tokens': 20, 'cache_creation_input_tokens': 10,
                 'cache_creation': {'ephemeral_1h_input_tokens': 7}, 'output_tokens': 4}
        call = {'type': 'tool_use', 'id': 'call-1', 'name': 'Bash', 'input': {'command': 'private command'}}
        result = {'type': 'user', 'uuid': 'feedback', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 'call-1', 'is_error': True, 'content': 'private error'}]}}
        evidence = self.collect_records(
            prompt('u0'), previous, prompt('u1'), assistant('m1', content=[call]), assistant('m1', usage, [call]),
            result, dict(prompt('injected'), isSynthetic=True), dict(prompt('metadata'), isMeta=True),
            assistant('m2', {'input_tokens': 56, 'output_tokens': 2}),
        )
        self.assertEqual(evidence['session_id'], 'session-1')
        self.assertEqual(evidence['turn_id'], 'u1')
        self.assertEqual(evidence['total_tokens'], 152)
        self.assertEqual(evidence['session_tokens'], 167)
        self.assertEqual(evidence['input_tokens'], 146)
        self.assertEqual(evidence['output_tokens'], 6)
        self.assertNotIn('cache_read', evidence)
        self.assertEqual(evidence['user_turns'], 2)
        self.assertEqual(len(evidence['tools']), 1)
        self.assertEqual(evidence['tools'][0]['name'], 'Bash')
        self.assertIs(evidence['tools'][0]['completed'], True)
        self.assertIs(evidence['tools'][0]['failed'], True)
        self.assertRegex(evidence['tools'][0]['signature'], '^[0-9a-f]{64}$')
        self.assertNotIn('private', json.dumps(evidence))

    def test_matched_results_mark_completion_independently_of_error_status(self):
        calls = [{'type': 'tool_use', 'id': name, 'name': name} for name in ('returned', 'malformed', 'pending')]
        results = [{'type': 'tool_result', 'tool_use_id': 'returned', 'content': 'done'},
                   {'type': 'tool_result', 'tool_use_id': 'malformed', 'is_error': 'unknown'}]
        evidence = self.collect_records(prompt('u1'), assistant('m1', {'input_tokens': 8, 'output_tokens': 3}, calls),
                                        dict(prompt('feedback'), message={'role': 'user', 'content': results}))
        self.assertEqual(evidence['tools'], [
            {'name': 'returned', 'completed': True, 'failed': False},
            {'name': 'malformed', 'completed': True, 'failed': None},
            {'name': 'pending', 'completed': False, 'failed': None}])

    def test_suppressed_and_incomplete_usage_do_not_become_totals(self):
        visible = assistant('complete', {'input_tokens': 10, 'output_tokens': 3})
        for usage in (None, {'credits': 9}, {'input_tokens': 0, 'output_tokens': 0},
                      {'input_tokens': False, 'output_tokens': 7}, {'input_tokens': 12}):
            with self.subTest(usage=usage):
                hidden = assistant('hidden', usage)
                self.assertIsNone(self.collect_records(prompt('u0'), visible, hidden))
                current = self.collect_records(prompt('u0'), hidden, prompt('u1'), visible)
                self.assertEqual(current['total_tokens'], 13)
                self.assertNotIn('session_tokens', current)

    def test_managed_credits_only_preserve_exact_later_human_boundary(self):
        counted = assistant('first', {'input_tokens': 10, 'output_tokens': 3})
        managed = assistant('second', {'credits': 9})
        self.assertIsNone(self.collect_records(prompt('A'), counted, prompt('B'), managed))
        self.assertEqual(turn_boundary(self.payload), ('B', 2))
        self.assertIsNone(turn_boundary(dict(self.payload, turn_id='A')))
        self.collect_records(prompt('A'), counted, dict(prompt('synthetic'), isSynthetic=True), prompt('B'), managed)
        self.assertEqual(turn_boundary(self.payload), ('B', 2))

    def test_ambiguous_or_unattributable_boundaries_stay_unknown(self):
        managed = assistant('second', {'credits': 9})
        for records in ((prompt('B'), prompt('B')), (dict(prompt('B'), isSynthetic=True),),
                        (prompt('A'), dict(prompt('B'), origin={'kind': 'peer'})),
                        (prompt('B'), dict(managed, session_id='foreign')), (prompt(None), prompt('B'))):
            with self.subTest(records=records):
                self.collect_records(*records, managed)
                self.assertIsNone(turn_boundary(self.payload))
        self.transcript.write_text('{"truncated":', encoding='utf-8')
        self.assertIsNone(turn_boundary(self.payload))

    def test_native_usage_with_inclusive_cache(self):
        for usage in (
            {'prompt_tokens': 91, 'completion_tokens': 9, 'prompt_tokens_details': {'cached_tokens': 80}},
            {'promptTokenCount': 91, 'candidatesTokenCount': 9, 'cachedContentTokenCount': 80,
             'thoughtsTokenCount': 3, 'totalTokenCount': 100},
        ):
            with self.subTest(usage=usage):
                current = self.collect_records(prompt('u1'), assistant('m1', usage))
                self.assertEqual(current['input_tokens'], 91)
                self.assertEqual(current['output_tokens'], 9)
                self.assertEqual(current['cache_read'], 80)
                self.assertNotIn('cache_write', current)
                self.assertEqual(current['total_tokens'], 100)

    def test_cache_writes_and_reads_are_counted_once_across_fragments(self):
        usage = {'input_tokens': 10, 'output_tokens': 4, 'cache_read_input_tokens': 20,
                 'cache_creation_input_tokens': 9, 'cache_creation': {'ephemeral_1h_input_tokens': 2}}
        current = self.collect_records(prompt('u1'), assistant('m1', usage), assistant('m1', usage))
        self.assertEqual(current['input_tokens'], 39)
        self.assertEqual(current['cache_read'], 20)
        self.assertEqual(current['cache_write'], 9)
        self.assertEqual(current['total_tokens'], 43)

    def test_conflicting_snapshots_never_construct_a_larger_response(self):
        first = assistant('m1', {'input_tokens': 6000000, 'output_tokens': 1000000})
        next_ = assistant('m1', {'input_tokens': 2000000, 'output_tokens': 5000000})
        self.assertIsNone(self.collect_records(prompt('u1'), first, next_))
        coherent = self.collect_records(prompt('u1'), first, assistant('m1', {
            'input_tokens': 6000000, 'output_tokens': 1500000}))
        self.assertEqual(coherent['total_tokens'], 7500000)

    def test_response_aliases_reconcile_late_or_suppress_ambiguous_counts(self):
        usage = {'input_tokens': 6000000, 'output_tokens': 1000000}
        by_message = assistant('m1', usage)
        by_request = dict(assistant(None, usage), request_id='r1')
        linked = dict(by_message, requestId='r1')
        for fragments in ((by_message, linked, by_request), (by_request, by_message, linked)):
            with self.subTest(fragments=fragments):
                self.assertEqual(self.collect_records(prompt('u1'), *fragments)['total_tokens'], 7000000)
        for fragments in ((by_message, by_request), (linked, dict(linked, request_id='other')),
                          (linked, dict(assistant('m2', usage), request_id='r1'))):
            with self.subTest(fragments=fragments):
                self.assertIsNone(self.collect_records(prompt('u1'), *fragments))

    def test_root_session_and_stop_status_must_match_before_reading_task(self):
        response = assistant('r1', {'input_tokens': 10, 'output_tokens': 3})
        human = dict(prompt('u1'), origin={'kind': 'human'}, session_id='session-1', parent_tool_use_id=None)
        del human['sessionId']
        self.assertEqual(self.collect_records(human, response)['turn_id'], 'u1')
        self.assertEqual(task_context(self.payload, 'u1'), 'private prompt')
        for metadata in ({'status': 'aborted'}, {'parent_tool_use_id': 't'}, {'parent_agent_id': 'a'},
                         {'turn_id': 'u0'}, {'sessionId': 'other'}, {'hook_event_name': 'SubagentStop'}):
            with self.subTest(metadata=metadata):
                payload = dict(self.payload, **metadata)
                self.assertIsNone(collect(payload))
                self.assertIsNone(task_context(payload, 'u1'))
        for record in (dict(human, session_id='other'), dict(response, session_id='other')):
            with self.subTest(record=record):
                self.assertIsNone(self.collect_records(human, response, record))
                self.assertIsNone(task_context(self.payload, 'u1'))

    def test_nonhuman_and_replayed_turns_do_not_disclose_previous_or_incoming_text(self):
        response = assistant('r1', {'input_tokens': 10, 'output_tokens': 3})
        for metadata in ({'origin': {'kind': 'peer'}}, {'origin': {'kind': 'bridge'}},
                         {'origin': {'kind': 'task-notification'}, 'isSynthetic': True},
                         {'origin': {'kind': 'unknown'}}, {'isReplay': True, 'origin': {'kind': 'human'}}):
            with self.subTest(metadata=metadata):
                incoming = dict(prompt('u2'), **metadata)
                self.assertIsNone(self.collect_records(prompt('u1'), response, incoming, response))
                self.assertIsNone(task_context(self.payload, 'u1'))
                self.assertIsNone(task_context(self.payload, 'u2'))
                current = self.collect_records(incoming, prompt('u3'), response)
                self.assertEqual(current['turn_id'], 'u3')
                self.assertNotIn('session_tokens', current)
        for result in ({'type': 'result', 'subtype': 'success', 'origin': {'kind': 'peer'}},
                       {'type': 'result', 'subtype': 'error_during_execution', 'is_error': True}):
            with self.subTest(result=result):
                self.assertIsNone(self.collect_records(prompt('u1'), response, result))
                self.assertIsNone(task_context(self.payload, 'u1'))

    def test_child_prompts_and_responses_are_excluded(self):
        response = assistant('r1', {'input_tokens': 10, 'output_tokens': 3})
        for metadata in ({'parent_agent_id': 'child'}, {'parent_tool_use_id': 'tool'}, {'agentId': 'child'}):
            with self.subTest(metadata=metadata):
                child_prompt = dict(prompt('child-task'), **metadata)
                child_response = dict(assistant('other', {'input_tokens': 999, 'output_tokens': 10}), **metadata)
                self.assertIsNone(self.collect_records(child_prompt, child_response))
                self.assertIsNone(task_context(self.payload, 'child-task'))
                current = self.collect_records(prompt('u1'), response, child_prompt, child_response)
                self.assertEqual(current['total_tokens'], 13)
                self.assertIsNone(task_context(self.payload, 'child-task'))
        child_dir = self.transcript.parent / 'session-1' / 'subagents'
        child_dir.mkdir(parents=True)
        self.transcript = child_dir / 'agent-child.jsonl'
        self.payload['transcript_path'] = str(self.transcript)
        self.assertIsNone(self.collect_records(prompt('unmarked-child'), response))
        self.assertIsNone(task_context(self.payload, 'unmarked-child'))

    def test_identity_recursion_and_truncated_records(self):
        response = assistant('m1', {'input_tokens': 1, 'output_tokens': 1})
        self.assertIsNone(self.collect_records(prompt('u1'), dict(response, sessionId='other')))
        self.assertIsNone(self.collect_records(prompt('u1'), response, prompt('unfinished')))
        self.assertIsNone(collect(dict(self.payload, stop_hook_active=True)))
        self.transcript.write_text('{"truncated":', encoding='utf-8')
        self.assertIsNone(collect(self.payload))
        self.transcript.unlink()
        self.assertIsNone(collect(self.payload))

    def test_review_text_only_from_matched_final_human_message(self):
        human = prompt('u1')
        human['message']['content'] = [
            {'type': 'text', 'text': 'Summarize'},
            {'type': 'image', 'source': {'data': 'private image'}},
            {'type': 'text', 'text': 'the timings'},
        ]
        feedback = dict(prompt('feedback'), message={'content': [
            {'type': 'tool_result', 'content': 'private error'}, {'type': 'text', 'text': 'tool note'}]})
        self.collect_records(prompt('previous'), human, feedback, dict(prompt('synthetic'), isSynthetic=True),
                             dict(prompt('metadata'), isMeta=True), dict(prompt('child'), isSidechain=True))
        self.assertEqual(task_context(self.payload, 'u1'), 'Summarize\nthe timings')
        self.assertIsNone(task_context(self.payload, 'previous'))
        self.assertIsNone(task_context(self.payload, 'feedback'))
        self.assertIsNone(task_context(dict(self.payload, session_id='different'), 'u1'))

    def test_review_rechecks_turn_after_gate_and_limits_text(self):
        human = prompt('u1')
        human['message']['content'] = 'a' * 4050
        evidence = self.collect_records(human, assistant('m1', {'input_tokens': 1000, 'output_tokens': 7}))
        self.assertEqual(task_context(self.payload, evidence['turn_id']), 'a' * 4000)
        with self.transcript.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(prompt('next')) + '\n')
        self.assertIsNone(task_context(self.payload, evidence['turn_id']))
        self.collect_records(human, human)
        self.assertIsNone(task_context(self.payload, 'u1'))
