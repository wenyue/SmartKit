"""Exercise native Stop continuations, one-use review tickets, and report delivery."""

import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from runtime.session_diagnostics import dispatch
from session_diagnostics import provider


ROOT = Path(__file__).resolve().parents[1]
FINISH = ROOT / 'runtime' / 'session_diagnostics' / 'finish.py'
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


def shell_result(client, command, signal, session='s1'):
    if client == 'cursor':
        return dict(hook_event_name='postToolUse', conversation_id=session, generation_id='continuation',
                    tool_name='Shell', tool_use_id='review-result', tool_input={'command': command},
                    tool_output=json.dumps({'exitCode': 0, 'stdout': signal}))
    if client == 'copilot':
        return dict(sessionId=session, timestamp=NOW + 1, cwd='/project', toolName='bash',
                    toolArgs={'command': command}, toolResult={'resultType': 'success', 'textResultForLlm': signal})
    response = signal if client == 'codex' else {'stdout': signal, 'stderr': ''}
    return dict(hook_event_name='PostToolUse', session_id=session, tool_name='Bash',
                tool_use_id='review-result', tool_input={'command': command}, tool_response=response)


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
        output, errors = io.StringIO(), io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))), \
                redirect_stdout(output), redirect_stderr(errors):
            code = dispatch.main(['--harness', client, '--event', event])
        if event == 'stop':
            return self.stop_message(client, code, output.getvalue(), errors.getvalue())
        self.assertEqual(code, 0)
        self.assertFalse(errors.getvalue())
        return json.loads(output.getvalue()) if output.getvalue() else {}

    def stop_message(self, client, code, stdout, stderr):
        if client == 'qoder' and stderr:
            self.assertEqual(code, 2)
            self.assertFalse(stdout)
            return stderr.strip()
        self.assertEqual(code, 0, stderr)
        self.assertFalse(stderr)
        if not stdout:
            return ''
        reply = json.loads(stdout)
        if client == 'cursor':
            self.assertEqual(set(reply), {'followup_message'})
            return reply['followup_message']
        self.assertIn(client, ('codex', 'copilot'))
        self.assertEqual(set(reply), {'decision', 'reason'})
        self.assertEqual(reply['decision'], 'block')
        return reply['reason']

    def context(self, client, reply):
        if not reply:
            return ''
        if client in ('codex', 'qoder'):
            self.assertEqual(set(reply), {'hookSpecificOutput'})
            nested = reply['hookSpecificOutput']
            self.assertEqual(set(nested), {'hookEventName', 'additionalContext'})
            self.assertEqual(nested['hookEventName'], 'PostToolUse')
            return nested['additionalContext']
        field = 'additional_context' if client == 'cursor' else 'additionalContext'
        self.assertEqual(set(reply), {field})
        return reply[field]

    def post_result(self, client, ticket, verdict, reason):
        command = shlex.join(['python', str(FINISH), ticket, verdict, reason])
        signal = f'SMARTKIT_REVIEW_RESULT {ticket} {verdict} {reason}\n'
        event = shell_result(client, command, signal)
        return self.context(client, self.run_event(client, event, 'tool'))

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

    def handoff(self, message, helper=FINISH):
        self.assert_private_data_absent(message)
        self.assertRegex(message.lower(), r'\b(one|once|single|1)\b[^\n.]*?sub-?agent')
        self.assertRegex(message.lower(), r'read[- ]only')
        self.assertNotIn('| Metric |', message)
        records = []
        for line in message.splitlines():
            if line.startswith('{') and '"ticket"' in line:
                records.append(json.loads(line))
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(set(record), {'ticket', 'turn_id', 'has_task', 'observations'})
        self.assertTrue(all(type(value) is int for value in record['observations'].values()))
        ticket = record['ticket']
        self.assertRegex(ticket, r'^[0-9a-f]{32}\Z')
        commands = [line for line in message.splitlines() if str(helper) in line and ticket in line]
        self.assertEqual(len(commands), 1)
        command = shlex.split(commands[0].strip('` '))
        self.assertEqual(command, ['python', str(helper), ticket, 'VERDICT', 'REASON'])
        return record

    def test_exact_threshold_near_miss_and_incomplete_stops_never_review(self):
        with patch.object(provider, 'acquire_tokscale_evidence') as price:
            for client in CLIENTS:
                for amount in (LIMIT - 1, LIMIT):
                    with self.subTest(client=client, amount=amount), patch.dict(os.environ, {
                        'SMARTKIT_DIAGNOSTICS_STATE_DIR': str(self.data / str(amount)),
                    }):
                        self.assertFalse(self.run_event(client, self.native_stop(client, amount)))
                payload = self.native_stop(client, LIMIT + 1)
                child = dict(payload, agent_id='child-review', agentId='child-review')
                self.assertFalse(self.run_event(client, child))
                if client == 'copilot':
                    payload['stopReason'] = 'error'
                elif client == 'cursor':
                    payload['status'] = 'aborted'
                else:
                    payload['stop_hook_active'] = True
                self.assertFalse(self.run_event(client, payload))
        price.assert_not_called()

    def test_all_native_stops_issue_one_ticket_and_finish_prices_only_once(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                result = {'outcome': 'succeeded', 'rows': [usage_row(client)]}
                with patch.object(provider, 'acquire_tokscale_evidence', return_value=result) as price:
                    payload = self.native_stop(client, LIMIT + 1)
                    message = self.run_event(client, payload)
                    self.assertNotIn('diagnose-agent-session', message)
                    record = self.handoff(message)
                    ticket = record['ticket']
                    self.assertEqual(record['turn_id'], 't1')
                    self.assertTrue(record['has_task'])
                    observations = record['observations']
                    self.assertEqual(observations['total_tokens'], LIMIT + 1)
                    self.assertNotIn('turn_id', observations)
                    self.assertNotIn('signature', json.dumps(record))
                    if client != 'qoder':
                        self.assertEqual(observations['max_identical_failures'], 1)
                    self.assertFalse(self.run_event(client, payload))
                    if client == 'cursor':
                        self.assertFalse(self.run_event(client, dict(payload, generation_id='continuation', loop_count=1)))
                        self.assertEqual(dispatch.state.latest('cursor', 's1')['failed_tools'], 1)
                    price.assert_not_called()
                    message = self.post_result(client, ticket, 'abnormal', 'redundant_work')
                    self.assertIn('| Total tokens | 10,000,001 | 16,000,200 |', message)
                    self.assertIn('| Estimated API-equivalent cost (USD) | - | $4.25 |', message)
                    self.assert_private_data_absent(message)
                    self.assertEqual(self.post_result(client, ticket, 'abnormal', 'redundant_work'), '')
                    self.assertFalse(self.run_event(client, payload))
                    price.assert_called_once_with(client, 's1', None, None)

    def test_reasonable_and_inconclusive_verdicts_skip_pricing(self):
        samples = (
            ('codex', 'reasonable', 'task_scope'), ('cursor', 'inconclusive', 'insufficient_evidence'),
            ('qoder', 'inconclusive', 'reviewer_unavailable'),
        )
        with patch.object(provider, 'acquire_tokscale_evidence') as price:
            for client, verdict, reason in samples:
                with self.subTest(client=client, reason=reason):
                    payload = self.native_stop(client, LIMIT + 1)
                    message = self.run_event(client, payload)
                    if reason == 'reviewer_unavailable':
                        self.assertIn('reviewer_unavailable', message)
                    ticket = self.handoff(message)['ticket']
                    report = self.post_result(client, ticket, verdict, reason)
                    if verdict == 'reasonable':
                        self.assertEqual(report, '')
                    else:
                        self.assertIn('inconclusive', report.lower())
                        self.assertNotIn('$', report)
                    self.assertEqual(self.post_result(client, ticket, verdict, reason), '')
            price.assert_not_called()

    def test_only_matching_parent_shell_results_can_consume_the_ticket(self):
        for client in CLIENTS:
            with self.subTest(client=client), patch.object(provider, 'acquire_tokscale_evidence') as price:
                stop = self.native_stop(client, LIMIT + 1)
                ticket = self.handoff(self.run_event(client, stop))['ticket']
                command = shlex.join(['python', str(FINISH), ticket, 'abnormal', 'failed_retries'])
                signal = f'SMARTKIT_REVIEW_RESULT {ticket} abnormal failed_retries\n'
                child = shell_result(client, command, signal)
                if client == 'cursor':
                    child.update(conversation_id='child-review', parent_conversation_id='s1')
                else:
                    child['agentId' if client == 'copilot' else 'agent_id'] = 'child-review'
                other_client = 'cursor' if client == 'codex' else 'codex'
                for harness, event in (
                    (client, child), (client, shell_result(client, command, signal, session='other')),
                    (other_client, shell_result(other_client, command, signal)),
                    (client, shell_result(client, command.replace(str(FINISH), '/other/finish.py'), signal)),
                    (client, shell_result(client, command, RAW)),
                ):
                    self.assertFalse(self.run_event(harness, event, 'tool'))
                price.assert_not_called()
                report = self.post_result(client, ticket, 'inconclusive', 'insufficient_evidence')
                self.assertIn('inconclusive', report.lower())
                self.assert_private_data_absent(report)
                price.assert_not_called()

    def test_missing_task_does_not_accept_an_abnormal_finding(self):
        payload = self.native_stop('cursor', LIMIT + 1)
        Path(payload['transcript_path']).unlink()
        message = self.run_event('cursor', payload)
        self.assertRegex(message.lower(), r'child[^.]*task (?:marked )?(?:unavailable|missing)')
        handoff = self.handoff(message)
        self.assertFalse(handoff['has_task'])
        with patch.object(provider, 'acquire_tokscale_evidence') as price:
            report = self.post_result('cursor', handoff['ticket'], 'abnormal', 'disproportionate_work')
        self.assertIn('inconclusive', report.lower())
        self.assertIn('task', report.lower())
        self.assertNotIn('$', report)
        price.assert_not_called()

    def test_cursor_foreign_or_child_callback_cannot_redeem_parent_ticket(self):
        ticket = self.handoff(self.run_event('cursor', self.native_stop('cursor', LIMIT + 1)))['ticket']
        command = shlex.join(['python', str(FINISH), ticket, 'abnormal', 'failed_retries'])
        marker = f'SMARTKIT_REVIEW_RESULT {ticket} abnormal failed_retries\n'
        event = shell_result('cursor', command, marker)
        with patch.object(provider, 'acquire_tokscale_evidence', return_value={'outcome': 'failed', 'rows': []}) as price:
            for conflicting in (dict(conversation_id='other', session_id='s1'),
                                dict(parent_conversation_id='s1'), dict(sessionId='other')):
                with self.subTest(conflicting=conflicting):
                    self.assertFalse(self.run_event('cursor', dict(event, **conflicting), 'tool'))
                    price.assert_not_called()
            self.assertIn('Abnormal', self.run_event('cursor', event, 'tool')['additional_context'])
            price.assert_called_once()

    def test_copilot_serialized_arguments_and_vscode_tool_result(self):
        for variant in ('camelcase', 'vscode'):
            with self.subTest(variant=variant), patch.dict(os.environ, {
                'SMARTKIT_DIAGNOSTICS_STATE_DIR': str(self.data / variant),
            }):
                handoff = self.run_event('copilot', self.native_stop('copilot', LIMIT + 1))
                ticket = self.handoff(handoff)['ticket']
                command = handoff.splitlines()[-1].replace('VERDICT REASON', 'abnormal failed_retries')
                signal = f'SMARTKIT_REVIEW_RESULT {ticket} abnormal failed_retries\n'
                if variant == 'camelcase':
                    event = shell_result('copilot', command, signal)
                    event['toolArgs'] = json.dumps(event['toolArgs'])
                    invalid = dict(event, toolArgs='{')
                else:
                    event = dict(hook_event_name='PostToolUse', session_id='s1', tool_name='Bash',
                                 timestamp='2026-01-01T00:00:01Z', cwd='/project', tool_input={'command': command},
                                 tool_result={'result_type': 'success', 'text_result_for_llm': signal})
                    invalid = dict(event, tool_result=dict(event['tool_result'], result_type='failure'))
                result = {'outcome': 'succeeded', 'rows': [usage_row('copilot')]}
                with patch.object(provider, 'acquire_tokscale_evidence', return_value=result) as price:
                    self.assertFalse(self.run_event('copilot', invalid, 'tool'))
                    price.assert_not_called()
                    report = self.context('copilot', self.run_event('copilot', event, 'tool'))
                    self.assertIn('| Estimated API-equivalent cost (USD) | - | $4.25 |', report)
                    self.assertFalse(self.run_event('copilot', event, 'tool'))
                    price.assert_called_once_with('copilot', 's1', None, None)

    def test_free_text_reason_cannot_enter_the_report_or_trigger_pricing(self):
        payload = self.native_stop('copilot', LIMIT + 1)
        ticket = self.handoff(self.run_event('copilot', payload))['ticket']
        rejected = subprocess.run([sys.executable, str(FINISH), ticket, 'abnormal', RAW], capture_output=True,
                                  cwd=self.root, text=True, timeout=10)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertFalse(rejected.stdout)
        self.assert_private_data_absent(rejected.stderr)
        with patch.object(provider, 'acquire_tokscale_evidence') as price:
            message = self.post_result('copilot', ticket, 'inconclusive', 'insufficient_evidence')
        self.assertIn('inconclusive', message.lower())
        self.assert_private_data_absent(message)
        price.assert_not_called()

    def test_delayed_cursor_stop_never_reviews_an_older_task(self):
        older = self.native_stop('cursor', LIMIT + 1)
        newer = dict(older, generation_id='t2', input_tokens=100, output_tokens=2)
        self.run_event('cursor', dict(newer, hook_event_name='beforeSubmitPrompt', prompt='next'), 'prompt')
        self.assertFalse(self.run_event('cursor', newer))
        self.assertFalse(self.run_event('cursor', older))
        self.assertEqual(dispatch.state.latest('cursor', 's1')['total_tokens'], 102)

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
        self.assertFalse(self.run_event('qoder', payload))
        self.assertIsNone(dispatch.state.latest('qoder', 's1'))

    def test_provider_decode_and_cleanup_errors_preserve_once_only_report(self):
        from session_diagnostics import cursor
        payload = self.native_stop('cursor', LIMIT + 1)
        broken = UnicodeDecodeError('utf-8', b'x', 0, 1, 'invalid data')
        with patch.object(cursor, 'discard_tools', side_effect=OSError('fixture')):
            ticket = self.handoff(self.run_event('cursor', payload))['ticket']
        with patch.object(provider, 'acquire_tokscale_evidence', side_effect=broken) as price:
            result = self.post_result('cursor', ticket, 'abnormal', 'redundant_work')
            self.assertIn('Tokscale lookup failed', result)
            self.assertIn('| Estimated API-equivalent cost (USD) | - | - |', result)
            self.assertFalse(self.run_event('cursor', payload))
            self.assertFalse(self.post_result('cursor', ticket, 'abnormal', 'redundant_work'))
            self.assert_private_data_absent(result)
            price.assert_called_once()

    def test_pending_cursor_and_copilot_rule_restoration_survives_handoff(self):
        for client in ('cursor', 'copilot'):
            with self.subTest(client=client):
                payload = self.native_stop(client, LIMIT + 1)
                compact = subprocess.run([sys.executable, str(RULES), '--harness', client, '--event', 'compact'],
                                         input=json.dumps(payload), capture_output=True, text=True, check=True)
                self.assertFalse(compact.stderr)
                message = self.run_event(client, payload)
                self.assertIn('<smartkit-rule-file', message)
                self.handoff(message)
                self.assertFalse(self.run_event(client, payload))

    def registered_hook(self, installed, env, client, event, payload):
        hooks = json.loads((installed / 'hooks' / (client + '.json')).read_text(encoding='utf-8'))
        handlers = hooks['hooks'][event][0]
        handler = handlers['hooks'][0] if 'hooks' in handlers else handlers
        if client == 'qoder':
            command = [handler['command']] + [
                arg.replace('${QODER_PLUGIN_ROOT}', str(installed)) for arg in handler['args']]
        else:
            command = ['sh', '-c', handler.get('bash') or handler['command']]
        return subprocess.run(command, input=json.dumps(payload), env=env, cwd=self.root,
                              capture_output=True, text=True, timeout=10)

    @unittest.skipIf(os.name == 'nt', 'Exercises the POSIX native launchers')
    def test_registered_stop_and_tool_hooks_work_with_read_only_parent_state(self):
        stop_names = {'codex': 'Stop', 'cursor': 'stop', 'copilot': 'agentStop', 'qoder': 'Stop'}
        installed = self.root / 'SmartKit plugin'
        for directory in ('runtime', 'rules', 'hooks'):
            shutil.copytree(ROOT / directory, installed / directory, ignore=shutil.ignore_patterns('__pycache__'))
        helper = installed / FINISH.relative_to(ROOT)
        host_bin = self.root / 'bin'
        host_bin.mkdir()
        for name in ('python', 'sh', 'dirname'):
            (host_bin / name).symlink_to(sys.executable if name == 'python' else shutil.which(name))
        env = dict(os.environ, PLUGIN_ROOT=str(installed), CURSOR_PLUGIN_ROOT=str(installed),
                   CLAUDE_PLUGIN_ROOT=str(installed), QODER_PLUGIN_ROOT=str(installed), PATH=str(host_bin))
        # An ordinary file cannot hold the state database, even when the test runs as root.
        blocked = self.root / 'inaccessible-user-state'
        blocked.touch()
        sandbox = dict(env, SMARTKIT_DIAGNOSTICS_STATE_DIR=str(blocked / 'diagnostics'))
        for client, stop_name in stop_names.items():
            with self.subTest(client=client):
                stop = self.registered_hook(installed, env, client, stop_name, self.native_stop(client, LIMIT + 1))
                handoff = self.stop_message(client, stop.returncode, stop.stdout, stop.stderr)
                ticket = self.handoff(handoff, helper)['ticket']
                command = next(line for line in handoff.splitlines() if str(helper) in line and ticket in line)
                command = command.replace('VERDICT REASON', 'abnormal failed_retries')
                signal = subprocess.run(['sh', '-c', command], env=sandbox, cwd=self.root, check=True,
                                        capture_output=True, text=True, timeout=10)
                self.assertFalse(signal.stderr)
                self.assertEqual(signal.stdout, f'SMARTKIT_REVIEW_RESULT {ticket} abnormal failed_retries\n')
                event = shell_result(client, command, signal.stdout)
                tool_name = 'postToolUse' if client in ('cursor', 'copilot') else 'PostToolUse'
                post = self.registered_hook(installed, env, client, tool_name, event)
                self.assertEqual(post.returncode, 0, post.stderr)
                self.assertFalse(post.stderr)
                report = self.context(client, json.loads(post.stdout))
                self.assertIn('Tokscale lookup failed', report)
                self.assertIn('| Estimated API-equivalent cost (USD) | - | - |', report)
                self.assert_private_data_absent(report)
                replay = self.registered_hook(installed, env, client, tool_name, event)
                self.assertEqual(replay.returncode, 0, replay.stderr)
                self.assertFalse(replay.stdout)
                self.assertFalse(replay.stderr)


if __name__ == '__main__':
    unittest.main()
