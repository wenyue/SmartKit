"""Exercise native Stop counters, passive usage notices, and independent Rule restoration."""

import io
import json
import os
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
RULES = ROOT / 'runtime' / 'rules' / 'dispatch.py'
CLIENTS = ('codex', 'cursor', 'copilot', 'qoder')
TASK = 'Reconcile the fictional invoice TEST-PRIVATE-TASK.'
RAW = 'TEST-PRIVATE-OUTPUT'
ARGUMENT = 'TEST-PRIVATE-ARGUMENT'
NOW = 1767225600000
LIMIT = 20_000_000


def write_records(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')


class SessionGateIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / 'state'
        self.exporter = self.root / 'otel.jsonl'
        settings = self.root / 'smartkit/config.toml'
        settings.parent.mkdir()
        settings.write_text('[session_diagnostics]\nstate_dir = ' + json.dumps(str(self.data / 'session-diagnostics')),
                            encoding='utf-8')
        env = patch.dict(os.environ, {
            'PLUGIN_DATA': str(self.data), 'PLUGIN_ROOT': str(ROOT),
            'COPILOT_OTEL_FILE_EXPORTER_PATH': str(self.exporter), 'XDG_CONFIG_HOME': tmp.name, 'LOCALAPPDATA': tmp.name,
        })
        env.start()
        self.addCleanup(env.stop)

    def run_event(self, client, payload, *, expect_progress_before_restoration=False):
        output, errors = io.StringIO(), io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))), \
                redirect_stdout(output), redirect_stderr(errors):
            code = dispatch.main(['--harness', client, '--event', 'stop'])
        self.assertEqual(code, 0, errors.getvalue())
        self.assertFalse(errors.getvalue())
        events = [json.loads(line) for line in output.getvalue().splitlines()]
        if expect_progress_before_restoration:
            self.assertEqual(len(events), 2)
            self.assertEqual(set(events[0]), {'type', 'message'})
            self.assertEqual(events[0]['type'], 'progress')
            self.assertIn('20,000,001', events[0]['message'])
            return events[1]
        self.assertLessEqual(len(events), 1)
        return events[0] if events else {}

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
                    'input_tokens': inputs, 'output_tokens': outputs, 'cached_input_tokens': 10,
                    'cache_write_input_tokens': 0}}}),
            ]
            write_records(path, [dict(type=k, payload=v, timestamp='2026-01-01T00:00:00Z') for k, v in rows])
            return dict(base, turn_id='t1')
        if client == 'cursor':
            return dict(conversation_id='s1', generation_id='t1', hook_event_name='stop',
                        status='completed', loop_count=0, input_tokens=inputs, output_tokens=outputs,
                        cache_read_tokens=10, cache_write_tokens=0)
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

    def test_exact_threshold_near_miss_and_incomplete_stops_are_silent(self):
        with patch.object(provider, 'acquire_tokscale_evidence') as price:
            for client in CLIENTS:
                for amount in (LIMIT - 1, LIMIT):
                    with self.subTest(client=client, amount=amount), patch.object(
                            dispatch.state, 'state_root', return_value=self.data / str(amount)):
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

    def test_above_threshold_only_passive_hosts_notify_and_replays_are_silent(self):
        with patch.object(provider, 'acquire_tokscale_evidence') as price:
            for client in CLIENTS:
                with self.subTest(client=client):
                    payload = self.native_stop(client, LIMIT + 1)
                    reply = self.run_event(client, payload)
                    if client != 'cursor':
                        tools = ('Tool calls completed 1, failed 1' if client != 'qoder'
                                 else 'Tool calls completed 0, failed 0')
                        summary = (
                            '**Turn usage: 20,000,001 tokens**\n'
                            'Cache reads 10 (hit rate 0.00%) · Uncached input 19,999,990 · '
                            'Output (including reasoning) 1\n' + tools + '\n\n'
                            'If the figures look unexpected, run `$smartkit:diagnose-agent-session` for a diagnosis.'
                        )
                        expected = ({'type': 'progress', 'message': summary} if client == 'copilot'
                                    else {'systemMessage': summary})
                        self.assertEqual(reply, expected)
                    else:
                        self.assertEqual(reply, {})
                        saved = dispatch.state.latest(client, 's1')
                        self.assertEqual(saved['total_tokens'], LIMIT + 1)
                        self.assertNotIn('completed_tools', saved)
                        self.assertNotIn('failed_tools', saved)
                    self.assert_private_data_absent(reply)
                    self.assertEqual(self.run_event(client, payload), {})
        price.assert_not_called()

    def test_codex_notice_keeps_confirmed_calls_across_unknown_items(self):
        payload = self.native_stop('codex', LIMIT + 1)
        path = Path(payload['transcript_path'])
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        items = [
            dict(type='future_tool_call', arguments=ARGUMENT),
            dict(type='web_search_call', status='completed'),
            dict(type='custom_tool_call', call_id='c2'),
            dict(type='custom_tool_call_output', call_id='c2', output=RAW),
            dict(type='custom_tool_call_output', call_id='c2', output=RAW),
            dict(type='function_call', call_id='pending'),
        ]
        rows[-1:-1] = [dict(type='response_item', payload=item) for item in items]
        write_records(path, rows)
        reply = self.run_event('codex', payload)
        self.assertIn('Tool calls completed at least 3\n\n', reply['systemMessage'])
        self.assert_private_data_absent(reply)

    def test_codex_notice_distinguishes_missing_tool_evidence_from_zero(self):
        payload = self.native_stop('codex', LIMIT + 1)
        path = Path(payload['transcript_path'])
        rows = [row for row in map(json.loads, path.read_text().splitlines()) if row['type'] != 'response_item']
        write_records(path, rows)
        self.assertIn('Tool calls completed 0, failed 0', dispatch.check_stop('codex', payload))
        rows.insert(-1, dict(type='response_item', payload=dict(type='future_tool_call')))
        write_records(path, rows)
        with patch.object(dispatch.state, 'state_root', return_value=self.data / 'unknown'):
            self.assertIn('Tool calls completed -\n\n', dispatch.check_stop('codex', payload))

    def test_chinese_notice_uses_all_input_and_labels_partial_tool_counts(self):
        counts = {
            'total_tokens': 22_418_760, 'input_tokens': 22_402_400, 'cache_read': 22_302_400,
            'cache_write': 0, 'output_tokens': 16_360, 'completed_tools': 47, 'failed_tools': 0,
        }
        hint = '如果觉得数据不合理，可以调用 `$smartkit:diagnose-agent-session` 进一步诊断。'
        self.assertEqual(dispatch.report.usage_summary(counts, chinese=True),
                         '**本轮用量 22,418,760 token**\n'
                         '缓存读取 22,302,400（命中率 99.55%）· 未缓存输入 100,000 · 输出（含推理）16,360\n'
                         '工具调用完成 47 次，失败 0 次\n\n' + hint)
        del counts['cache_write']
        partial = dispatch.report.usage_summary(counts, chinese=True)
        self.assertNotIn('未缓存输入', partial)
        self.assertIn('命中率 99.55%', partial)
        counts.update(cache_write=95_000)
        del counts['failed_tools']
        self.assertIn('（命中率 99.55%）· 缓存写入 95,000 · 未缓存输入 5,000',
                      dispatch.report.usage_summary(counts, chinese=True))
        self.assertIn('工具调用完成 47 次\n\n', dispatch.report.usage_summary(counts, chinese=True))
        self.assertEqual(dispatch.report.usage_summary({'total_tokens': LIMIT + 1}, chinese=True),
                         '**本轮用量 20,000,001 token**\n工具调用完成 -\n\n' + hint)
        self.assertIn('工具调用至少完成 1,234 次\n\n', dispatch.report.usage_summary(
            {'total_tokens': LIMIT + 1, 'minimum_completed_tools': 1234}, chinese=True))
        settings = self.root / 'smartkit/config.toml'
        settings.write_text('language = "zh"\n' + settings.read_text(encoding='utf-8'), encoding='utf-8')
        native = self.native_stop('codex', LIMIT + 1)
        self.assertTrue(self.run_event('codex', native)['systemMessage'].startswith('**本轮用量 '))

    def test_cursor_snapshot_follows_stop_observations_including_missing_counts(self):
        original = self.native_stop('cursor', LIMIT + 1)
        self.run_event('cursor', original)
        newer = dict(original, generation_id='t2', input_tokens=100, output_tokens=2)
        self.run_event('cursor', newer)
        self.run_event('cursor', original)
        self.assertEqual(dispatch.state.latest('cursor', 's1')['total_tokens'], 102)
        missing = dict(newer, generation_id='t3')
        del missing['output_tokens']
        self.run_event('cursor', missing)
        self.assertIsNone(dispatch.state.latest('cursor', 's1'))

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

    def test_pending_cursor_and_copilot_rule_restoration_is_independent_of_usage(self):
        for client in ('cursor', 'copilot'):
            with self.subTest(client=client):
                payload = self.native_stop(client, LIMIT + 1)
                compact = subprocess.run([sys.executable, str(RULES), '--harness', client, '--event', 'compact'],
                                         input=json.dumps(payload), capture_output=True, text=True, check=True)
                self.assertFalse(compact.stderr)
                reply = self.run_event(client, payload, expect_progress_before_restoration=client == 'copilot')
                if client == 'cursor':
                    self.assertEqual(set(reply), {'followup_message'})
                    restoration = reply['followup_message']
                else:
                    self.assertEqual(set(reply), {'decision', 'reason'})
                    self.assertEqual(reply['decision'], 'block')
                    restoration = reply['reason']
                self.assertIn('<smartkit-rule-file', restoration)
                self.assertNotIn('20,000,001', restoration)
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
    def test_registered_stops_run_from_an_installed_path_with_spaces(self):
        stop_names = {'codex': 'Stop', 'cursor': 'stop', 'copilot': 'agentStop', 'qoder': 'Stop'}
        installed = self.root / 'SmartKit plugin'
        for directory in ('runtime', 'rules', 'hooks'):
            shutil.copytree(ROOT / directory, installed / directory, ignore=shutil.ignore_patterns('__pycache__'))
        host_bin = self.root / 'bin'
        host_bin.mkdir()
        for name in ('python', 'sh', 'dirname'):
            (host_bin / name).symlink_to(sys.executable if name == 'python' else shutil.which(name))
        env = dict(os.environ, PLUGIN_ROOT=str(installed), CURSOR_PLUGIN_ROOT=str(installed),
                   CLAUDE_PLUGIN_ROOT=str(installed), QODER_PLUGIN_ROOT=str(installed), PATH=str(host_bin))
        for client, stop_name in stop_names.items():
            with self.subTest(client=client):
                payload = self.native_stop(client, LIMIT + 1)
                stop = self.registered_hook(installed, env, client, stop_name, payload)
                self.assertEqual(stop.returncode, 0, stop.stderr)
                self.assertFalse(stop.stderr)
                if client in ('codex', 'qoder'):
                    self.assertEqual(set(json.loads(stop.stdout)), {'systemMessage'})
                    self.assertIn('20,000,001', stop.stdout)
                elif client == 'copilot':
                    self.assertEqual(json.loads(stop.stdout)['type'], 'progress')
                    self.assertIn('20,000,001', stop.stdout)
                else:
                    self.assertFalse(stop.stdout)
                replay = self.registered_hook(installed, env, client, stop_name, payload)
                self.assertEqual(replay.returncode, 0, replay.stderr)
                self.assertFalse(replay.stdout)
                self.assertFalse(replay.stderr)


if __name__ == '__main__':
    unittest.main()
