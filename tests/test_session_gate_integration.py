"""Exercise the native Stop adapters, dispatch, private review, and public delivery together."""

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from runtime.session_diagnostics import dispatch


ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / 'runtime' / 'session_diagnostics' / 'dispatch.py'
RULES = ROOT / 'runtime' / 'rules' / 'dispatch.py'
CLIENTS = ('codex', 'cursor', 'copilot', 'qoder')
TASK = 'Reconcile the fictional invoice TEST-PRIVATE-TASK.'
RAW = 'TEST-PRIVATE-OUTPUT'
ARGUMENT = 'TEST-PRIVATE-ARGUMENT'
NOW = 1767225600000
LIMIT = 10000000


def write_records(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')


def usage_row(client):
    return dict(client=client, sessionId='s1', model='fixture', input=10000000,
                output=150, reasoning=50, cacheRead=6000000, cacheWrite=0,
                messageCount=2, performance={'totalDurationMs': 3000}, cost=4.25)


class SessionGateIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / 'state'
        self.exporter = self.root / 'otel.jsonl'
        env = patch.dict(os.environ, {
            'PLUGIN_DATA': str(self.data), 'PLUGIN_ROOT': str(ROOT),
            'SMARTKIT_DIAGNOSTICS_STATE_DIR': str(self.data / 'session-diagnostics'),
            'COPILOT_OTEL_FILE_EXPORTER_PATH': str(self.exporter), 'LC_ALL': 'C',
        })
        env.start()
        self.addCleanup(env.stop)

    def run_event(self, client, payload, event='stop'):
        output = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))), redirect_stdout(output):
            self.assertEqual(dispatch.main(['--harness', client, '--event', event]), 0)
        text = output.getvalue()
        return json.loads(text) if text else {}

    def native_stop(self, client, total):
        path = self.root / client / 's1.jsonl'
        base = dict(hook_event_name='Stop', session_id='s1', transcript_path=str(path),
                    stop_hook_active=False, last_assistant_message=RAW)
        inputs, outputs = total - 1, 1
        if client == 'codex':
            rows = [
                ('session_meta', {'id': 's1', 'source': 'cli'}),
                ('event_msg', {'type': 'task_started', 'turn_id': 't1'}),
                ('event_msg', {'type': 'user_message', 'message': TASK}),
                ('response_item', {'type': 'function_call', 'name': 'exec_command', 'call_id': 'c1',
                                   'arguments': json.dumps({'cmd': ARGUMENT})}),
                ('response_item', {'type': 'function_call_output', 'call_id': 'c1',
                                   'output': {'exit_code': 1, 'output': RAW}}),
                ('event_msg', {'type': 'token_count', 'info': {'total_token_usage': {
                    'input_tokens': inputs, 'output_tokens': outputs, 'cached_input_tokens': 10}}}),
            ]
            write_records(path, [dict(type=k, payload=v, timestamp='2026-01-01T00:00:00Z') for k, v in rows])
            return dict(base, turn_id='t1')
        if client == 'cursor':
            path = self.root / 'agent-transcripts' / 's1.jsonl'
            common = dict(conversation_id='s1', generation_id='t1', transcript_path=str(path))
            write_records(path, [dict(role='user', message={'content': [{'type': 'text', 'text': TASK}]}),
                                 dict(role='assistant', message={'content': [{'type': 'text', 'text': RAW}]})])
            self.run_event(client, dict(common, hook_event_name='beforeSubmitPrompt', prompt=TASK), 'prompt')
            self.run_event(client, dict(common, hook_event_name='postToolUseFailure', tool_name='Shell',
                                        tool_use_id='c1', tool_input={'command': ARGUMENT}, error_message=RAW), 'tool')
            return dict(common, hook_event_name='stop', status='completed', loop_count=0,
                        input_tokens=inputs, output_tokens=outputs, cache_read_tokens=10, cache_write_tokens=0)
        if client == 'qoder':
            write_records(path, [
                dict(type='user', uuid='t1', sessionId='s1', message={'role': 'user', 'content': TASK}),
                dict(type='assistant', sessionId='s1', message={
                    'role': 'assistant', 'id': 'a1', 'content': [{'type': 'text', 'text': RAW}],
                    'usage': {'input_tokens': inputs - 10, 'cache_read_input_tokens': 10,
                              'cache_creation_input_tokens': 0, 'output_tokens': outputs}}),
            ])
            return base
        rows = [
            ('session.start', {'sessionId': 's1'}),
            ('user.message', {'messageId': 't1', 'interactionId': 'interaction', 'content': TASK}),
            ('assistant.turn_start', {'turnId': '0', 'interactionId': 'interaction'}),
            ('tool.execution_start', {'toolName': 'read', 'toolCallId': 'c1', 'arguments': {'path': ARGUMENT}}),
            ('tool.execution_complete', {'toolCallId': 'c1', 'success': False, 'error': {'message': RAW}}),
            ('assistant.turn_end', {'turnId': '0'}),
        ]
        write_records(path, [dict(type=k, id='event-' + str(i), data=v, timestamp=NOW)
                             for i, (k, v) in enumerate(rows)])
        write_records(self.exporter, [dict(type='span', traceId='trace', spanId='span', attributes={
            'gen_ai.operation.name': 'chat', 'gen_ai.conversation.id': 's1',
            'github.copilot.interaction_id': 'interaction', 'github.copilot.turn_id': 0,
            'gen_ai.usage.input_tokens': inputs, 'gen_ai.usage.output_tokens': outputs,
            'gen_ai.usage.cache_read.input_tokens': 10, 'gen_ai.usage.cache_write.input_tokens': 0})])
        return dict(sessionId='s1', transcriptPath=str(path), timestamp=NOW + 1, stopReason='end_turn')

    def assert_private_data_absent(self, reply):
        state_bytes = b''.join(path.read_bytes() for path in self.data.rglob('*') if path.is_file())
        for marker in (TASK, RAW, ARGUMENT):
            self.assertNotIn(marker, json.dumps(reply))
            self.assertNotIn(marker.encode(), state_bytes)

    def test_exact_threshold_near_miss_and_incomplete_stops_never_review(self):
        with patch.object(dispatch.reviewer, 'review') as review, patch.object(
                dispatch.provider, 'acquire_tokscale_evidence') as price:
            for client in CLIENTS:
                for amount in (LIMIT - 1, LIMIT):
                    with self.subTest(client=client, amount=amount):
                        self.assertEqual(self.run_event(client, self.native_stop(client, amount)), {})
                payload = self.native_stop(client, LIMIT + 1)
                if client == 'copilot':
                    payload['stopReason'] = 'error'
                elif client == 'cursor':
                    payload['status'] = 'aborted'
                else:
                    payload['stop_hook_active'] = True
                self.assertEqual(self.run_event(client, payload), {})
        review.assert_not_called()
        price.assert_not_called()

    def test_abnormal_each_native_contract_gets_the_shared_report_once(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                result = {'outcome': 'succeeded', 'rows': [usage_row(client)]}
                with patch.object(dispatch.reviewer, 'review', return_value=('abnormal', 'redundant_work')) as review, \
                        patch.object(dispatch.provider, 'acquire_tokscale_evidence', return_value=result) as price:
                    payload = self.native_stop(client, LIMIT + 1)
                    reply = self.run_event(client, payload)
                    message_key = {'cursor': 'followup_message', 'copilot': 'reason'}.get(client, 'systemMessage')
                    expected_keys = {message_key, 'decision'} if client == 'copilot' else {message_key}
                    self.assertEqual(set(reply), expected_keys)
                    if client == 'copilot':
                        self.assertEqual(reply['decision'], 'block')
                    self.assertIn('| Total tokens | 10,000,001 | 16,000,200 |', reply[message_key])
                    self.assertIn('| Estimated API-equivalent cost (USD) | - | $4.25 |', reply[message_key])
                    task, facts = review.call_args.args
                    self.assertEqual(task, TASK)
                    self.assertEqual(facts['total_tokens'], LIMIT + 1)
                    self.assertNotIn('turn_id', facts)
                    self.assertNotIn('signature', json.dumps(facts))
                    self.assertNotIn(ARGUMENT, json.dumps(facts))
                    self.assertNotIn(RAW, json.dumps(facts))
                    self.assertEqual(self.run_event(client, payload), {})
                    if client == 'cursor':
                        self.assertEqual(self.run_event(client, dict(payload, generation_id='continuation', loop_count=1)), {})
                        self.assertEqual(dispatch.state.latest('cursor', 's1')['failed_tools'], 1)
                    review.assert_called_once()
                    price.assert_called_once_with(client, 's1', None, None)
                    self.assert_private_data_absent(reply)

    def test_reasonable_is_silent_and_inconclusive_reports_no_price(self):
        for client, verdict, reason in (('codex', 'reasonable', 'task_scope'),
                                        ('qoder', 'inconclusive', 'insufficient_evidence')):
            with self.subTest(verdict=verdict), patch.object(dispatch.reviewer, 'review',
                    return_value=(verdict, reason)) as review, patch.object(
                    dispatch.provider, 'acquire_tokscale_evidence') as price:
                payload = self.native_stop(client, LIMIT + 1)
                reply = self.run_event(client, payload)
                if verdict == 'reasonable':
                    self.assertEqual(reply, {})
                else:
                    self.assertIn('inconclusive', reply['systemMessage'].lower())
                    self.assertNotIn('$', reply['systemMessage'])
                self.assertEqual(self.run_event(client, payload), {})
                review.assert_called_once()
                price.assert_not_called()

    def test_delayed_cursor_stop_never_reviews_an_older_task(self):
        older = self.native_stop('cursor', LIMIT + 1)
        newer = dict(older, generation_id='t2', input_tokens=100, output_tokens=2)
        self.run_event('cursor', dict(newer, hook_event_name='beforeSubmitPrompt', prompt='next'), 'prompt')
        with patch.object(dispatch.reviewer, 'review') as review, patch.object(
                dispatch.provider, 'acquire_tokscale_evidence') as price:
            self.assertFalse(self.run_event('cursor', newer))
            self.assertFalse(self.run_event('cursor', older))
            self.assertEqual(dispatch.state.latest('cursor', 's1')['total_tokens'], 102)
            review.assert_not_called()
            price.assert_not_called()

    def test_later_qoder_turn_with_hidden_usage_invalidates_manual_count(self):
        payload = self.native_stop('qoder', 100)
        self.assertFalse(self.run_event('qoder', payload))
        self.assertEqual(dispatch.state.latest('qoder', 's1')['total_tokens'], 100)
        with Path(payload['transcript_path']).open('a', encoding='utf-8') as stream:
            for event in (
                {'sessionId': 's1', 'type': 'user', 'uuid': 't2', 'message': {'content': 'new'}},
                {'sessionId': 's1', 'type': 'assistant', 'message': {'id': 'm2', 'content': 'answer'}},
            ):
                stream.write(json.dumps(event) + '\n')
        with patch.object(dispatch.reviewer, 'review') as review:
            self.assertFalse(self.run_event('qoder', payload))
            self.assertIsNone(dispatch.state.latest('qoder', 's1'))
            review.assert_not_called()

    def test_provider_decode_and_cleanup_errors_preserve_once_only_report(self):
        from session_diagnostics import cursor
        payload = self.native_stop('cursor', LIMIT + 1)
        broken = UnicodeDecodeError('utf-8', b'x', 0, 1, 'invalid data')
        with patch.object(dispatch.reviewer, 'review', return_value=('abnormal', 'redundant_work')) as review, \
             patch.object(dispatch.provider, 'acquire_tokscale_evidence', side_effect=broken) as price, \
             patch.object(cursor, 'discard_tools', side_effect=OSError('fixture')):
            result = self.run_event('cursor', payload)
            self.assertIn('Tokscale lookup failed', result['followup_message'])
            self.assertIn('| Estimated API-equivalent cost (USD) | - | - |', result['followup_message'])
            self.assertFalse(self.run_event('cursor', payload))
            self.assert_private_data_absent(result)
            review.assert_called_once()
            price.assert_called_once()

    def test_existing_cursor_and_copilot_stop_restoration_survives_report(self):
        for client, key in (('cursor', 'followup_message'), ('copilot', 'reason')):
            with self.subTest(client=client):
                payload = self.native_stop(client, LIMIT + 1)
                compact = subprocess.run([sys.executable, str(RULES), '--harness', client, '--event', 'compact'],
                                         input=json.dumps(payload), capture_output=True, text=True, check=True)
                self.assertFalse(compact.stderr)
                with patch.object(dispatch.reviewer, 'review', return_value=('inconclusive', 'insufficient_evidence')):
                    reply = self.run_event(client, payload)
                self.assertIn('<smartkit-rule-file', reply[key])
                self.assertIn('diagnosis inconclusive', reply[key])
                self.assertEqual(self.run_event(client, payload), {})

    @unittest.skipIf(os.name == 'nt', 'Exercises the POSIX native launchers')
    def test_registered_stop_commands_emit_the_native_json_when_review_is_unconfigured(self):
        names = {'codex': 'Stop', 'cursor': 'stop', 'copilot': 'agentStop', 'qoder': 'Stop'}
        env = dict(os.environ, PLUGIN_ROOT=str(ROOT), CURSOR_PLUGIN_ROOT=str(ROOT),
                   CLAUDE_PLUGIN_ROOT=str(ROOT), QODER_PLUGIN_ROOT=str(ROOT),
                   SMARTKIT_DIAGNOSTICS_BASE_URL='', SMARTKIT_DIAGNOSTICS_MODEL='')
        for client, event_name in names.items():
            with self.subTest(client=client):
                hooks = json.loads((ROOT / 'hooks' / (client + '.json')).read_text(encoding='utf-8'))
                handlers = hooks['hooks'][event_name][0]
                handler = handlers['hooks'][0] if 'hooks' in handlers else handlers
                if client == 'qoder':
                    command = [handler['command']] + [
                        arg.replace('${QODER_PLUGIN_ROOT}', str(ROOT)) for arg in handler['args']]
                else:
                    # The native clients expand their plugin-root variable in the registered command.
                    command = ['sh', '-c', handler.get('bash') or handler['command']]
                payload = self.native_stop(client, LIMIT + 1)
                finished = subprocess.run(command, env=env, input=json.dumps(payload), capture_output=True,
                                          text=True, timeout=10, check=True)
                self.assertFalse(finished.stderr)
                reply = json.loads(finished.stdout)
                key = {'cursor': 'followup_message', 'copilot': 'reason'}.get(client, 'systemMessage')
                self.assertIn('inconclusive', reply[key].lower())
                self.assert_private_data_absent(reply)

    def test_missing_provider_preserves_abnormal_finding_and_turn_usage(self):
        with patch.dict(os.environ, PATH=''), patch.object(dispatch.reviewer, 'review',
                return_value=('abnormal', 'failed_retries')):
            reply = self.run_event('codex', self.native_stop('codex', LIMIT + 1))
        message = reply['systemMessage']
        self.assertIn('Tokscale lookup failed', message)
        self.assertIn('| Total tokens | 10,000,001 | 10,000,001 |', message)
        self.assertIn('| Estimated API-equivalent cost (USD) | - | - |', message)

    def test_cli_sends_one_tool_free_request_to_loopback_and_handles_missing_tokscale(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append((self.path, body))
                response = {'choices': [{'message': {'content': json.dumps(
                    {'verdict': 'abnormal', 'reason': 'failed_retries'})}}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(response).encode())

            def log_message(self, *args):
                pass

        try:
            server = HTTPServer(('127.0.0.1', 0), Handler)
        except PermissionError:
            self.skipTest('This sandbox prohibits loopback sockets')
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            env = dict(os.environ, SMARTKIT_DIAGNOSTICS_BASE_URL='http://127.0.0.1:%d/v1' % server.server_port,
                       SMARTKIT_DIAGNOSTICS_MODEL='fixture-model', SMARTKIT_DIAGNOSTICS_API_KEY='', PATH='')
            payload = self.native_stop('codex', LIMIT + 1)
            completed = subprocess.run([sys.executable, str(GATE), '--harness', 'codex', '--event', 'stop'],
                                       env=env, input=json.dumps(payload), capture_output=True, text=True,
                                       timeout=10, check=True)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
        self.assertFalse(completed.stderr)
        reply = json.loads(completed.stdout)
        self.assertIn('Tokscale lookup failed', reply['systemMessage'])
        self.assertIn('| Estimated API-equivalent cost (USD) | - | - |', reply['systemMessage'])
        self.assert_private_data_absent(reply)
        self.assertEqual(len(requests), 1)
        path, body = requests[0]
        self.assertEqual(path, '/v1/chat/completions')
        self.assertEqual(body['model'], 'fixture-model')
        self.assertFalse(body.get('tools'))
        user = json.loads(body['messages'][1]['content'])
        self.assertEqual(user['user_task'], TASK)
        self.assertEqual(user['observations']['max_identical_failures'], 1)
        self.assertNotIn(RAW, json.dumps(body))
        self.assertNotIn(ARGUMENT, json.dumps(body))


if __name__ == '__main__':
    unittest.main()
