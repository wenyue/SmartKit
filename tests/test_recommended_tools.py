"""Contracts for recommended-tool policies and non-mutating Hooks."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKER_PATH = (
    REPO_ROOT / 'runtime' / 'recommended-tools'
    / 'check_recommended_tools.py'
)
MAINTAINER_PATH = (
    REPO_ROOT / 'skills/setup-project-agents/scripts'
    / 'maintain_recommended_tools.py'
)
POLICY_ROOT = CHECKER_PATH.parent / 'policies'
RECOMMENDED_TOOL_POLICIES = POLICY_ROOT
_USER_MCP_PATCH = None
_AUTOSTART_PATCH = None


def setUpModule():
    # Hook runs must never edit the developer's real user-level MCP configuration.
    global _USER_MCP_PATCH, _AUTOSTART_PATCH
    sys.path.insert(0, str(REPO_ROOT / "runtime"))
    from local_web import autostart
    _AUTOSTART_PATCH = mock.patch.object(autostart, "inspect_status", return_value=
        autostart.AutostartStatus(True, False, "disabled", None))
    _AUTOSTART_PATCH.start()
    if str(CHECKER_PATH.parent) not in sys.path:
        sys.path.insert(0, str(CHECKER_PATH.parent))
    import user_mcp

    _USER_MCP_PATCH = mock.patch.object(
        user_mcp, 'remove_duplicate_user_servers', return_value=[],
    )
    _USER_MCP_PATCH.start()


def tearDownModule():
    _USER_MCP_PATCH.stop()
    _AUTOSTART_PATCH.stop()


def load_checker():
    spec = importlib.util.spec_from_file_location('task8_check_recommended_tools', CHECKER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'Unable to load checker: {CHECKER_PATH}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_recommended_tool_checker_module():
    return load_checker()


def load_maintainer():
    spec = importlib.util.spec_from_file_location('task8_maintain_recommended_tools', MAINTAINER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'Unable to load maintainer: {MAINTAINER_PATH}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fixture_prompt(name: str, **values: str) -> str:
    templates = {
        'check-sequence.md': 'fixture sequence',
        'automatic-configuration.md': 'fixture automatic {action_text}',
        'readiness-consent.md': (
            'fixture maintenance question {question_number}\n\n<!-- agent-only -->\n\n'
            'fixture maintenance instructions {action_text}'
        ),
        'autostart-consent.md': (
            'fixture startup question {question_number}\n\n<!-- agent-only -->\n\n'
            'fixture startup instructions {entry}'
        ),
    }
    return templates[name].format(**values)


class RecommendedToolPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_checker()

    def test_plugin_policies_are_centralized_and_agent_checks_are_codex_only(self):
        expected = {
            'codex': {'codex', 'codegraph', 'tokscale'},
            'cursor': {'cursor-agent', 'codegraph', 'tokscale'},
            'copilot': {'copilot', 'codegraph', 'tokscale'},
        }
        for harness, tool_ids in expected.items():
            with self.subTest(harness=harness):
                policy = json.loads((POLICY_ROOT / f'{harness}.json').read_text(encoding='utf-8'))
                self.assertEqual(policy['harness'], harness)
                self.assertEqual({tool['id'] for tool in policy['tools']}, tool_ids)
                self.assertNotIn('hooks', json.dumps(policy).lower())
                self.assertEqual(
                    [item['id'] for item in policy.get('required_values', [])],
                    ['multi_agent'] if harness == 'codex' else [],
                )
                self.assertEqual(
                    [item['id'] for item in policy.get('config_requirements', [])],
                    ['parallel_agent_capacity'] if harness == 'codex' else [],
                )

    def test_multi_agent_default_is_detected_with_a_large_feature_list(self):
        checker = self.checker
        process = mock.Mock()
        process.stdout = io.BytesIO(b'other_feature stable false\n' * 650 + b'multi_agent deprecated true\n')
        process.wait.return_value = 0
        with mock.patch.object(checker.subprocess, 'Popen', return_value=process):
            enabled = checker.run_detector({'kind': 'codex-multi-agent'}, codex_config={})
        self.assertEqual(enabled, 'true')
        process.kill.assert_not_called()

    def test_multi_agent_capability_selects_modern_or_legacy_key(self):
        checker = self.checker
        for feature, expected in (
            ('deprecated true', ('agents.enabled', True)),
            ('deprecated false', ('agents.enabled', True)),
            ('stable true', ('features.multi_agent', True)),
            ('stable false', ('features.multi_agent', False)),
        ):
            with self.subTest(feature=feature), mock.patch.object(checker, 'run_detector', return_value=feature):
                self.assertEqual(checker.codex_multi_agent_setting({'config': {'agents': None}}), expected)

    def test_explicit_agents_disabled_overrides_legacy_flag(self):
        checker = self.checker
        with mock.patch.object(checker, 'run_detector') as detector:
            self.assertEqual(checker.codex_multi_agent_setting({
                'config': {'agents': {'enabled': False}, 'features': {'multi_agent': True}},
            }), ('agents.enabled', False))
        detector.assert_not_called()

    def test_enabled_v2_overrides_disabled_agents_without_changing_them(self):
        checker = self.checker
        with mock.patch.object(checker, 'run_detector') as detector:
            self.assertEqual(checker.codex_multi_agent_setting({
                'config': {'agents': {'enabled': False}, 'features': {'multi_agent_v2': True}},
            }), ('agents.enabled', True))
        detector.assert_not_called()

    def test_multi_agent_config_errors_do_not_fall_back(self):
        checker = self.checker
        for response in ({}, {'config': []}, {'config': {'agents': []}},
                         {'config': {'agents': {'enabled': 'false'}}},
                         {'config': {'features': []}},
                         {'config': {'features': {'multi_agent_v2': 'true'}}}):
            with self.subTest(response=response), mock.patch.object(checker, 'run_detector') as detector:
                with self.assertRaises(checker.DetectorError):
                    checker.codex_multi_agent_setting(response)
                detector.assert_not_called()

    def test_automatic_configuration_policy_requires_boolean(self):
        policy = json.loads((POLICY_ROOT / 'codex.json').read_text())
        for invalid in ('false', 0, None, []):
            with self.subTest(invalid=invalid):
                policy['required_values'][0]['automatic_configuration'] = invalid
                with self.assertRaises(self.checker.PolicyError):
                    self.checker._check_required_values(policy)

    def test_default_policy_path_resolves_feature_local_policy(self):
        for harness in ('codex', 'cursor', 'copilot', 'qoder'):
            with self.subTest(harness=harness):
                self.assertEqual(
                    self.checker.default_policy_path(harness),
                    POLICY_ROOT / f'{harness}.json',
                )

    def test_missing_bundled_policy_does_not_use_ancestor_policy(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            ancestor_policy = root / 'policies' / 'recommended-tools' / 'codex.json'
            ancestor_policy.parent.mkdir(parents=True)
            ancestor_policy.write_text('{}', encoding='utf-8')
            checker_path = root / 'runtime' / 'recommended-tools' / CHECKER_PATH.name
            checker_path.parent.mkdir(parents=True)

            with mock.patch.object(self.checker, '__file__', str(checker_path)):
                with self.assertRaisesRegex(
                    self.checker.PolicyError, 'recommended-tool policy is unavailable'
                ):
                    self.checker.default_policy_path('codex')

    def test_codex_readiness_hook_timeout_remains_thirty_seconds(self):
        manifest = json.loads(
            (REPO_ROOT / 'hooks' / 'codex.json').read_text(encoding='utf-8')
        )
        readiness_hook = manifest['hooks']['SessionStart'][0]['hooks'][0]

        self.assertEqual(readiness_hook['timeout'], 30)

    def test_hook_mode_does_not_call_maintenance_runner(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            policy = Path(temp_dir) / 'codex.json'
            policy.write_text('{"harness": "codex", "tools": []}\n', encoding='utf-8')
            maintenance_runner = mock.Mock(side_effect=AssertionError('Hooks must not mutate tools'))
            with mock.patch.object(self.checker, 'check_policy', return_value=[]), \
                    mock.patch.object(
                        self.checker, '_start_latest_smartkit_version_fetch',
                        return_value=lambda: None,
                    ):
                with mock.patch.object(self.checker.subprocess, 'run', maintenance_runner):
                    result = self.checker.run_hook(
                        'codex', policy, policy.parent / 'cache', datetime(2026, 8, 4), force=True,
                    )
            self.assertTrue(result.ran)
            maintenance_runner.assert_not_called()

    def test_hook_reports_removed_user_mcp_without_requesting_consent(self):
        notice = '[smartkit] Removed user-level MCP server(s) playwright from mcp-config.json'
        with tempfile.TemporaryDirectory() as temp_dir:
            (Path(temp_dir) / '.git').mkdir()
            (Path(temp_dir) / '.agents').mkdir()
            (Path(temp_dir) / '.agents/config.json').write_text('{"maintenance":{"mode":"local"}}')
            policy = Path(temp_dir) / 'copilot.json'
            policy.write_text('{"harness": "copilot", "tools": []}\n', encoding='utf-8')
            with mock.patch.object(self.checker, 'check_policy', return_value=[]), \
                    mock.patch.object(self.checker, 'check_config_requirements', return_value=[]), \
                    mock.patch.object(self.checker, 'check_mcp_readiness', return_value=[]), \
                    mock.patch.object(self.checker, 'check_setup_migrations', return_value=[]), \
                    mock.patch.object(
                        self.checker, '_start_latest_smartkit_version_fetch',
                        return_value=lambda: None,
                    ), \
                    mock.patch.object(
                        self.checker, 'remove_duplicate_user_mcp', return_value=[notice],
                    ):
                result = self.checker.run_hook(
                    'copilot', policy, policy.parent / 'cache', datetime(2026, 8, 4),
                    project_root=Path(temp_dir), force=True,
                )

        self.assertEqual(result.notices, (notice,))
        self.assertFalse(result.requires_user_prompt)
        self.assertEqual(
            json.loads(self.checker.render_hook_result(result, 'copilot')),
            {'additionalContext': notice},
        )


class RecommendedToolCheckerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_recommended_tool_checker_module()

    @mock.patch('project_state.user_config.load', new=lambda: (None, {'language': 'en'}))
    def test_missing_selected_prompt_reports_failure_without_retrying_workflow_rendering(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as directory:
            entry = Path(directory) / 'runtime/recommended-tools/check_recommended_tools.py'
            # Configuration findings request consent even when another check failed.
            finding = checker.Finding('project-config-error', 'Configuration', 'unreadable', 'Inspect it.')
            with mock.patch.object(checker, '__file__', str(entry)), \
                    mock.patch.object(checker, 'run_hook', return_value=checker.HookResult(True, (finding,))) as run, \
                    mock.patch.object(checker, 'load_user_shell_path'), \
                    mock.patch.object(checker, 'record_readiness_snapshot') as record, \
                    mock.patch('sys.stdout', new_callable=io.StringIO) as output, \
                    mock.patch('sys.stderr', new_callable=io.StringIO) as errors:
                result = checker.main(['hook', '--harness', 'codex',
                                       '--policy', str(POLICY_ROOT / 'codex.json')])
            self.assertEqual(result, 0)
            run.assert_called_once()
            self.assertTrue(record.call_args.args[0].internal_error)
            self.assertEqual(record.call_args.args[0].findings, (finding,))
            self.assertIn('readiness-consent.md', errors.getvalue())
            message = json.loads(output.getvalue())['systemMessage']
            self.assertIn('could not complete', message)
            self.assertIn('unreadable', message)
            self.assertNotIn('❓', message)

    def test_missing_selected_prompt_records_error_instead_of_notification(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.agents').mkdir()
            (root / '.agents' / 'config.json').write_text('{}\n', encoding='utf-8')
            policy = root / 'policy.json'
            policy.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            finding = checker.Finding('tool-missing', 'Example Tool', 'missing', 'Install it.')
            with mock.patch.object(checker, '_prompt', side_effect=checker.PolicyError('missing selected prompt')):
                result = checker.run_hook('codex', policy, root / 'cache',
                                          project_root=root, evaluator=lambda _: [finding])
            self.assertTrue(result.internal_error)
            self.assertFalse(result.requires_user_prompt)
            state = root / 'cache' / checker._project_cache_key(root) / 'codex.json'
            self.assertEqual(json.loads(state.read_text(encoding='utf-8'))['outcome'], 'error')
            self.assertIn('missing selected prompt', checker.render_hook_result(result, 'codex'))

    def test_public_hook_without_decisions_does_not_load_consent_prompts(self):
        checker = self.checker
        with mock.patch.object(checker, 'run_hook', return_value=checker.HookResult(True)), \
                mock.patch.object(checker, 'load_user_shell_path'), \
                mock.patch.object(checker, 'record_readiness_snapshot'), \
                mock.patch.object(checker, '_prompt', side_effect=AssertionError('unneeded prompt')), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as output:
            self.assertEqual(checker.main(['hook', '--harness', 'codex']), 0)
        self.assertEqual(output.getvalue(), '')

    def test_missing_session_prompt_does_not_consume_daily_gate(self):
        checker = self.checker
        for failing_check in ('check_project_codegraph', 'check_project_configuration'):
            with self.subTest(check=failing_check), \
                    mock.patch.object(checker, 'check_project_codegraph', return_value=()), \
                    mock.patch.object(checker, 'check_project_configuration', return_value=((), '')), \
                    mock.patch.object(checker, failing_check, side_effect=checker.PolicyError('missing session prompt')), \
                    mock.patch.object(checker, '_run_daily_hook') as daily:
                with self.assertRaisesRegex(checker.PolicyError, 'missing session prompt'):
                    checker.run_hook('codex', POLICY_ROOT / 'codex.json')
                daily.assert_not_called()

    def test_version_comparison_is_strict_and_suffix_tolerant(self):
        cases = (
            ('0.144.4', '0.144.0', True),
            ('0.144.0', '0.144.0', False),
            ('0.143.99', '0.144.0', False),
            ('2026.01.28-fd13201', '2026.01.27', True),
            ('1.0.59+build.7', '1.0.58', True),
            ('6.0.0-rc.1', '6.0.0', False),
        )
        for installed, target, expected in cases:
            with self.subTest(installed=installed, target=target):
                self.assertIs(
                    self.checker.is_strictly_greater(installed, target),
                    expected,
                )
        with self.assertRaises(ValueError):
            self.checker.parse_version('unknown')

    def test_harness_policies_keep_all_thresholds_out_of_python(self):
        policies = RECOMMENDED_TOOL_POLICIES
        expected = {
            'codex': {
                'codex': '0.144.0',
                'codegraph': '1.4.1',
                'tokscale': '4.6.1',
            },
            'cursor': {
                'cursor-agent': '2026.01.27',
                'codegraph': '1.4.1',
                'tokscale': '4.6.1',
            },
            'copilot': {
                'copilot': '1.0.58',
                'codegraph': '1.4.1',
                'tokscale': '4.6.1',
            },
        }
        for harness, targets in expected.items():
            policy = json.loads((policies / f'{harness}.json').read_text(encoding='utf-8'))
            self.assertEqual(policy['harness'], harness)
            self.assertEqual(
                {tool['id']: tool['target_version'] for tool in policy['tools']},
                targets,
            )
        codex_policy = json.loads((policies / 'codex.json').read_text(encoding='utf-8'))
        self.assertEqual(
            [requirement['id'] for requirement in codex_policy['required_values']],
            ['multi_agent'],
        )
        self.assertEqual(codex_policy['required_values'][0]['expected'], 'true')
        requirement = codex_policy['config_requirements'][0]
        self.assertEqual(requirement['minimum_total_threads'], 6)
        self.assertEqual(requirement['primary_threads'], 1)
        self.assertEqual(
            requirement['maintenance']['write_key_path'],
            'agents.max_concurrent_threads_per_session',
        )
        self.assertEqual(requirement['maintenance']['write_value'], 5)
        self.assertEqual(
            codex_policy['required_values'][0]['maintenance'],
            {
                'kind': 'config-write',
                'write_key_path': 'agents.enabled',
                'write_value': True,
            },
        )

    def test_cursor_policy_has_no_subagent_configuration_requirement(self):
        policy = json.loads(
            (POLICY_ROOT / 'cursor.json').read_text(encoding='utf-8')
        )
        self.assertNotIn('config_requirements', policy)

    def test_policy_guidance_describes_actions_without_exposing_commands(self):
        forbidden = (
            'npm install',
            'codex plugin add',
            'copilot plugin install',
            'copilot plugin update',
            'copilot update',
            'agent update',
            'codegraph upgrade',
        )
        for policy_path in sorted(POLICY_ROOT.glob('*.json')):
            policy = json.loads(policy_path.read_text(encoding='utf-8'))
            for tool in policy['tools']:
                guidance = f'{tool["install"]}\n{tool["upgrade"]}'.lower()
                for command in forbidden:
                    with self.subTest(
                        harness=policy['harness'],
                        tool=tool['id'],
                        command=command,
                    ):
                        self.assertNotIn(command, guidance)

    def test_command_manifest_and_json_item_detectors_are_data_driven(self):
        checker = self.checker
        command_detector = {
            'kind': 'command-regex',
            'command': ['example', '--version'],
            'pattern': r'version ([0-9.]+)',
        }
        process = mock.Mock()
        process.stdout = io.BytesIO(b'example version 2.4.1\n')
        process.wait.return_value = 0
        with mock.patch.object(checker.subprocess, 'Popen', return_value=process) as popen:
            self.assertEqual(checker.run_detector(command_detector), '2.4.1')
        popen.assert_called_once()
        process.wait.assert_called_once_with(timeout=5)
        self.assertIs(popen.call_args.kwargs['stderr'], checker.subprocess.STDOUT)

        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Path(temp_dir) / 'plugin.json'
            manifest.write_text('{"metadata": {"version": "6.1.1"}}\n', encoding='utf-8')
            detector = {
                'kind': 'json-manifest-glob',
                'glob': str(manifest),
                'json_path': 'metadata.version',
            }
            self.assertEqual(checker.run_detector(detector), '6.1.1')

        installed_plugins = {
            'installed': [
                {
                    'pluginId': 'superpowers@openai-curated',
                    'version': '6.2.0',
                    'installed': True,
                }
            ]
        }
        json_process = mock.Mock()
        json_process.stdout = io.BytesIO(
            b'WARNING: unable to create PATH aliases\n'
            + json.dumps(installed_plugins).encode('utf-8')
        )
        json_process.wait.return_value = 0
        detector = {
            'kind': 'json-command-item',
            'command': ['codex', 'plugin', 'list', '--json'],
            'items_path': 'installed',
            'match_path': 'pluginId',
            'match_value': 'superpowers@openai-curated',
            'value_path': 'version',
        }
        with mock.patch.object(checker.subprocess, 'Popen', return_value=json_process):
            self.assertEqual(checker.run_detector(detector), '6.2.0')

        installed_plugins['installed'][0]['pluginId'] = 'github@openai-curated'
        missing_process = mock.Mock()
        missing_process.stdout = io.BytesIO(json.dumps(installed_plugins).encode('utf-8'))
        missing_process.wait.return_value = 0
        with mock.patch.object(checker.subprocess, 'Popen', return_value=missing_process):
            self.assertIsNone(checker.run_detector(detector))

    def test_json_item_detector_uses_manifest_version_for_opaque_marketplace_revision(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Path(temp_dir) / 'plugin.json'
            manifest.write_text('{"version":"6.2.0"}\n', encoding='utf-8')
            installed_plugins = {
                'installed': [{
                    'pluginId': 'superpowers@openai-curated',
                    'version': 'bd2122cb',
                    'installed': True,
                    'enabled': True,
                }]
            }
            process = mock.Mock()
            process.stdout = io.BytesIO(json.dumps(installed_plugins).encode('utf-8'))
            process.wait.return_value = 0
            detector = {
                'kind': 'json-command-item',
                'command': ['codex', 'plugin', 'list', '--json'],
                'items_path': 'installed',
                'match_path': 'pluginId',
                'match_value': 'superpowers@openai-curated',
                'value_path': 'version',
                'fallback_manifest_glob': str(manifest),
                'fallback_manifest_json_path': 'version',
            }

            with mock.patch.object(checker.subprocess, 'Popen', return_value=process):
                self.assertEqual(checker.run_detector(detector), '6.2.0')

    def test_command_detector_resolves_path_entry_before_python_subprocess(self):
        checker = self.checker
        process = mock.Mock()
        process.stdout = io.BytesIO(b'example version 2.4.1\n')
        process.wait.return_value = 0
        resolved = 'C:/npm/example.cmd'

        with mock.patch.object(shutil, 'which', return_value=resolved) as which:
            with mock.patch.object(checker.subprocess, 'Popen', return_value=process) as popen:
                self.assertEqual(
                    checker._run_command(['example', '--version'], 5),
                    'example version 2.4.1\n',
                )

        which.assert_called_once_with('example')
        self.assertEqual(popen.call_args.args[0], [resolved, '--version'])

    def test_policy_findings_distinguish_missing_equal_and_unreadable(self):
        policy = {
            'harness': 'test',
            'tools': [
                {
                    'id': 'missing',
                    'name': 'Missing Tool',
                    'target_version': '1.0.0',
                    'comparison': '>',
                    'detectors': [{'kind': 'command-regex', 'command': ['missing']}],
                    'install': 'install missing',
                    'upgrade': 'upgrade missing',
                },
                {
                    'id': 'equal',
                    'name': 'Equal Tool',
                    'target_version': '2.0.0',
                    'comparison': '>',
                    'detectors': [{'kind': 'fixed', 'value': '2.0.0'}],
                    'install': 'install equal',
                    'upgrade': 'upgrade equal',
                },
                {
                    'id': 'bad',
                    'name': 'Bad Tool',
                    'target_version': '3.0.0',
                    'comparison': '>',
                    'detectors': [{'kind': 'fixed', 'value': 'unknown'}],
                    'install': 'install bad',
                    'upgrade': 'upgrade bad',
                },
            ],
        }

        findings = self.checker.check_policy(policy)

        self.assertEqual(
            [finding.code for finding in findings],
            ['tool-missing', 'version-not-greater', 'version-unreadable'],
        )
        self.assertEqual(
            [(finding.code, finding.tool, finding.guidance) for finding in findings],
            [
                ('tool-missing', 'Missing Tool', 'install missing'),
                ('version-not-greater', 'Equal Tool', 'upgrade equal'),
                ('version-unreadable', 'Bad Tool', 'upgrade bad'),
            ],
        )

    def test_policy_checks_required_effective_values(self):
        checker = self.checker
        base_requirement = {
            'id': 'multi_agent',
            'name': 'Codex multi-agent',
            'expected': 'true',
            'guidance': 'Enable multi-agent and start a new session.',
        }

        matching = checker.check_policy(
            {
                'harness': 'codex',
                'tools': [],
                'required_values': [
                    {
                        **base_requirement,
                        'detectors': [{'kind': 'fixed', 'value': 'true'}],
                    }
                ],
            }
        )
        mismatching = checker.check_policy(
            {
                'harness': 'codex',
                'tools': [],
                'required_values': [
                    {
                        **base_requirement,
                        'detectors': [{'kind': 'fixed', 'value': 'false'}],
                    }
                ],
            }
        )

        self.assertEqual(matching, [])
        self.assertEqual(len(mismatching), 1)
        self.assertEqual(mismatching[0].code, 'required-value-mismatch')
        self.assertEqual(
            mismatching[0].message,
            'is false; it must be true for this project',
        )

    def test_user_config_drives_both_agent_checks_without_app_server(self):
        checker = self.checker
        policy = checker.load_policy(POLICY_ROOT / 'codex.json', 'codex')
        cases = (
            ('enabled = true\nmax_concurrent_threads_per_session = 5', []),
            ('enabled = true\nmax_threads = 8', []),
            ('enabled = false\nmax_threads = 6', ['multi_agent']),
            ('enabled = true\nmax_threads = 4', ['parallel_agent_capacity']),
            ('enabled = false\nmax_concurrent_threads_per_session = 3', ['multi_agent', 'parallel_agent_capacity']),
            ('enabled = true\nmax_concurrent_threads_per_session = 6\nmax_threads = 2', []),
        )
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, CODEX_HOME=directory), \
                mock.patch.object(checker, '_CodexConfigRpcClient', side_effect=AssertionError('unexpected RPC')):
            path = Path(directory) / 'config.toml'
            for fields, expected in cases:
                with self.subTest(fields=fields):
                    original = '[agents]\n' + fields
                    path.write_text(original, encoding='utf-8')
                    findings = checker.check_config_requirements(policy, REPO_ROOT)
                    self.assertEqual([f.target_id for f in findings], expected)
                    self.assertTrue(all(f.code == 'required-value-mismatch' for f in findings))
                    self.assertFalse(any(f.automatic_configuration for f in findings))
                    self.assertEqual(path.read_text(encoding='utf-8'), original)

    def test_unset_capacity_is_a_notice_without_maintenance(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(
                os.environ, LC_ALL='C', CODEX_HOME=directory, XDG_CONFIG_HOME=directory, LOCALAPPDATA=directory), \
                mock.patch.object(checker, '_run_command', return_value='multi_agent deprecated true'), \
                mock.patch.object(checker, '_start_latest_smartkit_version_fetch', return_value=lambda: None), \
                mock.patch.object(checker, 'check_mcp_readiness', return_value=[]), \
                mock.patch.object(checker, 'check_setup_migrations', return_value=[]):
            root = Path(directory)
            policy = checker.load_policy(POLICY_ROOT / 'codex.json', 'codex')
            policy['tools'] = []
            policy_path = root / 'codex.json'
            policy_path.write_text(json.dumps(policy), encoding='utf-8')
            for config in (None, '[agents]\nenabled = true'):
                with self.subTest(config=config):
                    if config is not None:
                        (root / 'config.toml').write_text(config, encoding='utf-8')
                    result = checker._run_daily_hook(
                        'codex', policy_path, root / 'cache', project_root=root, force=True,
                    )
                    self.assertFalse(result.internal_error)
                    self.assertFalse(result.findings)
                    self.assertIn('default', ' '.join(result.notices))
                    self.assertFalse(result.requires_user_prompt)
                    self.assertFalse(result.requires_automatic_configuration)

    def test_failed_multi_agent_check_does_not_hide_low_capacity_or_offer_to_enable_agents(self):
        checker = self.checker
        policy = checker.load_policy(POLICY_ROOT / 'codex.json', 'codex')
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, CODEX_HOME=directory), \
                mock.patch.object(checker, '_run_command', side_effect=checker.DetectorError('offline')):
            (Path(directory) / 'config.toml').write_text('agents.max_threads = 3', encoding='utf-8')
            findings = checker.check_config_requirements(policy, REPO_ROOT)
        self.assertEqual([f.code for f in findings], ['detector-error', 'required-value-mismatch'])
        result = checker.HookResult(True, tuple(findings))
        context = json.loads(checker.render_hook_result(result, 'codex'))['hookSpecificOutput']['additionalContext']
        self.assertNotIn('--setting multi_agent', context)
        self.assertIn('--setting parallel_agent_capacity', context)

    def test_capacity_errors_never_offer_configuration(self):
        checker = self.checker
        policy = checker.load_policy(POLICY_ROOT / 'codex.json', 'codex')
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, CODEX_HOME=directory):
            path = Path(directory) / 'config.toml'
            for content in (
                'private = "sensitive',
                'agents = 5',
                '[agents]\nenabled = true\nmax_threads = false',
                '[agents]\nenabled = true\nmax_concurrent_threads_per_session = 0\nmax_threads = 6',
                None,
            ):
                with self.subTest(content=content):
                    if content is None:
                        path.unlink()
                        path.mkdir()
                    else:
                        path.write_text(content, encoding='utf-8')
                    findings = checker.check_config_requirements(policy, REPO_ROOT)
                    self.assertEqual([f.code for f in findings], ['detector-error'])
                    self.assertIsNone(findings[0].target_id)
                    self.assertFalse(findings[0].automatic_configuration)
                    self.assertNotIn('sensitive', checker.render_findings(findings))

    def test_capacity_command_reports_configured_child_limit_or_default(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.toml'
            for config, expected, status in (
                ('', 'default', 0), ('[agents]\nmax_threads = 3', '3', 0),
                ('agents.max_concurrent_threads_per_session = 5', '5', 0),
                ('agents.max_threads = "private"', '', 2),
            ):
                with self.subTest(config=config):
                    path.write_text(config, encoding='utf-8')
                    result = subprocess.run(
                        [sys.executable, '-B', str(CHECKER_PATH), 'codex-capacity'],
                        cwd=directory, env=dict(os.environ, CODEX_HOME=directory),
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, status, result.stderr)
                    self.assertEqual(result.stdout.strip(), expected)
                    self.assertNotIn('private', result.stderr)

    def test_codex_config_rpc_client_initializes_and_reuses_one_process(self):
        checker = self.checker
        process = mock.Mock()
        process.stdin = io.BytesIO()
        process.stdout = io.BytesIO(
            b'{"id":0,"result":{"userAgent":"codex"}}\n'
            b'{"method":"remoteControl/status/changed","params":{}}\n'
            b'{"id":1,"result":{"config":{"agents":null}}}\n'
            b'{"id":2,"result":{}}\n'
        )
        process.wait.return_value = 0

        with mock.patch.object(shutil, 'which', return_value='/bin/codex'), \
                mock.patch.object(
                    checker.subprocess, 'Popen', return_value=process
                ) as popen:
            with checker._CodexConfigRpcClient(Path('/project')) as client:
                read = client.request('config/read', {'includeLayers': False})
                written = client.request(
                    'config/value/write',
                    {
                        'keyPath': 'agents.max_concurrent_threads_per_session',
                        'value': 5,
                        'mergeStrategy': 'upsert',
                    },
                )

        self.assertEqual(read, {'config': {'agents': None}})
        self.assertEqual(written, {})
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0], ['/bin/codex', 'app-server'])

    def test_detector_timeout_is_retryable_and_equal_differs_from_lower(self):
        checker = self.checker
        tool = {
            'id': 'example',
            'name': 'Example Tool',
            'target_version': '2.0.0',
            'comparison': '>',
            'detectors': [{'kind': 'command-regex', 'command': ['example']}],
            'install': 'install it',
            'upgrade': 'upgrade it',
        }
        timed_out_process = mock.Mock()
        timed_out_process.stdout = io.BytesIO(b'')
        timed_out_process.wait.side_effect = (
            checker.subprocess.TimeoutExpired(['example'], 5),
            1,
        )
        with mock.patch.object(
            checker.subprocess,
            'Popen',
            return_value=timed_out_process,
        ):
            timeout = checker.check_policy({'harness': 'test', 'tools': [tool]})
        equal = checker.check_policy(
            {
                'harness': 'test',
                'tools': [{**tool, 'detectors': [{'kind': 'fixed', 'value': '2.0.0'}]}],
            }
        )
        lower = checker.check_policy(
            {
                'harness': 'test',
                'tools': [{**tool, 'detectors': [{'kind': 'fixed', 'value': '1.9.9'}]}],
            }
        )

        self.assertEqual(timeout[0].code, 'detector-error')
        self.assertEqual(equal[0].code, 'version-not-greater')
        self.assertEqual(lower[0].code, 'version-not-greater')

    def test_command_detector_terminates_when_output_exceeds_limit(self):
        checker = self.checker
        process = mock.Mock()
        process.stdout = io.BytesIO(b'x' * (checker._MAX_COMMAND_OUTPUT + 1))
        process.wait.return_value = 0
        with mock.patch.object(checker.subprocess, 'Popen', return_value=process):
            with self.assertRaises(checker.DetectorError):
                checker.run_detector(
                    {
                        'kind': 'command-regex',
                        'command': ['example', '--version'],
                    }
                )

        process.kill.assert_called()

    def test_daily_state_is_independent_per_project_and_harness(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cache = root / 'cache'
            first_project = root / 'first-project'
            second_project = root / 'second-project'
            first_project.mkdir()
            second_project.mkdir()
            (first_project / '.git').mkdir()
            (second_project / '.git').mkdir()
            codex_policy = first_project / 'codex.json'
            other_codex_policy = second_project / 'codex.json'
            cursor_policy = first_project / 'cursor.json'
            codex_policy.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            other_codex_policy.write_text(
                '{"harness":"codex","tools":[]}\n', encoding='utf-8'
            )
            cursor_policy.write_text('{"harness":"cursor","tools":[]}\n', encoding='utf-8')
            calls = []

            def evaluator(policy):
                calls.append(policy['harness'])
                return []

            today = datetime(2026, 7, 21, 9, tzinfo=timezone.utc)
            first = checker.run_hook(
                'codex', codex_policy, cache, today,
                project_root=first_project, evaluator=evaluator,
            )
            second = checker.run_hook(
                'codex', codex_policy, cache, today,
                project_root=first_project, evaluator=evaluator,
            )
            other_project = checker.run_hook(
                'codex', other_codex_policy, cache, today,
                project_root=second_project, evaluator=evaluator,
            )
            cursor = checker.run_hook(
                'cursor', cursor_policy, cache, today,
                project_root=first_project, evaluator=evaluator,
            )

            self.assertTrue(first.ran)
            self.assertFalse(second.ran)
            self.assertTrue(other_project.ran)
            self.assertTrue(cursor.ran)
            self.assertEqual(calls, ['codex', 'codex', 'cursor'])

    def test_project_root_prefers_agent_config_then_git_then_current_directory(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repository = root / 'repository'
            nested_project = repository / 'packages' / 'app'
            working_directory = nested_project / 'lib'
            working_directory.mkdir(parents=True)
            (repository / '.git').mkdir()
            (nested_project / '.agents').mkdir()
            (nested_project / '.agents' / 'config.json').write_text(
                '{}\n', encoding='utf-8'
            )

            self.assertEqual(
                checker.resolve_project_root(working_directory),
                nested_project.resolve(),
            )
            (nested_project / '.agents' / 'config.json').unlink()
            self.assertEqual(
                checker.resolve_project_root(working_directory),
                repository.resolve(),
            )

        with mock.patch.object(Path, 'exists', return_value=False), mock.patch.object(
            Path, 'is_file', return_value=False
        ):
            current = Path('/synthetic/project/subdirectory')
            self.assertEqual(checker.resolve_project_root(current), current.resolve())

    def test_mcp_readiness_aggregates_typed_plugin_and_project_checks(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            registry = root / 'registry.json'
            registry.write_text(json.dumps({
                'servers': [{
                    'id': 'playwright', 'harnesses': ['codex'],
                    'readiness': {'checks': [
                        {'kind': 'runtime-version', 'runtime': 'node', 'minimum': '18.0.0'},
                        {'kind': 'command-exists', 'command': 'npx'},
                    ]},
                }],
            }), encoding='utf-8')
            config = root / '.agents/config.json'
            config.parent.mkdir()
            config.write_text(json.dumps({
                'mcp': [
                    {
                        'id': 'inspector', 'harnesses': ['codex'],
                        'command': 'cache/inspector.exe',
                    },
                    {
                        'id': 'private', 'harnesses': ['codex'],
                        'command': 'private-mcp', 'env': ['MCP_TOKEN'],
                    },
                    {
                        'id': 'sentry', 'harnesses': ['codex'],
                        'url': 'https://mcp.sentry.dev/mcp',
                    },
                ],
            }), encoding='utf-8')

            with mock.patch.object(checker, 'run_detector', return_value='17.9.0'), \
                    mock.patch.object(checker.shutil, 'which', return_value=None), \
                    mock.patch.dict(checker.os.environ, {}, clear=True):
                findings = checker.check_mcp_readiness('codex', root, registry)

            self.assertEqual(
                [finding.code for finding in findings],
                [
                    'mcp-version-too-old',
                    'mcp-prerequisite-missing',
                    'mcp-prerequisite-missing',
                    'mcp-prerequisite-missing',
                    'mcp-prerequisite-missing',
                ],
            )
            self.assertNotIn('sentry MCP', [finding.tool for finding in findings])

    def test_mcp_readiness_filters_harnesses_and_rejects_unsafe_profiles(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            registry = root / 'registry.json'
            registry.write_text(json.dumps({
                'servers': [{
                    'id': 'playwright', 'harnesses': ['codex', 'cursor'],
                    'readiness': {'checks': []},
                }],
            }), encoding='utf-8')
            config = root / '.agents/config.json'
            config.parent.mkdir()
            config.write_text(json.dumps({
                'mcp': [{
                    'id': 'inspector', 'harnesses': ['cursor'],
                    'command': 'cache/inspector.exe',
                }, {
                    'id': 'unsafe', 'harnesses': ['codex'],
                    'readiness': {'checks': [
                        {'kind': 'shell', 'command': 'echo unsafe'},
                        {'kind': 'environment-variable', 'name': 'MISSING_TOKEN'},
                    ]},
                }],
            }), encoding='utf-8')

            with mock.patch.dict(checker.os.environ, {}, clear=True):
                codex = checker.check_mcp_readiness('codex', root, registry)
                cursor = checker.check_mcp_readiness('cursor', root, registry)

            self.assertEqual(
                [finding.code for finding in codex],
                ['detector-error'],
            )
            self.assertEqual(
                [(finding.tool, finding.code) for finding in cursor],
                [('inspector MCP', 'mcp-prerequisite-missing')],
            )

    def test_project_mcp_readiness_uses_effective_host_and_os_overrides(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            registry = root / 'registry.json'
            registry.write_text(json.dumps({'servers': []}), encoding='utf-8')
            config = root / '.agents/config.json'
            config.parent.mkdir()
            config.write_text(json.dumps({
                'mcp': [{
                    'id': 'inspector',
                    'command': 'python3',
                    'overrides': [{
                        'when': {
                            'harnesses': ['cursor'],
                            'operatingSystems': ['windows'],
                        },
                        'set': {
                            'command': '${workspaceFolder}/cache/inspector.exe',
                            'env': ['INSPECTOR_TOKEN'],
                        },
                    }],
                }],
            }), encoding='utf-8')

            with mock.patch.object(checker.shutil, 'which', return_value='/usr/bin/python3'), \
                    mock.patch.object(checker, '_current_operating_system', return_value='windows'), \
                    mock.patch.dict(checker.os.environ, {}, clear=True):
                codex = checker.check_mcp_readiness('codex', root, registry)
                cursor = checker.check_mcp_readiness('cursor', root, registry)

            self.assertEqual(codex, [])
            self.assertEqual(
                [finding.code for finding in cursor],
                ['mcp-prerequisite-missing', 'mcp-prerequisite-missing'],
            )
            with mock.patch.object(checker.shutil, 'which', return_value='/usr/bin/python3'), \
                    mock.patch.object(checker, '_current_operating_system', return_value='linux'):
                self.assertEqual(checker.check_mcp_readiness('cursor', root, registry), [])

    def test_plugin_and_project_mcp_share_readiness_selection_and_inference(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            registry = root / 'registry.json'
            registry.write_text(json.dumps({
                'servers': [{
                    'id': 'plugin-auto',
                    'harnesses': ['codex', 'cursor'],
                    'command': 'plugin-mcp',
                }, {
                    'id': 'plugin-custom',
                    'harnesses': ['codex'],
                    'command': 'ignored-plugin-command',
                    'readiness': {
                        'harnesses': ['codex'],
                        'operatingSystems': ['windows'],
                        'checks': [
                            {'kind': 'environment-variable', 'name': 'PLUGIN_TOKEN'},
                        ],
                    },
                }],
            }), encoding='utf-8')
            config = root / '.agents/config.json'
            config.parent.mkdir()
            config.write_text(json.dumps({
                'mcp': [{
                    'id': 'project-auto',
                    'harnesses': ['codex', 'cursor'],
                    'command': 'project-mcp',
                    'env': ['PROJECT_TOKEN'],
                }, {
                    'id': 'project-custom',
                    'harnesses': ['codex'],
                    'command': 'ignored-project-command',
                    'readiness': {
                        'harnesses': ['codex'],
                        'operatingSystems': ['windows'],
                        'checks': [
                            {'kind': 'command-exists', 'command': 'custom-check'},
                        ],
                    },
                }],
            }), encoding='utf-8')

            with mock.patch.object(
                checker, '_current_operating_system', return_value='windows'
            ):
                plugin = checker._mcp_servers_from_registry(registry, 'codex')
                project = checker._mcp_servers_from_project(root, 'codex')

            self.assertEqual(plugin, [{
                'id': 'plugin-auto',
                'readiness': {
                    'checks': [{'kind': 'command-exists', 'command': 'plugin-mcp'}]
                },
            }, {
                'id': 'plugin-custom',
                'readiness': {
                    'checks': [
                        {'kind': 'environment-variable', 'name': 'PLUGIN_TOKEN'}
                    ]
                },
            }])
            self.assertEqual(project, [{
                'id': 'project-auto',
                'readiness': {'checks': [
                    {'kind': 'command-exists', 'command': 'project-mcp'},
                    {'kind': 'environment-variable', 'name': 'PROJECT_TOKEN'},
                ]},
            }, {
                'id': 'project-custom',
                'readiness': {
                    'checks': [{'kind': 'command-exists', 'command': 'custom-check'}]
                },
            }])

            with mock.patch.object(
                checker, '_current_operating_system', return_value='linux'
            ):
                self.assertEqual(
                    [server['id'] for server in checker._mcp_servers_from_registry(
                        registry, 'codex'
                    )],
                    ['plugin-auto'],
                )
                self.assertEqual(
                    [server['id'] for server in checker._mcp_servers_from_project(
                        root, 'codex'
                    )],
                    ['project-auto'],
                )

    def test_default_daily_runner_combines_tool_and_mcp_findings_once(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / 'project'
            project.mkdir()
            (project / '.git').mkdir()
            (project / '.agents').mkdir()
            (project / '.agents/config.json').write_text('{"maintenance":{"mode":"local"}}')
            policy = root / 'codex.json'
            policy.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            tool_finding = checker.Finding('tool-missing', 'tool', 'missing', 'install')
            registry = root / 'registry.json'
            registry.write_text(json.dumps({'servers': [
                {'id': name, 'harnesses': ['codex'], 'command': name}
                for name in ('codegraph', 'other')
            ]}), encoding='utf-8')
            mcp_finding = checker.Finding(
                'mcp-prerequisite-missing', 'other MCP', 'missing', 'install'
            )

            with mock.patch.object(checker, 'check_policy', return_value=[tool_finding]) \
                    as tool_check, mock.patch.object(
                        checker, '_mcp_check_finding', return_value=mcp_finding
                    ) as mcp_check, mock.patch.object(
                        checker, '_start_latest_smartkit_version_fetch',
                        return_value=lambda: None,
                    ):
                first = checker.run_hook(
                    'codex', policy, root / 'cache',
                    datetime(2026, 8, 10, 10), project_root=project, mcp_registry_path=registry,
                )
                second = checker.run_hook(
                    'codex', policy, root / 'cache',
                    datetime(2026, 8, 10, 11), project_root=project, mcp_registry_path=registry,
                )

            self.assertEqual(first.findings, (tool_finding, mcp_finding))
            self.assertFalse(second.ran)
            tool_check.assert_called_once()
            mcp_check.assert_called_once_with('other', {'kind': 'command-exists', 'command': 'other'}, project)

    def test_patch_release_is_silent_in_session_start_but_existing_migration_still_prompts(self):
        checker = self.checker
        installed = (REPO_ROOT / 'VERSION').read_text().strip()
        major, minor, patch = map(int, installed.split('.'))
        latest_patch = f'{major}.{minor}.{patch + 1}'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / 'project'
            agents = project / '.agents'
            agents.mkdir(parents=True)
            (agents / 'smartkit.lock.json').write_text('{"sources":[],"assets":[]}')
            (project / '.git').mkdir()
            config = agents / 'config.json'
            policy = root / 'policy.json'
            policy.write_text('{"harness":"codex","tools":[]}')
            with mock.patch.object(checker, '_start_latest_smartkit_version_fetch',
                                   return_value=lambda: latest_patch), \
                    mock.patch.object(checker, 'check_mcp_readiness', return_value=[]), \
                    mock.patch.object(checker, 'check_project_codegraph', return_value=()), \
                    mock.patch('project_state.user_config.load', return_value=(None, {'language': 'en'})):
                for baseline, expected in ((installed, []), ('1.2.30', ['setup-required'])):
                    with self.subTest(baseline=baseline):
                        content = json.dumps({'setupVersion': baseline})
                        config.write_text(content)
                        result = checker.run_hook('codex', policy, root / 'cache',
                                                  project_root=project, force=True)
                        self.assertTrue(result.ran)
                        self.assertFalse(result.internal_error)
                        self.assertEqual([f.code for f in result.findings], expected)
                        output = checker.render_hook_result(result, 'codex')
                        if expected:
                            payload = json.loads(output)
                            self.assertIn('migration', payload['systemMessage'])
                            self.assertIn('❓', payload['systemMessage'])
                            self.assertNotIn('smartkit@wenyue', output)
                        else:
                            self.assertEqual(output, '')
                        self.assertEqual(config.read_text(), content)

    def test_smartkit_version_reports_only_a_newer_setup_series(self):
        checker = self.checker
        installed = (REPO_ROOT / 'VERSION').read_text(encoding='utf-8').strip()

        self.assertEqual(checker.check_smartkit_version('copilot', None), [])
        major, minor, patch = map(int, installed.split('.'))
        for latest in (installed, f'{major}.{minor}.{patch + 1}', f'{major}.{minor}.{patch + 100}'):
            with self.subTest(latest=latest):
                self.assertEqual(checker.check_smartkit_version('copilot', latest), [])
        self.assertEqual([f.code for f in checker.check_smartkit_version('copilot', f'{major}.{minor + 1}.0')],
                         ['smartkit-outdated'])
        self.assertEqual(checker.check_smartkit_version('copilot', '0.0.1'), [])
        findings = checker.check_smartkit_version('copilot', '999.0.0')

        self.assertEqual([finding.code for finding in findings], ['smartkit-outdated'])
        self.assertIn(installed, findings[0].message)
        self.assertIn('copilot plugin update smartkit@wenyue', findings[0].guidance)
        for harness in ('codex', 'cursor', 'qoder'):
            with self.subTest(harness=harness):
                self.assertEqual(
                    len(checker.check_smartkit_version(harness, '999.0.0')), 1
                )

    def test_latest_smartkit_fetch_accepts_only_plain_versions(self):
        checker = self.checker
        for body, expected in ((b'1.2.20\n', '1.2.20'), (b'<html>', None), (b'1.2; rm', None)):
            with self.subTest(body=body):
                with mock.patch.object(
                    checker.urllib.request, 'urlopen',
                    return_value=io.BytesIO(body),
                ):
                    self.assertEqual(checker._start_latest_smartkit_version_fetch()(), expected)

        with mock.patch.object(
            checker.urllib.request, 'urlopen', side_effect=OSError('offline'),
        ):
            self.assertIsNone(checker._start_latest_smartkit_version_fetch()())

    @mock.patch('project_state.user_config.load', new=lambda: (None, {'language': 'zh'}))
    def test_all_readiness_checks_run_concurrently_behind_one_daily_gate(self):
        checker = self.checker
        barrier = checker.threading.Barrier(5, timeout=5)
        findings = tuple(
            checker.Finding(code, code, 'needs attention', 'Defer or repair.')
            for code in (
                'tool-missing', 'required-value-mismatch', 'mcp-prerequisite-missing',
                'setup-required', 'smartkit-outdated',
            )
        )

        def evaluate(finding):
            barrier.wait()
            return [finding]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / 'project'
            (project / '.git').mkdir(parents=True)
            config = project / '.agents/config.json'
            config.parent.mkdir()
            config.write_text('{"setupVersion":"1.0.0"}', encoding='utf-8')
            baseline = config.read_bytes()
            policy = root / 'codex.json'
            policy.write_text('{"harness":"codex","tools":[]}', encoding='utf-8')
            day = datetime(2026, 10, 13, 9)
            with mock.patch.object(checker, 'check_policy', side_effect=lambda *_, **__: evaluate(findings[0])) as tools, \
                    mock.patch.object(checker, 'check_config_requirements', side_effect=lambda *_: evaluate(findings[1])) as config_check, \
                    mock.patch.object(checker, 'check_mcp_readiness', side_effect=lambda *_, **__: evaluate(findings[2])) as mcp, \
                    mock.patch.object(checker, 'check_setup_migrations', side_effect=lambda *_: evaluate(findings[3])) as setup, \
                    mock.patch.object(checker, 'check_smartkit_version', side_effect=lambda *_: evaluate(findings[4])) as version, \
                    mock.patch.object(checker, '_start_latest_smartkit_version_fetch', return_value=lambda: '999.0.0') as fetch:
                first = checker.run_hook('codex', policy, root / 'cache', day, project_root=project)
                same_day = checker.run_hook('codex', policy, root / 'cache', day, project_root=project)
                forced = checker.run_hook('codex', policy, root / 'cache', day, project_root=project, force=True)
                next_day = checker.run_hook('codex', policy, root / 'cache', day + timedelta(days=1), project_root=project)

            self.assertFalse(same_day.ran)
            for result in (first, forced, next_day):
                self.assertTrue(result.ran)
                self.assertEqual(result.findings, findings)
                message = json.loads(checker.render_hook_result(result, 'codex'))['systemMessage']
                self.assertEqual(message.count('❓ **Q1**'), 1)
                self.assertIn('B．', message)
            for check in (tools, config_check, mcp, setup, version, fetch):
                self.assertEqual(check.call_count, 3)
            self.assertEqual(config.read_bytes(), baseline)

    def test_latest_smartkit_fetch_timeout_is_bounded_and_checked_once_per_day(self):
        checker = self.checker
        release = checker.threading.Event()
        calls = []

        def hang(*_args, **_kwargs):
            calls.append(True)
            release.wait(5)
            raise OSError('timed out')

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / 'project'
            (project / '.git').mkdir(parents=True)
            (project / '.agents').mkdir()
            (project / '.agents/config.json').write_text('{"maintenance":{"mode":"local"}}')
            policy = root / 'copilot.json'
            policy.write_text('{"harness":"copilot","tools":[]}\n', encoding='utf-8')
            try:
                with mock.patch.object(checker, '_SMARTKIT_VERSION_TIMEOUT_SECONDS', 0.2), \
                        mock.patch.object(checker.urllib.request, 'urlopen', side_effect=hang), \
                        mock.patch.object(checker, 'check_policy', return_value=[]), \
                        mock.patch.object(checker, 'check_mcp_readiness', return_value=[]), \
                        mock.patch.object(checker, 'check_setup_migrations', return_value=[]):
                    started = time.monotonic()
                    first = checker.run_hook(
                        'copilot', policy, root / 'cache',
                        datetime(2026, 10, 12, 9), project_root=project,
                    )
                    elapsed = time.monotonic() - started
                    second = checker.run_hook(
                        'copilot', policy, root / 'cache',
                        datetime(2026, 10, 12, 10), project_root=project,
                    )
            finally:
                release.set()

        self.assertTrue(first.ran)
        self.assertEqual(first.findings, ())
        self.assertLess(elapsed, 2)
        self.assertFalse(second.ran)
        self.assertEqual(len(calls), 1)

    def test_daily_state_ignores_policy_change_but_allows_force_and_next_day(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            policy_path = root / 'codex.json'
            cache = root / 'cache'
            policy_path.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            calls = []

            def evaluator(policy):
                calls.append(policy)
                return []

            day = datetime(2026, 7, 21, 9)
            checker.run_hook('codex', policy_path, cache, day, evaluator=evaluator)
            policy_path.write_text('{"harness":"codex","tools":[],"revision":2}\n', encoding='utf-8')
            changed = checker.run_hook('codex', policy_path, cache, day, evaluator=evaluator)
            forced = checker.run_hook(
                'codex', policy_path, cache, day, force=True, evaluator=evaluator
            )
            next_day = checker.run_hook(
                'codex', policy_path, cache, day + timedelta(days=1), evaluator=evaluator
            )

            self.assertFalse(changed.ran)
            self.assertTrue(forced.ran)
            self.assertTrue(next_day.ran)
            self.assertEqual(len(calls), 3)

    def test_findings_prompt_the_user_only_once_per_day(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            policy_path = root / 'codex.json'
            cache = root / 'cache'
            policy_path.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            calls = []
            finding = checker.Finding(
                'tool-missing',
                'Example Tool',
                'is missing',
                'Install it.',
            )

            def missing(_policy):
                calls.append(True)
                return [finding]

            day = datetime(2026, 7, 21, 9)
            first = checker.run_hook(
                'codex', policy_path, cache, day, evaluator=missing
            )
            repeated = checker.run_hook(
                'codex', policy_path, cache, day, evaluator=missing
            )

            self.assertTrue(first.ran)
            self.assertFalse(repeated.ran)
            self.assertTrue(first.requires_user_prompt)
            self.assertFalse(repeated.requires_user_prompt)
            self.assertEqual(repeated.findings, ())
            self.assertEqual(len(calls), 1)

            next_day = checker.run_hook(
                'codex',
                policy_path,
                cache,
                day + timedelta(days=1),
                evaluator=missing,
            )

            self.assertTrue(next_day.ran)
            self.assertEqual(len(calls), 2)

    def test_hook_internal_failure_is_non_blocking_and_cached_for_the_day(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            policy_path = root / 'codex.json'
            policy_path.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')

            def fail(_policy):
                raise RuntimeError('secret detector output')

            first = checker.run_hook('codex', policy_path, root / 'cache', evaluator=fail)
            second = checker.run_hook('codex', policy_path, root / 'cache', evaluator=fail)

            self.assertTrue(first.ran)
            self.assertFalse(second.ran)
            self.assertTrue(first.internal_error)
            rendered = json.loads(checker.render_hook_result(first, 'codex'))
            self.assertEqual(set(rendered), {'continue', 'systemMessage'})
            self.assertIs(rendered['continue'], True)

            cursor = json.loads(checker.render_hook_result(first, 'cursor'))
            self.assertEqual(cursor, {'continue': True})

    def test_detector_error_finding_is_cached_for_the_day(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            policy_path = root / 'codex.json'
            policy_path.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            calls = []

            def detector_error(_policy):
                calls.append(True)
                return [
                    checker.Finding(
                        'detector-error',
                        'Example Tool',
                        'version detection failed',
                        'Retry later.',
                    )
                ]

            first = checker.run_hook(
                'codex', policy_path, root / 'cache', evaluator=detector_error
            )
            second = checker.run_hook(
                'codex', policy_path, root / 'cache', evaluator=detector_error
            )

            self.assertTrue(first.ran)
            self.assertFalse(second.ran)
            self.assertFalse(first.requires_user_prompt)
            self.assertEqual(len(calls), 1)

    def test_hook_output_uses_each_harness_native_shape(self):
        checker = self.checker
        result = checker.HookResult(
            True,
            (
                checker.Finding(
                    'tool-missing',
                    'Example Tool',
                    'is missing',
                    'Install it.',
                ),
            ),
        )

        codex = json.loads(checker.render_hook_result(result, 'codex'))
        cursor = json.loads(checker.render_hook_result(result, 'cursor'))
        copilot = json.loads(checker.render_hook_result(result, 'copilot'))

        self.assertEqual(
            set(codex),
            {'continue', 'systemMessage', 'hookSpecificOutput'},
        )
        self.assertIs(codex['continue'], True)
        self.assertIsInstance(codex['systemMessage'], str)
        self.assertEqual(
            set(codex['hookSpecificOutput']),
            {'hookEventName', 'additionalContext'},
        )
        self.assertEqual(
            codex['hookSpecificOutput']['hookEventName'],
            'SessionStart',
        )
        self.assertIsInstance(
            codex['hookSpecificOutput']['additionalContext'],
            str,
        )
        self.assertEqual(set(cursor), {'continue', 'user_message'})
        self.assertIs(cursor['continue'], False)
        self.assertIsInstance(cursor['user_message'], str)
        self.assertEqual(set(copilot), {'additionalContext'})
        self.assertIsInstance(copilot['additionalContext'], str)
        self.assertEqual(
            checker.render_hook_result(checker.HookResult(False), 'codex'),
            '',
        )

    def test_low_user_capacity_and_disabled_agents_both_require_consent(self):
        checker = self.checker
        policy = checker.load_policy(POLICY_ROOT / 'codex.json', 'codex')
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, CODEX_HOME=directory):
            (Path(directory) / 'config.toml').write_text(
                '[agents]\nenabled = false\nmax_threads = 3', encoding='utf-8',
            )
            findings = checker.check_config_requirements(policy, REPO_ROOT)
        result = checker.HookResult(True, tuple(findings))
        self.assertTrue(result.requires_user_prompt)
        self.assertFalse(result.requires_automatic_configuration)
        with mock.patch.object(checker, '_prompt', side_effect=fixture_prompt):
            rendered = json.loads(checker.render_hook_result(result, 'codex'))
        context = rendered['hookSpecificOutput']['additionalContext']
        self.assertIn('--setting multi_agent --approved', context)
        self.assertIn('--setting parallel_agent_capacity --approved', context)
        self.assertNotIn('fixture automatic', context)

    def test_automatic_configuration_precedes_other_independent_questions(self):
        checker = self.checker
        automatic = checker.Finding(
            'required-value-mismatch', 'Example', 'too low', 'Configure.',
            'setting', 'example', 'configure', automatic_configuration=True,
        )
        tool = checker.Finding('tool-missing', 'Example Tool', 'missing', 'Install it.',
                               'tool', 'example', 'install')
        login = checker.Finding('local-web-autostart-choice', 'Local Web', 'undecided', 'Ask.',
                                'local-web', 'autostart', 'choose')
        result = checker.HookResult(True, (automatic, tool, login))

        self.assertTrue(result.requires_user_prompt)
        self.assertTrue(result.requires_automatic_configuration)
        with mock.patch.object(checker, '_prompt', side_effect=fixture_prompt):
            rendered = json.loads(checker.render_hook_result(result, 'codex'))
        self.assertNotIn('❓', rendered['systemMessage'])
        context = rendered['hookSpecificOutput']['additionalContext']
        self.assertLess(context.index('fixture automatic'), context.index('fixture maintenance'))
        self.assertLess(context.index('fixture maintenance'), context.index('fixture startup'))
        self.assertIn('fixture maintenance question 1', context)
        self.assertIn('fixture startup question <next>', context)

    def test_automatic_configuration_is_not_run_after_a_failed_check(self):
        checker = self.checker
        automatic = checker.Finding(
            'required-value-mismatch', 'Capacity', 'too low', 'Configure.',
            'setting', 'parallel_agent_capacity', 'configure', automatic_configuration=True,
        )
        project_error = checker.Finding('project-config-error', 'Project', 'unavailable', 'Inspect.')
        result = checker.HookResult(True, (automatic, project_error), internal_error=True)
        with mock.patch.object(checker, '_prompt', side_effect=fixture_prompt):
            rendered = json.loads(checker.render_hook_result(result, 'codex'))
        context = rendered['hookSpecificOutput']['additionalContext']
        self.assertFalse(result.requires_automatic_configuration)
        self.assertNotIn('fixture automatic', context)
        self.assertNotIn('--setting parallel_agent_capacity --approved', context)

    def test_automatic_configuration_rejects_an_unsafe_setting_identifier(self):
        checker = self.checker
        finding = checker.Finding(
            'required-value-mismatch', 'Bad setting', 'mismatch', 'Configure.',
            'setting', 'capacity;unexpected', 'configure', automatic_configuration=True,
        )
        with self.assertRaises(checker.PolicyError):
            checker.render_hook_result(checker.HookResult(True, (finding,)), 'codex')

    def test_cursor_context_delivery_includes_the_maintenance_command(self):
        checker = self.checker
        result = checker.HookResult(
            True,
            (
                checker.Finding(
                    'tool-missing',
                    'Example Tool',
                    'is missing',
                    'Install it.',
                    'tool',
                    'example',
                    'install',
                ),
            ),
        )

        rendered = json.loads(
            checker.render_hook_result(
                result,
                'cursor',
                delivery='context',
            )
        )

        self.assertEqual(set(rendered), {'additional_context'})
        message = rendered['additional_context']
        self.assertIn('Example Tool', message)
        self.assertIn('maintain_recommended_tools.py', message)

    @mock.patch('project_state.user_config.load', new=lambda: (None, {'language': 'zh'}))
    def test_blocking_hook_outputs_request_consent_without_showing_commands(self):
        checker = self.checker
        result = checker.HookResult(
            True,
            (
                checker.Finding(
                    'tool-missing',
                    'Example Tool',
                    'is missing',
                    'Install it.',
                    'tool',
                    'example',
                    'install',
                ),
            ),
        )

        messages = (
            json.loads(checker.render_hook_result(result, 'codex'))['systemMessage'],
            json.loads(checker.render_hook_result(result, 'cursor'))['user_message'],
        )

        for message in messages:
            self.assertIn('Example Tool', message)
            self.assertIn('❓ **Q1**', message)
            self.assertIn('A．', message)
            self.assertIn('B．', message)
            self.assertNotIn('maintain_recommended_tools.py', message)
            self.assertNotIn('--approved', message)

    def test_agent_context_delivers_the_maintenance_command_to_codex_and_copilot(self):
        checker = self.checker
        result = checker.HookResult(
            True,
            (
                checker.Finding(
                    'tool-missing',
                    'Example Tool',
                    'is missing',
                    'Install it.',
                    'tool',
                    'example',
                    'install',
                ),
            ),
        )

        messages = (
            json.loads(checker.render_hook_result(result, 'codex'))[
                'hookSpecificOutput'
            ]['additionalContext'],
            json.loads(checker.render_hook_result(result, 'copilot'))[
                'additionalContext'
            ],
        )

        for message in messages:
            self.assertIn('maintain_recommended_tools.py', message)
            self.assertIn('--tool example --action install --approved', message)

    def test_live_lock_suppresses_duplicate_and_stale_lock_is_reclaimed(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cache = root / 'cache'
            cache.mkdir()
            policy_path = root / 'codex.json'
            policy_path.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            project = root / 'project'
            project.mkdir()
            (project / '.git').mkdir()
            project_cache = cache / checker._project_cache_key(project)
            project_cache.mkdir()
            lock = project_cache / 'codex.lock'
            lock.write_text('live\n', encoding='utf-8')
            calls = []

            busy = checker.run_hook(
                'codex', policy_path, cache, project_root=project,
                evaluator=lambda policy: calls.append(policy) or [],
            )
            old = time.time() - 1_000
            os.utime(lock, (old, old))
            reclaimed = checker.run_hook(
                'codex', policy_path, cache, project_root=project,
                evaluator=lambda policy: calls.append(policy) or [],
            )

            self.assertFalse(busy.ran)
            self.assertTrue(reclaimed.ran)
            self.assertEqual(len(calls), 1)
            self.assertFalse(lock.exists())

    def test_malformed_state_runs_once_and_unwritable_gate_skips_checks(self):
        checker = self.checker
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            policy_path = root / 'codex.json'
            policy_path.write_text('{"harness":"codex","tools":[]}\n', encoding='utf-8')
            cache = root / 'cache'
            project = root / 'project'
            project.mkdir()
            (project / '.git').mkdir()
            project_cache = cache / checker._project_cache_key(project)
            project_cache.mkdir(parents=True)
            (project_cache / 'codex.json').write_text('{bad', encoding='utf-8')
            calls = []

            malformed = checker.run_hook(
                'codex', policy_path, cache, project_root=project,
                evaluator=lambda policy: calls.append(policy) or [],
            )
            cache_file = root / 'not-a-directory'
            cache_file.write_text('occupied\n', encoding='utf-8')
            uncached = checker.run_hook(
                'codex', policy_path, cache_file, project_root=project,
                evaluator=lambda policy: calls.append(policy) or [],
            )

            self.assertTrue(malformed.ran)
            self.assertFalse(uncached.ran)
            self.assertTrue(uncached.internal_error)
            self.assertEqual(len(calls), 1)


class UserShellPathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_checker()

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_launcher_detects_tools_and_newer_node_from_interactive_login_shell(self):
        with tempfile.TemporaryDirectory(prefix='shell path ') as temp_dir:
            root = Path(temp_dir)
            inherited_bin = root / 'inherited bin'
            user_bin = root / 'user bin'
            inherited_bin.mkdir()
            user_bin.mkdir()
            (inherited_bin / 'python').symlink_to(sys.executable)
            (inherited_bin / 'dirname').symlink_to(shutil.which('dirname'))
            old_node = inherited_bin / 'node'
            old_node.write_text('#!/bin/sh\nprintf "v14.21.3\\n"\n', encoding='utf-8')
            old_node.chmod(0o755)
            for name in ('codex', 'tokscale', 'node'):
                tool = user_bin / name
                tool.write_text('#!/bin/sh\nprintf "24.14.0\\n"\n', encoding='utf-8')
                tool.chmod(0o755)
            shell = root / 'user shell'
            shell.write_text(
                '#!/bin/sh\n'
                '[ "$1" = "-ilc" ] || exit 1\n'
                'printf "shell startup output\\n"\n'
                'printf "shell startup warning\\n" >&2\n'
                'PATH="$SMARTKIT_TEST_BIN:$PATH"\nexport PATH\n'
                'exec /bin/sh -c "$2"\n',
                encoding='utf-8',
            )
            shell.chmod(0o755)
            policy = root / 'policy.json'
            policy.write_text(json.dumps({
                'harness': 'codex',
                'tools': [
                    {
                        'id': name,
                        'name': name,
                        'target_version': '18.0.0',
                        'comparison': '>',
                        'detectors': [{
                            'kind': 'command-regex',
                            'command': [name, '--version'],
                        }],
                        'install': 'Install the tool.',
                        'upgrade': 'Upgrade the tool.',
                    }
                    for name in ('codex', 'tokscale', 'node')
                ],
            }), encoding='utf-8')

            completed = subprocess.run(
                [
                    '/bin/sh',
                    str(REPO_ROOT / 'runtime/recommended-tools/check_recommended_tools.sh'),
                    'check', '--harness', 'codex', '--policy', str(policy),
                ],
                env=dict(
                    os.environ,
                    PATH=str(inherited_bin),
                    SHELL=str(shell),
                    SMARTKIT_TEST_BIN=str(user_bin),
                ),
                capture_output=True,
                text=True,
                timeout=10,
            )

        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(completed.stdout, '')
        self.assertEqual(completed.stderr, '')

    @mock.patch('project_state.user_config.load', new=lambda: (None, {'language': 'en'}))
    def test_shell_path_failure_does_not_emit_tool_installation_findings(self):
        checker = self.checker
        for command in ('check', 'hook'):
            with self.subTest(command=command), \
                    mock.patch.object(
                        checker, 'load_user_shell_path',
                        side_effect=checker.DetectorError('shell timed out'),
                    ), \
                    mock.patch.object(checker, 'check_policy') as check, \
                    mock.patch.object(checker, 'run_hook') as hook, \
                    mock.patch.object(checker, 'record_readiness_snapshot'), \
                    mock.patch('sys.stdout', new_callable=io.StringIO) as stdout, \
                    mock.patch('sys.stderr', new_callable=io.StringIO) as stderr:
                exit_code = checker.main([command, '--harness', 'codex'])

            check.assert_not_called()
            hook.assert_not_called()
            if command == 'hook':
                self.assertEqual(exit_code, 0)
                message = json.loads(stdout.getvalue())
                self.assertTrue(message['continue'])
                self.assertIn('could not complete', message['systemMessage'])
            else:
                self.assertEqual(exit_code, 2)
                self.assertIn('could not complete', stderr.getvalue())

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_shell_path_is_preserved_when_initialization_fails(self):
        checker = self.checker
        for output in (None, 'startup output only', '\0SMARTKIT_PATH\0\0'):
            with self.subTest(output=output), \
                    mock.patch.dict(os.environ, SHELL='/bin/sh', PATH='/original'), \
                    mock.patch.object(checker, '_run_command', return_value=output):
                with self.assertRaises(checker.DetectorError):
                    checker.load_user_shell_path()
                self.assertEqual(os.environ['PATH'], '/original')

    def test_shell_path_is_unchanged_without_a_configured_shell(self):
        with mock.patch.dict(os.environ, SHELL='', PATH='/original'), \
                mock.patch.object(self.checker, '_run_command') as run:
            self.checker.load_user_shell_path()
            self.assertEqual(os.environ['PATH'], '/original')
        run.assert_not_called()


class PythonLauncherContractTest(unittest.TestCase):
    launchers = (
        REPO_ROOT / 'runtime/recommended-tools/check_recommended_tools.sh',
        REPO_ROOT / 'runtime/rules/dispatch.sh',
        REPO_ROOT / 'runtime/recommended-tools/check_recommended_tools.ps1',
        REPO_ROOT / 'runtime/rules/dispatch.ps1',
    )

    @unittest.skipUnless(os.name == 'nt', 'requires Windows PowerShell')
    def test_powershell_launchers_forward_to_compatible_python(self):
        powershell = shutil.which('powershell') or shutil.which('pwsh')
        if not powershell:
            self.skipTest('PowerShell executable is unavailable')

        for launcher in self.launchers:
            if launcher.suffix != '.ps1':
                continue
            with self.subTest(launcher=launcher.relative_to(REPO_ROOT).as_posix()):
                completed = subprocess.run(
                    [
                        powershell,
                        '-NoProfile',
                        '-ExecutionPolicy',
                        'Bypass',
                        '-Command',
                        f"& '{launcher}' --help",
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                )

                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIn('usage:', completed.stdout.lower())

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_rule_launcher_uses_python_without_probing_python3(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            executable_root = Path(temp_dir)
            (executable_root / 'python3').write_text(
                '#!/bin/sh\n: > "$DECOY_MARKER"\nexit 1\n', encoding='utf-8'
            )
            (executable_root / 'python3').chmod(0o755)
            (executable_root / 'python').symlink_to(sys.executable)
            dirname = shutil.which('dirname')
            self.assertIsNotNone(dirname)
            (executable_root / 'dirname').symlink_to(dirname)
            environment = dict(os.environ)
            environment['PATH'] = str(executable_root)
            environment.update(XDG_CONFIG_HOME=str(executable_root), LOCALAPPDATA=str(executable_root))
            environment['DECOY_MARKER'] = str(executable_root / 'decoy-used')

            completed = subprocess.run(
                ('/bin/sh', str(REPO_ROOT / 'runtime/rules/dispatch.sh'), '--help'),
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertFalse((executable_root / 'decoy-used').exists())

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn('usage:', completed.stdout.lower())

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_readiness_hook_reports_missing_python_through_host_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            executable_root = Path(temp_dir)
            dirname = shutil.which('dirname')
            self.assertIsNotNone(dirname)
            (executable_root / 'dirname').symlink_to(dirname)
            for name in ('python3', 'python'):
                candidate = executable_root / name
                candidate.write_text('#!/bin/sh\nexit 1\n', encoding='utf-8')
                candidate.chmod(0o755)
            environment = dict(os.environ, LC_ALL='C')
            environment['PATH'] = str(executable_root)
            environment.update(XDG_CONFIG_HOME=str(executable_root), LOCALAPPDATA=str(executable_root))

            completed = subprocess.run(
                (
                    '/bin/sh',
                    str(REPO_ROOT / 'runtime/recommended-tools/check_recommended_tools.sh'),
                    'hook', '--harness', 'codex',
                ),
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

        self.assertEqual(completed.returncode, 0)
        self.assertEqual(
            json.loads(completed.stdout),
            {
                'continue': True,
                'systemMessage': (
                    'ERROR: Python 3.8 or newer is required; '
                    'checked python.'
                ),
            },
        )
        self.assertIn('ERROR: Python 3.8 or newer is required', completed.stderr)

    def test_host_launchers_require_python_and_preserve_exit_contracts(self):
        powershell = shutil.which('powershell') or shutil.which('pwsh')
        host_launchers = []
        for launcher in self.launchers:
            if launcher.suffix == '.sh' and os.name == 'posix':
                host_launchers.append((launcher, ['/bin/sh', str(launcher)]))
            elif launcher.suffix == '.ps1' and powershell:
                host_launchers.append((launcher, [powershell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(launcher)]))
        if not host_launchers:
            self.skipTest('no supported host shell')
        failure = 'ERROR: Python 3.8 or newer is required; checked python.'
        for launcher, command in host_launchers:
            for availability in ('missing', 'incompatible', 'compatible'):
                with self.subTest(launcher=launcher.name, availability=availability):
                    with tempfile.TemporaryDirectory(prefix='python hook ') as temp_dir:
                        root = Path(temp_dir)
                        suffix = '.cmd' if os.name == 'nt' else ''
                        decoy = root / ('python3' + suffix)
                        marker = root / 'decoy-used'
                        if os.name == 'nt':
                            decoy.write_text('@echo decoy>"%DECOY_MARKER%"\n@exit /b 0\n')
                        else:
                            decoy.write_text('#!/bin/sh\n: > "$DECOY_MARKER"\nexit 0\n')
                            decoy.chmod(0o755)
                            dirname = shutil.which('dirname')
                            self.assertIsNotNone(dirname)
                            (root / 'dirname').symlink_to(dirname)
                        if availability != 'missing':
                            candidate = root / ('python' + suffix)
                            probe_exit = 0 if availability == 'compatible' else 1
                            if os.name == 'nt':
                                candidate.write_text(
                                    '@echo off\n'
                                    'if "%~1"=="-c" (\n'
                                    '  echo probe-noise\n'
                                    f'  exit /b {probe_exit}\n'
                                    ')\n'
                                    'echo forwarded\nexit /b 7\n'
                                )
                            else:
                                candidate.write_text(
                                    '#!/bin/sh\n'
                                    'if [ "$1" = "-c" ]; then\n'
                                    f'  echo probe-noise; exit {probe_exit}\n'
                                    'fi\n'
                                    'echo forwarded\nexit 7\n'
                                )
                                candidate.chmod(0o755)
                        environment = dict(os.environ, LC_ALL='C', PATH=str(root), DECOY_MARKER=str(marker),
                                           XDG_CONFIG_HOME=str(root), LOCALAPPDATA=str(root))
                        result = subprocess.run(command + ['--help'], env=environment, cwd=root,
                                                capture_output=True, text=True)
                        self.assertFalse(marker.exists())
                        self.assertNotIn('probe-noise', result.stdout + result.stderr)
                        if availability == 'compatible':
                            self.assertEqual(result.returncode, 7, result.stderr)
                            self.assertEqual(result.stdout.strip(), 'forwarded')
                        else:
                            self.assertEqual(result.returncode, 2, result.stderr)
                            self.assertEqual(result.stdout, '')
                            diagnostics = result.stderr.strip().splitlines()
                            self.assertEqual(diagnostics[0], failure)
                            self.assertTrue(all(line.startswith('[smartkit] WARNING:') for line in diagnostics[1:]))
                        if launcher.stem == 'check_recommended_tools':
                            result = subprocess.run(command + ['hook', '--harness', 'codex'],
                                                    env=environment, cwd=root, capture_output=True, text=True)
                            self.assertEqual(result.returncode, 0, result.stderr)
                            if availability == 'compatible':
                                self.assertEqual(result.stdout.strip(), 'forwarded')
                            else:
                                self.assertEqual(json.loads(result.stdout),
                                                 {'continue': True, 'systemMessage': failure})


class RecommendedToolMaintainerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.maintainer = load_maintainer()

    def test_every_recommended_tool_has_install_and_upgrade_handling(self):
        for policy_path in sorted(POLICY_ROOT.glob('*.json')):
            policy = json.loads(policy_path.read_text(encoding='utf-8'))
            harness = policy['harness']
            for tool in policy['tools']:
                for action in ('install', 'upgrade'):
                    with self.subTest(harness=harness, tool=tool['id'], action=action):
                        recipe = self.maintainer.resolve_recipe(harness, tool['id'], action)
                        self.assertTrue(recipe.command or recipe.manual_guidance)
                        self.assertFalse(recipe.command and recipe.manual_guidance)


    def test_maintenance_requires_consent_before_execution(self):
        executor = mock.Mock()

        with self.assertRaises(self.maintainer.ApprovalRequired):
            self.maintainer.apply_maintenance(
                'codex',
                'codegraph',
                'install',
                approved=False,
                executor=executor,
            )

        executor.assert_not_called()

    def test_configuration_requires_consent_before_write(self):
        rpc = mock.Mock(side_effect=AssertionError('configuration must remain unchanged'))

        with self.assertRaises(self.maintainer.ApprovalRequired):
            self.maintainer.configure_setting(
                'codex',
                'parallel_agent_capacity',
                approved=False,
                rpc=rpc,
            )

        rpc.assert_not_called()

    def test_configuration_write_preserves_a_concurrent_user_change(self):
        checker = self.maintainer.checker
        state = {'version': 'before', 'capacity': 3}
        writes = []

        def rpc(method, params):
            if method == 'config/read':
                snapshot = {
                    'config': {'agents': {'max_concurrent_threads_per_session': state['capacity']}},
                    'layers': [{'name': {'type': 'user', 'profile': None}, 'version': state['version']}],
                }
                state.update(version='after', capacity=8)
                return snapshot
            writes.append(params)
            if params.get('expectedVersion') != state['version']:
                raise checker.DetectorError('configuration version changed')
            state['capacity'] = params['value']
            return {}

        with self.assertRaises(self.maintainer.MaintenanceError):
            self.maintainer.configure_setting(
                'codex', 'parallel_agent_capacity', approved=True, project_root=REPO_ROOT, rpc=rpc,
            )
        self.assertEqual(state['capacity'], 8)
        self.assertEqual(writes[0].get('expectedVersion'), 'before')

    def test_configuration_write_requires_a_user_layer_version(self):
        rpc = mock.Mock(return_value={'config': {'agents': {'max_threads': 3}}, 'layers': []})
        with self.assertRaises(self.maintainer.MaintenanceError):
            self.maintainer.configure_setting(
                'codex', 'parallel_agent_capacity', approved=True, project_root=REPO_ROOT, rpc=rpc,
            )
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['config/read'])

    def test_configuration_write_uses_the_active_profile_version(self):
        state = {'capacity': 3}
        calls = []

        def rpc(method, params):
            calls.append((method, params))
            if method == 'config/value/write':
                state['capacity'] = params['value']
                return {}
            return {
                'config': {'agents': {'max_concurrent_threads_per_session': state['capacity']}},
                'layers': [
                    {'name': {'type': 'project'}, 'version': 'project-version'},
                    {'name': {'type': 'user', 'profile': 'work'}, 'version': 'profile-version'},
                    {'name': {'type': 'user', 'profile': None}, 'version': 'base-version'},
                ],
            }

        result = self.maintainer.configure_setting(
            'codex', 'parallel_agent_capacity', approved=True, project_root=REPO_ROOT, rpc=rpc,
        )
        self.assertEqual(result.status, 'completed')
        self.assertEqual(calls[1][1]['expectedVersion'], 'profile-version')

    def test_configuration_cli_reports_why_the_version_is_unavailable(self):
        with mock.patch.object(self.maintainer, 'configure_setting',
                               side_effect=self.maintainer.MaintenanceError('user configuration version is unavailable')), \
                mock.patch.object(self.maintainer.checker, 'load_user_shell_path'), \
                mock.patch('sys.stderr', new_callable=io.StringIO) as errors:
            result = self.maintainer.main([
                'configure', '--harness', 'codex', '--setting', 'parallel_agent_capacity', '--approved',
            ])
        self.assertEqual(result, 2)
        self.assertIn('user configuration version is unavailable', errors.getvalue())

    def test_configuration_maintenance_preserves_a_sufficient_capacity(self):
        for capacity in (5, 8):
            with self.subTest(capacity=capacity):
                rpc = mock.Mock(return_value={
                    'config': {'agents': {'max_concurrent_threads_per_session': capacity}},
                })
                result = self.maintainer.configure_setting(
                    'codex', 'parallel_agent_capacity', approved=True, project_root=REPO_ROOT, rpc=rpc,
                )
                self.assertEqual(result.status, 'already-satisfied')
                self.assertEqual([call.args[0] for call in rpc.call_args_list], ['config/read'])

    def test_approved_capacity_configuration_writes_five_and_verifies_six_total(self):
        effective = [{'agents': {'max_threads': 3}}]
        calls = []

        def rpc(method, params):
            calls.append((method, params))
            if method == 'config/value/write':
                effective[0] = {
                    'agents': {
                        'max_concurrent_threads_per_session': params['value'],
                    }
                }
                return {}
            return {
                'config': effective[0],
                'layers': [{'name': {'type': 'user', 'profile': None}, 'version': 'snapshot-version'}],
            }

        result = self.maintainer.configure_setting(
            'codex',
            'parallel_agent_capacity',
            approved=True,
            project_root=REPO_ROOT,
            rpc=rpc,
        )

        self.assertEqual(result.status, 'completed')
        self.assertEqual(
            calls[1],
            (
                'config/value/write',
                {
                    'keyPath': 'agents.max_concurrent_threads_per_session',
                    'value': 5,
                    'mergeStrategy': 'upsert',
                    'expectedVersion': 'snapshot-version',
                },
            ),
        )
        self.assertEqual(
            [method for method, _params in calls],
            ['config/read', 'config/value/write', 'config/read'],
        )

    def test_approved_multi_agent_configuration_uses_policy_write(self):
        rpc = mock.Mock(return_value={
            'config': {'agents': {'enabled': False}},
            'layers': [{'name': {'type': 'user', 'profile': None}, 'version': 'snapshot-version'}],
        })
        with mock.patch.object(
            self.maintainer,
            '_configuration_required',
            side_effect=(True, False),
        ):
            result = self.maintainer.configure_setting(
                'codex',
                'multi_agent',
                approved=True,
                project_root=REPO_ROOT,
                rpc=rpc,
            )

        self.assertEqual(result.status, 'completed')
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['config/read', 'config/value/write'])
        rpc.assert_any_call(
            'config/value/write',
            {
                'keyPath': 'agents.enabled',
                'value': True,
                'mergeStrategy': 'upsert',
                'expectedVersion': 'snapshot-version',
            },
        )

    def test_multi_agent_configuration_writes_supported_key_and_verifies(self):
        checker = self.maintainer.checker
        for modern in (True, False):
            with self.subTest(modern=modern):
                before = {'agents': {'enabled': False}} if modern else {'agents': None}
                after = {'agents': {'enabled': True}} if modern else {'agents': None}
                rpc = mock.Mock(side_effect=[
                    {'config': before, 'layers': [{'name': {'type': 'user'}, 'version': 'v1'}]},
                    {}, {'config': after},
                ])
                with mock.patch.object(checker, 'run_detector', side_effect=['stable false', 'stable false', 'stable true']):
                    result = self.maintainer.configure_setting('codex', 'multi_agent', approved=True,
                        project_root=REPO_ROOT, rpc=rpc)
                self.assertEqual(result.status, 'completed')
                self.assertEqual(rpc.call_args_list[1].args, ('config/value/write', {
                    'keyPath': 'agents.enabled' if modern else 'features.multi_agent',
                    'value': True, 'mergeStrategy': 'upsert', 'expectedVersion': 'v1',
                }))

    def test_multi_agent_failed_read_or_verification_does_not_claim_success(self):
        checker = self.maintainer.checker
        rpc = mock.Mock(side_effect=checker.DetectorError('unreadable'))
        with self.assertRaises(self.maintainer.MaintenanceError):
            self.maintainer.configure_setting('codex', 'multi_agent', approved=True,
                project_root=REPO_ROOT, rpc=rpc)
        self.assertEqual(rpc.call_count, 1)
        rpc = mock.Mock(return_value={
            'config': {'agents': {'enabled': False}},
            'layers': [{'name': {'type': 'user'}, 'version': 'v1'}],
        })
        result = self.maintainer.configure_setting('codex', 'multi_agent', approved=True,
            project_root=REPO_ROOT, rpc=rpc)
        self.assertEqual(result.status, 'verification-failed')
        self.assertEqual([call.args[0] for call in rpc.call_args_list],
            ['config/read', 'config/value/write', 'config/read'])

    def test_multi_agent_default_needs_no_write_and_rejection_has_no_effect(self):
        checker = self.maintainer.checker
        rpc = mock.Mock(return_value={'config': {'agents': None}})
        with mock.patch.object(checker, 'run_detector', return_value='deprecated true'):
            result = self.maintainer.configure_setting('codex', 'multi_agent', approved=True,
                project_root=REPO_ROOT, rpc=rpc)
        self.assertEqual(result.status, 'already-satisfied')
        self.assertEqual(rpc.call_count, 1)
        rpc.reset_mock()
        with self.assertRaises(self.maintainer.ApprovalRequired):
            self.maintainer.configure_setting('codex', 'multi_agent', approved=False,
                project_root=REPO_ROOT, rpc=rpc)
        rpc.assert_not_called()

    def test_configure_cli_dispatches_only_with_approved_marker(self):
        completed = self.maintainer.MaintenanceResult(
            'codex',
            'parallel_agent_capacity',
            'Codex parallel-agent capacity',
            'configure',
            'completed',
        )
        with mock.patch.object(
            self.maintainer,
            'configure_setting',
            return_value=completed,
        ) as configure, mock.patch.object(
            self.maintainer.checker, 'load_user_shell_path',
        ) as load_path, mock.patch('builtins.print'):
            exit_code = self.maintainer.main([
                'configure',
                '--harness',
                'codex',
                '--setting',
                'parallel_agent_capacity',
                '--approved',
            ])

        self.assertEqual(exit_code, 0)
        load_path.assert_called_once_with()
        configure.assert_called_once_with(
            'codex',
            'parallel_agent_capacity',
            approved=True,
            policy_path=None,
        )

    def test_approved_maintenance_executes_allowlisted_recipe_and_hides_command(self):
        executor = mock.Mock(return_value=mock.Mock(returncode=0))
        with mock.patch.object(
            self.maintainer,
            'required_action',
            side_effect=('upgrade', None),
        ):
            result = self.maintainer.apply_maintenance(
                'codex',
                'codegraph',
                'upgrade',
                approved=True,
                executor=executor,
            )

        self.assertEqual(result.status, 'completed')
        executor.assert_called_once_with(
            ['codegraph', 'upgrade'],
            check=False,
        )
        rendered = self.maintainer.render_result(result)
        self.assertIn('CodeGraph', rendered)
        self.assertIn('upgrade completed', rendered)
        self.assertNotIn('codegraph upgrade', rendered)

    def test_retired_plugin_is_not_a_supported_maintenance_target(self):
        for harness in ('codex', 'cursor', 'copilot'):
            with self.subTest(harness=harness):
                with self.assertRaises(self.maintainer.MaintenanceError):
                    self.maintainer.resolve_recipe(harness, 'superpowers', 'install')

    def test_manual_recipe_returns_manual_action_without_execution(self):
        executor = mock.Mock()
        with mock.patch.object(self.maintainer, 'required_action', return_value='install'):
            result = self.maintainer.apply_maintenance(
                'cursor',
                'cursor-agent',
                'install',
                approved=True,
                executor=executor,
            )

        self.assertEqual(result.status, 'manual-action-required')
        self.assertIn('official Cursor distribution', result.detail)
        executor.assert_not_called()


class UpstreamMigrationTest(unittest.TestCase):
    def setUp(self):
        self.checker = load_checker()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.origin = self.root / 'origin'
        self.checkout = self.root / 'checkout'
        self.trace = self.root / 'trace'

    def git(self, root, *args):
        return subprocess.run(['git', '-C', str(root), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def clone_project(self, branch='main', prefix=''):
        self.git(self.root, 'init', '-b', branch, str(self.origin))
        self.git(self.origin, 'config', 'user.name', 'Migration Test')
        self.git(self.origin, 'config', 'user.email', 'migration@example.test')
        self.folder = self.origin / prefix / '.agents'
        self.folder.mkdir(parents=True)
        (self.folder / 'smartkit.lock.json').write_text('{"sources":[],"assets":[]}', encoding='utf-8')
        self.publish('1.2.30')
        self.git(self.root, 'clone', str(self.origin), str(self.checkout))
        self.project = self.checkout / prefix

    def publish(self, version):
        (self.folder / 'config.json').write_text(json.dumps({'setupVersion': version}), encoding='utf-8')
        self.git(self.origin, 'add', '.')
        self.git(self.origin, 'commit', '-m', 'Record project setup')

    def findings(self, fetches):
        self.trace.write_bytes(b'')
        with mock.patch.dict(os.environ, {'GIT_TRACE': str(self.trace)}):
            result = self.checker.check_setup_migrations(self.project)
        trace = self.trace.read_text(encoding='utf-8')
        self.assertEqual(trace.count('built-in: git fetch '), fetches, trace)
        return result

    def test_cached_master_covers_nested_project_while_offline(self):
        self.clone_project('master', 'nested')
        self.publish('9.0.0')
        self.git(self.checkout, 'fetch', 'origin')
        self.git(self.checkout, 'remote', 'set-url', 'origin', str(self.root / 'offline'))
        self.assertEqual(self.findings(0), [])

    def test_fetch_refreshes_main_once_and_preserves_checkout_and_fetch_head(self):
        self.clone_project()
        self.publish('9.0.0')
        head = self.git(self.checkout, 'rev-parse', 'HEAD')
        config = self.project / '.agents/config.json'
        before = config.read_bytes()
        fetch_head = self.checkout / '.git/FETCH_HEAD'
        fetch_head.write_bytes(b'previous fetch\n')
        self.assertEqual(self.findings(1), [])
        self.assertEqual(self.findings(0), [])
        self.assertEqual(self.git(self.checkout, 'rev-parse', 'HEAD'), head)
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual(fetch_head.read_bytes(), b'previous fetch\n')
        self.assertEqual(self.git(self.checkout, 'status', '--porcelain'), '')

    def test_missing_tracking_refs_discovers_actual_default_before_prompting(self):
        self.clone_project('trunk')
        self.git(self.checkout, 'symbolic-ref', '--delete', 'refs/remotes/origin/HEAD')
        self.git(self.checkout, 'update-ref', '-d', 'refs/remotes/origin/trunk')
        findings = self.findings(1)
        self.assertEqual([item.code for item in findings], ['setup-required'])
        self.assertEqual(self.git(self.checkout, 'rev-parse', 'origin/trunk'),
                         self.git(self.origin, 'rev-parse', 'HEAD'))

    def test_unidentified_default_does_not_use_an_unrelated_main(self):
        self.clone_project('trunk')
        self.git(self.origin, 'checkout', '-b', 'main')
        self.publish('9.0.0')
        self.git(self.origin, 'checkout', 'trunk')
        self.git(self.checkout, 'fetch', 'origin')
        self.git(self.checkout, 'symbolic-ref', '--delete', 'refs/remotes/origin/HEAD')
        self.assertEqual([item.code for item in self.findings(1)], ['setup-required'])
        self.assertEqual(self.git(self.checkout, 'symbolic-ref', 'refs/remotes/origin/HEAD'),
                         'refs/remotes/origin/trunk')

    def test_renamed_default_is_remembered_for_the_next_offline_check(self):
        self.clone_project('master')
        self.git(self.origin, 'checkout', '-b', 'main')
        self.publish('9.0.0')
        self.assertEqual(self.findings(1), [])
        self.assertEqual(self.git(self.checkout, 'symbolic-ref', 'refs/remotes/origin/HEAD'),
                         'refs/remotes/origin/main')
        self.git(self.checkout, 'remote', 'set-url', 'origin', str(self.root / 'offline'))
        self.assertEqual(self.findings(0), [])

    def test_unreachable_origin_is_reported_without_setup_consent(self):
        self.clone_project()
        self.git(self.checkout, 'remote', 'set-url', 'origin', str(self.root / 'offline'))
        findings = self.checker.check_setup_migrations(self.project)
        self.assertEqual([item.code for item in findings], ['detector-error'])
        self.assertFalse(self.checker.HookResult(True, tuple(findings)).requires_user_prompt)

    def test_fetch_failure_after_origin_advertises_an_update_is_inconclusive(self):
        self.clone_project()
        self.publish('9.0.0')
        lock = self.checkout / '.git/refs/remotes/origin/main.lock'
        lock.write_text('busy', encoding='utf-8')
        findings = self.findings(1)
        self.assertEqual([item.code for item in findings], ['detector-error'])
        self.assertFalse(self.checker.HookResult(True, tuple(findings)).requires_user_prompt)
        self.assertEqual(lock.read_text(encoding='utf-8'), 'busy')

    def test_personal_configuration_keeps_its_local_migration_prompt(self):
        self.clone_project()
        self.publish('9.0.0')
        self.git(self.checkout, 'fetch', 'origin')
        config = self.project / '.agents/config.json'
        for mode in ('repository', 'local-only'):
            with self.subTest(mode=mode):
                config.write_text(json.dumps({'setupVersion': '1.2.30', 'maintenance': {'mode': mode}}),
                                  encoding='utf-8')
                self.assertEqual([item.code for item in self.findings(0)], ['setup-required'])

    def test_current_checkout_skips_git_entirely(self):
        self.clone_project()
        (self.project / '.agents/config.json').write_text('{"setupVersion":"9.0.0"}', encoding='utf-8')
        with mock.patch.object(subprocess, 'run', side_effect=AssertionError('unexpected Git inspection')):
            self.assertEqual(self.checker.check_setup_migrations(self.project), [])


class SetupMigrationHookTest(unittest.TestCase):
    def setUp(self):
        self.checker = load_checker()

    def test_uninitialized_is_allowed_missing_version_and_required_migration_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.assertEqual(self.checker.check_setup_migrations(target), [])
            folder = target / '.agents'
            folder.mkdir()
            (folder / 'smartkit.lock.json').write_text('{"sources":[],"assets":[]}', encoding='utf-8')
            self.assertEqual(self.checker.check_setup_migrations(target)[0].code, 'setup-required')
            (folder / 'config.json').write_text('{"setupVersion":"1.0.0"}', encoding='utf-8')
            self.assertEqual(self.checker.check_setup_migrations(target)[0].code, 'setup-required')
            (folder / 'config.json').write_text('{"setupVersion":"9.0.0"}', encoding='utf-8')
            self.assertEqual(self.checker.check_setup_migrations(target), [])

    def test_unknown_ownership_is_preserved_and_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            folder = target / '.agents'
            folder.mkdir()
            lock = folder / 'smartkit.lock.json'
            lock.write_bytes(b'{"unknown": true}')
            result = self.checker.check_setup_migrations(target)
            self.assertEqual(result[0].code, 'setup-required')
            self.assertEqual(lock.read_bytes(), b'{"unknown": true}')

    @mock.patch('project_state.user_config.load', new=lambda: (None, {'language': 'zh'}))
    def test_required_setup_delivers_readiness_prompt_without_maintenance_actions(self):
        finding = self.checker.Finding('setup-required', 'SmartKit project setup', 'missing version', 'Run setup')
        result = self.checker.HookResult(True, (finding,))
        for host in ('codex', 'cursor', 'copilot', 'qoder'):
            with self.subTest(host=host):
                with mock.patch.object(self.checker, '_prompt', wraps=self.checker._prompt) as prompts:
                    self.checker.render_hook_result(result, host, delivery='context')
                self.assertEqual([call.args[0] for call in prompts.call_args_list],
                                 ['readiness-consent.md', 'check-sequence.md'])
                self.assertEqual(prompts.call_args_list[0].kwargs['action_text'], '')
                if host in {'codex', 'qoder', 'cursor'}:
                    native = json.loads(self.checker.render_hook_result(result, host))
                    self.assertIn('B．', native.get('systemMessage', native.get('user_message', '')))

    def test_setup_and_other_findings_share_one_prompt_with_selected_maintenance_actions(self):
        findings = (
            self.checker.Finding('setup-required', 'SmartKit project setup', 'missing version', 'Run setup-project-agents'),
            self.checker.Finding('smartkit-outdated', 'SmartKit plugin', 'outdated', 'Update the plugin'),
            self.checker.Finding('tool-missing', 'Example Tool', 'missing', 'Install', 'tool', 'example', 'install'),
        )
        for host in ('codex', 'cursor', 'copilot', 'qoder'):
            with self.subTest(host=host):
                result = self.checker.HookResult(True, findings)
                with mock.patch.object(self.checker, '_prompt', side_effect=fixture_prompt):
                    output = json.loads(self.checker.render_hook_result(result, host, delivery='context'))
                if host in {'codex', 'qoder'}:
                    context = output['hookSpecificOutput']['additionalContext']
                    self.assertEqual(output['systemMessage'].count('fixture maintenance question 1'), 1)
                elif host == 'cursor':
                    context = output['additional_context']
                else:
                    context = output['additionalContext']
                for finding in findings:
                    self.assertIn(finding.message, context)
                self.assertIn('setup-project-agents', context)
                self.assertIn('apply --harness ' + host + ' --tool example --action install --approved', context)


if __name__ == '__main__':
    unittest.main()
