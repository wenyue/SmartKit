"""Exercise the same language choices across Hook protocols and startup checks."""

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'runtime'
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / 'recommended-tools'))

import check_recommended_tools as tools
import hook_language
import user_mcp
from local_web import autostart, service
from local_web.apps import status
from readiness_messages import translated
from session_diagnostics import dispatch

LOCALES = (
    ({'SMARTKIT_LANGUAGE': 'en', 'LC_ALL': 'zh_CN'}, False),
    ({'SMARTKIT_LANGUAGE': 'zh-Hans', 'LANG': 'en_US'}, True),
    ({'LC_ALL': 'EN_us.UTF-8', 'LC_MESSAGES': 'zh'}, False),
    ({'SMARTKIT_LANGUAGE': 'invalid', 'LC_MESSAGES': 'zh_TW', 'LANG': 'en'}, True),
    ({'LC_ALL': 'C', 'LANG': 'en_GB.UTF-8'}, False),
    ({'LANG': 'C.UTF-8', 'LANGUAGE': 'fr:en:zh'}, False),
    ({'LC_ALL': 'C.UTF-8', 'LANG': 'C.UTF-8'}, False),
    ({'SMARTKIT_LANGUAGE': 'invalid', 'LANG': 'fr_FR'}, False),
    ({}, False),
)


class HookLanguageTest(unittest.TestCase):
    def test_language_order(self):
        for environment, expected in LOCALES:
            with self.subTest(environment=environment), patch.dict(os.environ, environment, clear=True):
                self.assertIs(hook_language.chinese(), expected)

    def test_every_bundled_policy_has_chinese_guidance(self):
        for path in (RUNTIME / 'recommended-tools/policies').glob('*.json'):
            policy = json.loads(path.read_text(encoding='utf-8'))
            for group in ('tools', 'required_values', 'config_requirements'):
                for entry in policy.get(group, []):
                    for key in ('install', 'upgrade', 'guidance'):
                        if key in entry:
                            with self.subTest(path=path, entry=entry['id'], key=key):
                                self.assertNotEqual(translated(entry[key]), entry[key])

    def test_session_start_and_stop_use_the_same_language(self):
        policy = tools.load_policy(tools.default_policy_path('qoder'), 'qoder')
        with patch.object(tools, 'run_detector', return_value=None):
            findings = tuple(tools.check_policy(policy))
        result = tools.HookResult(True, findings)
        evidence = dict(session_id='s', turn_id='t', total_tokens=dispatch.THRESHOLD + 1, tools=[])
        for language, question, issue, usage in (
            ('zh', '是否执行上述更新与维护', '未安装此工具', '工具调用完成 0 次'),
            ('en', 'Apply the updates', 'is not installed', 'Tool calls completed 0'),
        ):
            with patch.dict(os.environ, SMARTKIT_LANGUAGE=language):
                for client in ('codex', 'qoder', 'cursor', 'copilot'):
                    with self.subTest(language=language, client=client):
                        reply = json.loads(tools.render_hook_result(result, client, delivery='context'))
                        if client in ('codex', 'qoder'):
                            message = reply['systemMessage']
                            self.assertEqual(message.count('❓ **Q1**'), 1)
                            self.assertNotIn('--approved', message)
                            self.assertNotIn('agent-only', message)
                            context = reply['hookSpecificOutput']['additionalContext']
                            self.assertIn(message.split('❓')[1], context)
                        else:
                            context = reply['additional_context' if client == 'cursor' else 'additionalContext']
                            message = context
                        self.assertIn(question, message)
                        self.assertIn(issue, message)
                        self.assertNotIn('<!-- zh -->', context)
                        self.assertIn('Execute only approved actions', context)
                        self.assertIn('--approved', context)
                with patch('session_diagnostics.codex.collect', return_value=evidence), \
                        patch.object(dispatch.state, 'claim_notice', return_value=True):
                    self.assertIn(usage, dispatch.check_stop('codex', {}))

    def test_autostart_asks_one_localized_question_without_instructions(self):
        with patch.object(autostart, 'inspect_status', return_value=
                          autostart.AutostartStatus(True, None, 'unconfigured', None)):
            result = tools.HookResult(True, tuple(tools.check_local_web_autostart()))
        for language, expected, other in (('zh', '是否启用登录自启动', 'when you sign in'),
                                          ('en', 'when you sign in', '登录自启动')):
            with patch.dict(os.environ, SMARTKIT_LANGUAGE=language):
                reply = json.loads(tools.render_hook_result(result, 'cursor'))
                self.assertIn(expected, reply['user_message'])
                self.assertNotIn(other, reply['user_message'])
                self.assertNotIn('autostart enable', reply['user_message'])
                self.assertFalse(reply['continue'])

    def test_chinese_findings_preserve_command_names_and_versions(self):
        with patch.dict(os.environ, SMARTKIT_LANGUAGE='zh'), patch.object(tools.shutil, 'which', return_value=None):
            missing = tools._mcp_check_finding('service', {'kind': 'command-exists', 'command': 'example-cli'}, ROOT)
            version = tools.check_smartkit_version('copilot', '999.9.1')
            result = tools.HookResult(True, (missing, *version))
            message = json.loads(tools.render_hook_result(result, 'codex'))['systemMessage']
            self.assertIn('找不到命令 example-cli', message)
            self.assertIn('最新版本为 999.9.1', message)
            self.assertIn('copilot plugin update smartkit@wenyue', message)

    def test_status_links_preserve_urls_and_owner_notice(self):
        record = dict(project=str(ROOT), harness='codex', id='project', readiness=dict(
            status='findings', findings=[{'code': 'setup-required'}]))
        apps = {'readiness': 'http://localhost/readiness/', 'setup': 'http://localhost/setup/'}
        for language, title, intro in (('zh', '项目设置与迁移状态', '主人身份验证'),
                                        ('en', 'Project setup and migration status', 'owner authentication')):
            payload = io.StringIO(json.dumps({'cwd': str(ROOT)}))
            with patch.dict(os.environ, SMARTKIT_LANGUAGE=language), patch.object(sys, 'stdin', payload), \
                    patch.object(service, 'record_project'), patch.object(service.config, 'load') as settings, \
                    patch.object(service, 'ensure_service', return_value=dict(mode='applications', apps=apps)), \
                    patch.object(status, 'project_records', return_value=[record]):
                settings.return_value.base_url = 'https://example.org'
                settings.return_value.proxy_token = True
                context = service.hook_project('codex')
                self.assertIn(intro, context)
                self.assertIn('[' + title + '](https://example.org/setup/project)', context)

    def test_readiness_notice_translates_the_label_and_keeps_native_diagnostics(self):
        for language, label in (('en', 'CodeGraph is stopped'), ('zh', 'CodeGraph 已停止')):
            with patch.dict(os.environ, SMARTKIT_LANGUAGE=language), \
                    patch('project_state.migrations.project_setup_version', return_value=None), \
                    patch('codegraph_runtime.check') as check:
                check.return_value.ready = False
                check.return_value.message = 'CodeGraph is stopped or unhealthy: NATIVE_DETAIL'
                notice, = tools.check_project_codegraph(ROOT, 'codex')
                self.assertIn(label, notice)
                self.assertIn('NATIVE_DETAIL', notice)
                self.assertNotIn('<!-- zh -->', notice)

    def test_mcp_notification_keeps_server_ids_and_original_error(self):
        registry = ROOT / 'mcp/registry.json'
        for language, label in (('zh', '请手动移除'), ('en', 'Remove them manually')):
            with patch.dict(os.environ, SMARTKIT_LANGUAGE=language), \
                    patch.object(user_mcp, '_remove_from_json', side_effect=OSError('NATIVE_DETAIL')):
                notice, = tools.remove_duplicate_user_mcp('copilot', registry)
                self.assertIn(label, notice)
                self.assertIn('playwright', notice)
                self.assertIn('NATIVE_DETAIL', notice)

    @unittest.skipUnless(shutil.which('powershell') or shutil.which('pwsh'), 'PowerShell is unavailable')
    def test_powershell_before_python_uses_the_same_language(self):
        shell = shutil.which('powershell') or shutil.which('pwsh')
        script = str(RUNTIME / 'hook-monitor/monitor.ps1').replace("'", "''")
        command = f". '{script}'; Test-SmartKitHookChinese"
        for environment, chinese in LOCALES:
            with self.subTest(environment=environment):
                env = dict(os.environ)
                for key in ('SMARTKIT_LANGUAGE', 'LC_ALL', 'LC_MESSAGES', 'LANG', 'LANGUAGE'):
                    env.pop(key, None)
                result = subprocess.run([shell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', command],
                                        env=dict(env, **environment), capture_output=True, text=True, check=True)
                self.assertEqual(result.stdout.strip(), str(chinese))

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_missing_python_uses_the_same_language_without_python_or_external_locale_tools(self):
        launcher = RUNTIME / 'recommended-tools/check_recommended_tools.sh'
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'dirname').symlink_to(shutil.which('dirname'))
            for environment, chinese in LOCALES:
                with self.subTest(environment=environment):
                    result = subprocess.run(['/bin/sh', str(launcher), 'hook', '--harness', 'codex'],
                                            env=dict(environment, PATH=directory), capture_output=True,
                                            encoding='utf-8', check=True)
                    message = json.loads(result.stdout)['systemMessage']
                    self.assertIn('请检查 python' if chinese else 'checked python', message)
                    self.assertIn(message, result.stderr)


if __name__ == '__main__':
    unittest.main()
