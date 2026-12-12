import hashlib
import importlib.util
from email.parser import Parser
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
from unittest.mock import MagicMock
from types import SimpleNamespace
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
from local_web import service as web, artifacts, storage, http_server, config
from local_web.installation import INSTALL_RECORD
from local_web.apps import status as apps
from local_web.apps import diff
from local_web_test_support import isolate_local_web


class WebServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='smartkit-web-test-')
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.environment = patch.dict(os.environ, {
            'HOME': str(self.base), 'USERPROFILE': str(self.base),
            'XDG_CACHE_HOME': str(self.base / 'cache'),
            'XDG_STATE_HOME': str(self.base / 'state'),
            'LOCALAPPDATA': str(self.base / 'local'),
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.entry = isolate_local_web(self, self.base)
        self.addCleanup(web.stop_service)
        self.project = self.base / 'project_with_underscores'
        self.project.mkdir()


    def request(self, url, headers=None):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            response = opener.open(urllib.request.Request(url, headers=headers or {}), timeout=3)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read()

    def test_browser_default_http_port_uses_the_same_loopback_authority(self):
        handler = object.__new__(http_server.WebHandler)
        handler.server = SimpleNamespace(server_port=80)
        self.assertEqual(handler.origin, 'http://127.0.0.1')
        for authority in ('127.0.0.1', '127.0.0.1:80'):
            handler.headers = Parser().parsestr(f'Host: {authority}\nOrigin: http://127.0.0.1\n')
            self.assertTrue(handler.allowed_host())
        handler.headers.replace_header('Origin', 'http://127.0.0.1:81')
        self.assertFalse(handler.allowed_host())
        handler.headers = Parser().parsestr('Host: localhost\nOrigin: http://127.0.0.1\n')
        self.assertFalse(handler.allowed_host())

    def set_plugin_version(self, version):
        web.PLUGIN_MANIFEST.write_text(json.dumps({'version': version}), encoding='utf-8')

    def install_revision(self, revision):
        storage.write_json(web.PLUGIN_ROOT / INSTALL_RECORD, {'source_type': 'git', 'revision': revision})

    def start_protocol_server(self, fields=None, *, legacy=False):
        """Start a real peer with an older or incompatible health response."""
        storage.prepare_state()
        storage.prepare_cache()
        storage.write_json(storage.state_dir() / 'service.json', {
            'schema': web.SERVICE_SCHEMA, 'port': config.load().port, 'key': 'a' * 64,
            'mode': 'applications', 'pid': 0,
        })
        original = self.entry.read_text(encoding='utf-8')
        override = (
            'from local_web.http_server import WebHandler\n'
            'original_json = WebHandler.json\n'
            'def peer_json(self, code, value):\n'
            '    if self.path == "/api/service/health":\n'
            '        value = dict(value)\n'
            f'        value.update({fields or {}!r})\n'
            + ('        value.pop("plugin_version", None)\n' if legacy else '')
            + '    return original_json(self, code, value)\n'
            'WebHandler.json = peer_json\n'
        )
        self.entry.write_text(original.replace('from local_web.cli import main', override + 'from local_web.cli import main'), encoding='utf-8')
        process = subprocess.Popen([sys.executable, '-B', str(self.entry), 'serve'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        def cleanup():
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)
            process.stderr.close()

        self.addCleanup(cleanup)
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    self.fail(process.stderr.read().decode())
                try:
                    code, _, _ = self.request(config.load().origin + '/api/service/health', {'Authorization': 'Bearer ' + 'a' * 64})
                    if code == 200:
                        return process
                except OSError:
                    pass
                time.sleep(0.05)
            self.fail('peer did not start')
        finally:
            self.entry.write_text(original, encoding='utf-8')

    def test_health_freezes_plugin_version_at_startup(self):
        first = web.ensure_service()
        self.assertEqual(web.health(web.load_state()).get('plugin_version'), '1.2.21')
        self.set_plugin_version('1.2.22')
        self.assertEqual(web.health(web.load_state()).get('plugin_version'), '1.2.21')
        self.assertEqual(web.load_state()['pid'], first['pid'])
        self.assertEqual(set(web.load_state()), {'schema', 'port', 'key', 'mode', 'pid'})

    def run_hook(self, harness, entry=None):
        result = subprocess.run([sys.executable, '-B', str(entry or self.entry), 'hook', '--harness', harness],
                                input=json.dumps({'cwd': str(self.project)}), text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')

    def running_host(self):
        state = web.load_state()
        return web.service_info(state, web.health(state))

    def test_same_version_session_hook_replaces_its_own_installation_and_preserves_preview_mode(self):
        self.install_revision('a' * 40)
        before = web.ensure_service('previews')
        self.install_revision('b' * 40)
        self.run_hook('codex')

        after = self.running_host()
        self.assertNotEqual(after['pid'], before['pid'])
        self.assertEqual(after['plugin_identity'], 'git:' + 'b' * 40)
        self.assertEqual(after['apps'], before['apps'])
        self.assertEqual(after['mode'], 'previews')

    def test_copilot_installation_change_replaces_codex_without_alternating_restarts(self):
        self.install_revision('a' * 40)
        self.run_hook('codex')
        before = self.running_host()
        copilot = self.base / 'copilot installation'
        runtime = copilot / 'runtime'
        runtime.mkdir(parents=True)
        payload = runtime / 'fixture.py'
        payload.write_text('# first payload\n', encoding='utf-8')
        entry = copilot / '__main__.py'
        original = self.entry.read_text(encoding='utf-8')
        entry.write_text(original.replace(f'service.PLUGIN_ROOT = Path({str(self.base)!r})',
                                          f'service.PLUGIN_ROOT = Path({str(copilot)!r})'), encoding='utf-8')

        self.run_hook('copilot', entry)
        self.assertEqual(self.running_host()['pid'], before['pid'])
        payload.write_text('# updated payload\n', encoding='utf-8')
        self.run_hook('copilot', entry)
        after = self.running_host()
        self.assertNotEqual(after['pid'], before['pid'])
        self.assertTrue(after['plugin_identity'].startswith('content:'))
        self.assertEqual(after['plugin_version'], before['plugin_version'])
        self.assertEqual(after['apps'], before['apps'])
        self.assertEqual(after['mode'], before['mode'])
        self.assertEqual(self.request(before['apps']['setup'])[0], 200)

        cache = runtime / '__pycache__'
        cache.mkdir()
        (cache / 'fixture.pyc').write_bytes(b'generated')
        self.run_hook('codex')
        self.run_hook('copilot', entry)
        self.assertEqual(self.running_host()['pid'], after['pid'])

    def test_failed_hook_replacement_retries_with_original_access_and_mode(self):
        self.install_revision('a' * 40)
        before = web.ensure_service('previews')
        self.install_revision('b' * 40)
        with patch.object(web.subprocess, 'Popen', side_effect=OSError('launch denied')):
            with self.assertRaisesRegex(OSError, 'launch denied'):
                web.ensure_service(session_start=True)
        self.assertTrue(web.port_available(config.load().port))

        after = web.ensure_service(session_start=True)
        self.assertEqual(after['apps'], before['apps'])
        self.assertEqual(after['mode'], 'previews')
        self.assertEqual(after['plugin_identity'], 'git:' + 'b' * 40)

    def test_diff_generation_upgrades_service_and_preserves_existing_links(self):
        first = web.ensure_service()
        first_key = web.load_state()['key']
        artifact = artifacts.create_artifact({'diff.html': b'captured'}, public_files=['diff.html'])
        artifact_url = web.publish_artifact(artifact.id)['diff.html']
        subprocess.run(['git', '-C', str(self.project), 'init'], capture_output=True, check=True)
        sample = self.project / 'sample.py'
        sample.write_bytes(b'baseline\n')
        subprocess.run(['git', '-C', str(self.project), 'add', 'sample.py'], capture_output=True, check=True)
        subprocess.run(['git', '-C', str(self.project), '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                        '-c', 'commit.gpgsign=false', 'commit', '-m', 'baseline'], capture_output=True, check=True)
        commit = subprocess.run(['git', '-C', str(self.project), 'rev-parse', 'HEAD'], capture_output=True, check=True).stdout.decode().strip()
        batch = {'repo': str(self.project), 'base': 'commit:' + commit, 'files': [{'id': 'F1', 'path': 'sample.py'}]}
        old_url = diff.links(batch)[0]['url'].replace('/diff?', '/diff/html?')
        self.assertIn('base_commit=', old_url)
        self.set_plugin_version('1.2.22')
        sample.write_bytes(b'after upgrade\n')
        diff.links(batch)
        second = web.ensure_service('previews')
        self.assertNotEqual(second['pid'], first['pid'])
        self.assertEqual(second['origin'], first['origin'])
        self.assertEqual(second['mode'], 'applications')
        self.assertEqual(web.load_state()['key'], first_key)
        self.assertEqual(self.request(first['apps']['setup'])[0], 200)
        self.assertEqual(self.request(artifact_url)[2], b'captured')
        self.assertEqual(artifacts.load_artifact(artifact.id).expires_at, artifact.expires_at)
        code, _, content = self.request(old_url)
        self.assertEqual(code, 200)
        self.assertIn(b'after&nbsp;upgrade', content)

    def test_version_ordering_reuses_equal_or_newer_peers(self):
        cases = [
            ('1.2.21', '1.2.21', True),
            ('1.10.0', '1.9.0', True),
            ('1.9.0', '1.10.0', False),
            ('1.2.22-rc.2', '1.2.22-rc.10', False),
            ('1.2.22', '1.2.22-rc.10', True),
            ('1.2.22-rc.10', '1.2.22', False),
            ('1.2.22+first', '1.2.22+second', True),
        ]
        for running, installed, reuse in cases:
            with self.subTest(running=running, installed=installed):
                self.set_plugin_version(running)
                first = web.ensure_service()
                try:
                    self.set_plugin_version(installed)
                    second = web.ensure_service('previews')
                    self.assertEqual(first['pid'] == second['pid'], reuse)
                    self.assertEqual(second['mode'], 'applications')
                finally:
                    web.stop_service()

    def test_legacy_authenticated_peer_is_replaced(self):
        old = self.start_protocol_server(legacy=True)
        state = web.load_state()
        result = subprocess.run([sys.executable, '-B', str(self.entry), 'hook', '--harness', 'codex'],
                                input=json.dumps({'cwd': str(self.project)}), text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        second = web.ensure_service()
        self.assertNotEqual(second['pid'], old.pid)
        self.assertEqual(web.load_state()['key'], state['key'])
        self.assertEqual(web.health(web.load_state()).get('plugin_version'), '1.2.21')

    def test_invalid_peer_version_is_not_treated_as_legacy(self):
        old = self.start_protocol_server({'plugin_version': None})
        state_file = storage.state_dir() / 'service.json'
        before = state_file.read_bytes()
        with self.assertRaisesRegex(ValueError, 'version'):
            web.ensure_service()
        self.assertIsNone(old.poll())
        self.assertEqual(state_file.read_bytes(), before)

    def test_invalid_installed_version_preserves_running_peer(self):
        first = web.ensure_service()
        state_file = storage.state_dir() / 'service.json'
        before = state_file.read_bytes()
        for version in ('1.02.3', '1.2', '1.2.3-01', '', None):
            with self.subTest(version=version):
                self.set_plugin_version(version)
                with self.assertRaisesRegex(ValueError, 'version'):
                    web.ensure_service()
                self.assertEqual(web.health(web.load_state())['pid'], first['pid'])
                self.assertEqual(state_file.read_bytes(), before)

    def test_incompatible_peer_remains_untouched(self):
        old = self.start_protocol_server({'schema': 'smartkit.local-web/v999', 'plugin_version': '999.0.0'})
        state_file = storage.state_dir() / 'service.json'
        before = state_file.read_bytes()
        with self.assertRaisesRegex(OSError, 'unverified'):
            web.ensure_service()
        self.assertIsNone(old.poll())
        self.assertEqual(state_file.read_bytes(), before)

    def test_concurrent_upgrade_returns_one_replacement(self):
        first = web.ensure_service()
        self.set_plugin_version('1.2.22')
        processes = [subprocess.Popen([sys.executable, '-B', str(self.entry), 'ensure'],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(4)]
        try:
            results = []
            for process in processes:
                stdout, stderr = process.communicate(timeout=15)
                self.assertEqual(process.returncode, 0, stderr.decode())
                results.append(json.loads(stdout))
            self.assertEqual(len({value['pid'] for value in results}), 1)
            self.assertNotEqual(results[0]['pid'], first['pid'])
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                process.wait()

    def test_failed_upgrade_stop_keeps_state_and_honors_deadline(self):
        first = web.ensure_service()
        self.set_plugin_version('1.2.22')
        state_file = storage.state_dir() / 'service.json'
        before = state_file.read_bytes()
        started = time.monotonic()
        with patch.object(web, 'START_TIMEOUT', 0.2), patch.object(web.os, 'kill'):
            with self.assertRaises(TimeoutError):
                web.ensure_service()
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(web.health(web.load_state())['pid'], first['pid'])
        self.assertEqual(state_file.read_bytes(), before)

    def test_upgrade_waits_for_port_after_health_disappears(self):
        web.ensure_service()
        self.set_plugin_version('1.2.22')
        state_file = storage.state_dir() / 'service.json'
        before = state_file.read_bytes()
        running = web.health(web.load_state())
        responses = iter([running])
        with patch.object(web, 'START_TIMEOUT', 0.2), patch.object(web.os, 'kill'), \
                patch.object(web, 'health', side_effect=lambda _: next(responses, None)), \
                patch.object(web, 'port_available', return_value=False):
            with self.assertRaises(TimeoutError):
                web.ensure_service()
        self.assertEqual(state_file.read_bytes(), before)

    def test_failed_upgrade_start_does_not_return_urls(self):
        web.ensure_service()
        self.set_plugin_version('1.2.22')
        with patch.object(web.subprocess, 'Popen', side_effect=OSError('launch denied')):
            with self.assertRaisesRegex(OSError, 'launch denied'):
                web.ensure_service()
        self.assertTrue(web.port_available(config.load().port))

    def test_replacement_with_wrong_startup_version_never_becomes_ready(self):
        for reported in ('1.2.20', 'invalid'):
            with self.subTest(reported=reported):
                web.ensure_service()
                self.set_plugin_version('1.2.22')
                original = self.entry.read_text(encoding='utf-8')
                self.entry.write_text(original.replace(
                    'from local_web.cli import main',
                    f'service._installed_version = lambda: {reported!r}\nfrom local_web.cli import main',
                ), encoding='utf-8')
                try:
                    with patch.object(web, 'START_TIMEOUT', 0.6):
                        with self.assertRaises((TimeoutError, ValueError)):
                            web.ensure_service()
                    self.assertTrue(web.port_available(config.load().port))
                finally:
                    self.entry.write_text(original, encoding='utf-8')
                    web.stop_service()
                    self.set_plugin_version('1.2.21')

    def test_publish_only_declared_immutable_files_and_private_pages(self):
        artifact = artifacts.create_artifact({'0001/diff.html': b'<!doctype html><title>fixed_diff</title>',
                                               'raw/before.txt': b'secret before'}, public_files=['0001/diff.html'])
        path = artifact.files['0001/diff.html'].path
        info = web.ensure_service()
        candidate = info['origin'] + '/preview/' + artifact.id + '/0001/diff.html'
        self.assertEqual(self.request(candidate)[0], 404)
        urls = web.publish_artifact(artifact.id)
        url = urls['0001/diff.html']
        code, headers, body = self.request(url)
        self.assertEqual(code, 200)
        self.assertIn('text/html', headers['Content-Type'])
        self.assertEqual(body, path.read_bytes())
        self.assertIn('sandbox allow-scripts', headers['Content-Security-Policy'])
        self.assertIn("connect-src 'none'", headers['Content-Security-Policy'])
        self.assertNotIn('allow-same-origin', headers['Content-Security-Policy'])
        self.assertIsNone(headers.get('Access-Control-Allow-Origin'))
        self.assertEqual(self.request(info['origin'] + '/preview/' + artifact.id + '/raw/before.txt')[0], 404)
        self.assertEqual(self.request(url.replace('diff.html', '%2e%2e/service.json'))[0], 404)
        self.assertEqual(self.request(url, {'Host': 'attacker.example'})[0], 403)
        self.assertEqual(self.request(url, {'Origin': 'https://attacker.example'})[0], 403)
        self.assertEqual(self.request(info['origin'] + '/api/readiness/')[0], 403)
        self.assertEqual(self.request(info['apps']['readiness'], {'Origin': 'null'})[0], 403)
        self.assertEqual(self.request(info['apps']['readiness'], {'Sec-Fetch-Site': 'cross-site'})[0], 403)
        self.assertEqual(web.publish_artifact(artifact.id), urls)
        self.assertEqual(artifacts.load_artifact(artifact.id).expires_at, artifact.expires_at)
        path.write_bytes(b'changed')
        self.assertEqual(self.request(url)[0], 409)
        with self.assertRaises(ValueError):
            web.publish_artifact(artifact.id)

    def test_expiry_does_not_depend_on_physical_cleanup(self):
        artifact = artifacts.create_artifact({'diff.html': b'fixed_diff'}, public_files=['diff.html'],
                                             retention=timedelta(seconds=1))
        url = web.publish_artifact(artifact.id)['diff.html']
        time.sleep(1.05)
        code, _, body = self.request(url)
        self.assertEqual(code, 410)
        self.assertNotIn(b'fixed_diff', body)
        self.assertTrue(artifact.files['diff.html'].path.exists())
        foreign = artifacts.cache_root() / 'foreign.json'
        foreign.write_text('{"important":"preserve"}')
        artifacts.create_artifact({'new.txt': b'new'})
        self.assertIsNone(artifacts.load_artifact(artifact.id))
        self.assertTrue(foreign.exists())

    def test_startup_cleans_expired_private_groups_without_page_reads(self):
        with patch.object(artifacts.time, 'time', return_value=time.time() - 1000000):
            old = artifacts.create_artifact({'private.txt': b'expired'})
        self.assertTrue(old.files['private.txt'].path.exists())
        web.ensure_service()
        deadline = time.monotonic() + 3
        while old.files['private.txt'].path.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse(old.files['private.txt'].path.exists())

    def test_maintenance_retries_after_failure_and_honors_stop(self):
        stopped = MagicMock()
        stopped.is_set.return_value = False
        stopped.wait.side_effect = [False, True]
        logger = MagicMock()
        with patch.object(web, 'cleanup_artifacts', side_effect=[OSError('cleanup failed'), None]) as cleanup:
            web._maintain_artifacts(stopped, logger)
        self.assertEqual(cleanup.call_count, 2)
        logger.exception.assert_called_once()
        self.assertEqual(stopped.wait.call_count, 2)

    def test_slow_cleanup_does_not_block_startup_health_or_reuse(self):
        started = self.base / 'cleanup-started'
        released = self.base / 'cleanup-release'
        self.addCleanup(lambda: released.touch())
        override = (
            'import time\n'
            'def slow_cleanup():\n'
            f'    Path({str(started)!r}).touch()\n'
            f'    while not Path({str(released)!r}).exists():\n'
            '        time.sleep(0.02)\n'
            'service.cleanup_artifacts = slow_cleanup\n'
        )
        self.entry.write_text(self.entry.read_text().replace('from local_web.cli import main', override + 'from local_web.cli import main'))
        with patch.object(web, 'cleanup_artifacts', side_effect=AssertionError('ensure attempted maintenance')):
            first = web.ensure_service()
            deadline = time.monotonic() + 3
            while not started.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(started.exists())
            self.assertFalse(released.exists())
            self.assertIsNotNone(web.health(web.load_state()))
            self.assertEqual(web.ensure_service()['pid'], first['pid'])
            self.assertFalse(released.exists())

    def test_failed_background_cleanup_leaves_service_healthy(self):
        override = (
            'def failed_cleanup():\n'
            '    raise OSError("injected cleanup failure")\n'
            'service.cleanup_artifacts = failed_cleanup\n'
        )
        self.entry.write_text(self.entry.read_text().replace('from local_web.cli import main', override + 'from local_web.cli import main'))
        first = web.ensure_service()
        log = storage.state_dir() / 'requests.log'
        deadline = time.monotonic() + 3
        while 'injected cleanup failure' not in log.read_text() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertIn('injected cleanup failure', log.read_text())
        self.assertIsNotNone(web.health(web.load_state()))
        self.assertEqual(web.ensure_service()['pid'], first['pid'])

    def test_status_reports_frozen_running_version(self):
        web.ensure_service()
        self.set_plugin_version('1.2.22')
        result = subprocess.run([sys.executable, '-B', str(self.entry), 'status'], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['service']['plugin_version'], '1.2.21')

    def test_status_page_links_are_offered_for_findings_in_each_hook_protocol(self):
        observation = {'status': 'findings', 'captured_at': time.time(), 'message': '',
                       'findings': [{'code': 'setup-required', 'tool': 'SmartKit project setup',
                                     'message': 'migration needed', 'guidance': 'Run setup'}]}
        for harness in ('codex', 'cursor', 'copilot', 'qoder'):
            with self.subTest(harness=harness):
                apps.record_project(self.project, harness, observation)
                result = subprocess.run([sys.executable, '-B', str(self.entry), 'hook', '--harness', harness],
                                        input=json.dumps({'cwd': str(self.project)}), capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(result.stdout)
                if harness in ('codex', 'qoder'):
                    context = payload['hookSpecificOutput']['additionalContext']
                else:
                    context = payload['additional_context' if harness == 'cursor' else 'additionalContext']
                info = web.ensure_service()
                self.assertIn(info['apps']['readiness'].split('/?')[0], context)
                self.assertIn(info['apps']['setup'].split('/?')[0], context)
                self.assertNotIn('apply --harness', context)
        clean = dict(observation, status='passed', findings=[])
        apps.record_project(self.project, 'codex', clean)
        self.assertEqual(apps.hook_page_links(self.project, 'codex', web.ensure_service()['apps']), {})

    def test_reuse_detached_hook_and_restart_return_current_origin(self):
        result = subprocess.run([sys.executable, '-B', str(self.entry), 'hook', '--harness', 'codex'],
                                input=json.dumps({'cwd': str(self.project)}), text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, '')
        first = web.ensure_service()
        first_key = web.load_state()['key']
        cached = artifacts.create_artifact({'diff.html': b'fixed'}, public_files=['diff.html'])
        artifact = web.publish_artifact(cached.id)['diff.html']
        subprocess.run(['git', '-C', str(self.project), 'init'], capture_output=True, check=True)
        sample = self.project / 'live.py'
        sample.write_bytes(b'baseline\n')
        subprocess.run(['git', '-C', str(self.project), 'add', 'live.py'], capture_output=True, check=True)
        baseline = subprocess.run(['git', '-C', str(self.project), 'rev-parse', ':live.py'], capture_output=True, check=True).stdout.decode().strip()
        live_url = diff.Target(self.project, 'live.py', 'blob:' + baseline).url(html_only=True)
        sample.write_bytes(b'before restart\n')
        self.assertEqual(self.request(live_url)[0], 200)
        self.assertEqual(web.ensure_service()['pid'], first['pid'])
        self.assertEqual(self.request(first['apps']['setup'])[0], 200)
        self.assertEqual(self.request(artifact)[0], 200)
        self.assertTrue(web.stop_service())
        second = web.ensure_service()
        self.assertEqual(second['origin'], first['origin'])
        sample.write_bytes(b'after restart\n')
        code, _, live_content = self.request(live_url)
        self.assertEqual(code, 200)
        self.assertIn(b'baseline', live_content)
        self.assertIn(b'after&nbsp;restart', live_content)
        self.assertNotEqual(second['pid'], first['pid'])
        self.assertNotEqual(web.load_state()['key'], first_key)
        self.assertEqual(self.request(second['apps']['setup'])[0], 200)
        self.assertTrue(second['apps']['setup'].startswith(second['origin'] + '/setup/'))
        refreshed_artifact = second['origin'] + urlsplit(artifact).path
        self.assertEqual(self.request(refreshed_artifact)[0], 200)
        result = subprocess.run([sys.executable, '-B', str(self.entry), 'status'], text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['service']['origin'], second['origin'])


    def test_preview_only_process_exits_without_remaining_artifacts(self):
        info = web.ensure_service('previews')
        deadline = time.monotonic() + 13
        while web.health(web.load_state()) and time.monotonic() < deadline:
            time.sleep(0.2)
        self.assertIsNone(web.health(web.load_state()))
        restarted = web.ensure_service()
        self.assertNotEqual(restarted['pid'], info['pid'])
        self.assertEqual(web.load_state()['port'], int(restarted['origin'].rsplit(':', 1)[1]))

    @unittest.skipUnless(os.name == 'nt', 'Windows byte-lock initialization')
    def test_windows_cold_lock_waits_after_stale_empty_file_observation(self):
        started = threading.Event()
        done = threading.Event()
        acquired = threading.Event()
        failures = []
        lock = storage.prepare_state() / 'start.lock'
        original_stat = Path.stat

        def observe(path, *args, **kwargs):
            if path == lock and threading.current_thread() is waiter:
                # This contender observed the empty file before the owner locked it.
                return SimpleNamespace(st_size=0)
            return original_stat(path, *args, **kwargs)

        def wait_for_lock():
            started.set()
            try:
                with web.start_lock(deadline=time.monotonic() + 3):
                    acquired.set()
            except OSError as error:
                failures.append(error)
            finally:
                done.set()

        waiter = threading.Thread(target=wait_for_lock)
        try:
            with web.start_lock(), patch.object(Path, 'stat', observe):
                waiter.start()
                self.assertTrue(started.wait(2))
                self.assertFalse(done.wait(0.2), repr(failures))
            waiter.join(4)
            self.assertFalse(waiter.is_alive())
            self.assertEqual(failures, [])
            self.assertTrue(acquired.is_set())
        finally:
            if waiter.ident is not None:
                waiter.join(4)

    def test_concurrent_ensure_returns_one_server(self):
        processes = [subprocess.Popen([sys.executable, '-B', str(self.entry), 'ensure'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                     for _ in range(4)]
        try:
            results = []
            for process in processes:
                stdout, stderr = process.communicate(timeout=20)
                self.assertEqual(process.returncode, 0, stderr.decode())
                results.append(json.loads(stdout))
            self.assertEqual(len({value['pid'] for value in results}), 1)
            self.assertEqual(len({value['origin'] for value in results}), 1)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    def test_slow_request_does_not_make_a_healthy_server_look_conflicted(self):
        info = web.ensure_service()
        port = int(info['origin'].rsplit(':', 1)[1])
        with socket.create_connection(('127.0.0.1', port), timeout=3) as slow:
            slow.sendall(b'GET /api/service/health HTTP/1.1\r\n')
            time.sleep(0.05)
            self.assertEqual(web.ensure_service()['pid'], info['pid'])

    def test_startup_returns_verified_pid_when_loaded_snapshot_still_has_zero(self):
        load_state = web.load_state
        def lagging_snapshot():
            state = load_state()
            if state is not None and web.health(state):
                return {**state, 'pid': 0}
            return state
        with patch.object(web, 'load_state', side_effect=lagging_snapshot):
            info = web.ensure_service()
        self.assertGreater(info['pid'], 0)
        self.assertEqual(info['pid'], web.health(load_state())['pid'])


    def test_fixed_port_conflict_preserves_state_and_unknown_process(self):
        web.ensure_service()
        state_file = storage.state_dir() / 'service.json'
        original = state_file.read_bytes()
        web.stop_service()
        # A crashed or older host may have left its last state on disk.
        state_file.write_bytes(original)
        with socket.socket() as other:
            if os.name != 'nt':
                other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            other.bind((web.HOST, config.load().port))
            other.listen()
            with self.assertRaisesRegex(OSError, 'unverified'):
                web.ensure_service()
            with self.assertRaisesRegex(OSError, 'unverified'):
                web.stop_service()
            self.assertEqual(other.getsockname()[1], config.load().port)
            self.assertEqual(state_file.read_bytes(), original)

    def test_invalid_state_is_preserved_instead_of_replaced(self):
        web.ensure_service()
        state_file = storage.state_dir() / 'service.json'
        original = state_file.read_bytes()
        web.stop_service()
        # A crashed or older host may have left its last state on disk.
        state_file.write_bytes(original)
        state_file.write_bytes(b'{invalid state')
        try:
            with self.assertRaises(ValueError):
                web.ensure_service()
            self.assertEqual(state_file.read_bytes(), b'{invalid state')
        finally:
            state_file.write_bytes(original)

    def test_cache_confinement_and_redirects(self):
        web.ensure_service()
        artifact = artifacts.create_artifact({'diff.html': b'captured'}, public_files=['diff.html'])
        outside = self.base / 'private.html'
        outside.write_bytes(b'private')
        for name in ('../private', '/private', 'a\\b', 'a//b', 'a/./b'):
            with self.assertRaises(ValueError):
                artifacts.create_artifact({name: b'invalid'})
        if os.name != 'nt':
            path = artifact.files['diff.html'].path
            path.unlink()
            path.symlink_to(outside)
            with self.assertRaises(ValueError):
                web.publish_artifact(artifact.id)


    def test_readiness_and_setup_are_read_only_and_missing_evidence_is_explicit(self):
        apps.record_project(self.project, 'codex')
        self.assertEqual(apps.application_data('readiness')['projects'][0]['readiness']['status'], 'unavailable')
        observation = {'status': 'findings', 'captured_at': time.time(), 'message': '',
                       'findings': [{'code': 'test', 'tool': 'test <tool>', 'message': 'needs work', 'guidance': 'ask owner'}]}
        apps.record_project(self.project, 'codex', observation)
        apps.record_project(self.project, 'codex')
        info = web.ensure_service()
        before = {str(path): path.read_bytes() for root in (self.project, apps.cache_dir()) for path in root.rglob('*') if path.is_file()}
        for _ in range(2):
            code, _, body = self.request(info['apps']['readiness'])
            self.assertEqual(code, 200)
            self.assertIn('存在待处理发现'.encode(), body)
            self.assertIn(b'test &lt;tool&gt;', body)
            self.assertNotIn(b'test <tool>', body)
            code, _, body = self.request(info['apps']['setup'])
            self.assertEqual(code, 200)
            self.assertIn('尚未初始化'.encode(), body)
        after = {str(path): path.read_bytes() for root in (self.project, apps.cache_dir()) for path in root.rglob('*') if path.is_file()}
        self.assertEqual(before, after)
        self.assertEqual(apps.application_data('readiness')['projects'][0]['readiness'], observation)
        state = web.load_state()
        code, _, body = self.request(info['origin'] + '/api/readiness/?key=' + state['key'])
        self.assertEqual(code, 200)
        self.assertNotIn('action', json.loads(body)['projects'][0]['readiness']['findings'][0])

    def test_preview_mode_can_upgrade_but_never_downgrade_applications(self):
        first = web.ensure_service('previews')
        self.assertEqual(first['mode'], 'previews')
        self.assertEqual(self.request(first['apps']['setup'])[0], 404)
        second = web.ensure_service('applications')
        self.assertEqual(first['pid'], second['pid'])
        self.assertEqual(self.request(second['apps']['setup'])[0], 200)
        self.assertEqual(web.ensure_service('previews')['mode'], 'applications')

    def test_readiness_owner_publishes_complete_results_but_skipped_gate_preserves_them(self):
        checker_spec = importlib.util.spec_from_file_location('web_readiness_owner', ROOT / 'runtime/recommended-tools/check_recommended_tools.py')
        checker = importlib.util.module_from_spec(checker_spec)
        sys.modules[checker_spec.name] = checker
        checker_spec.loader.exec_module(checker)
        finding = checker.Finding('missing', 'tool', 'needs work', 'ask owner', action={'private': 'never expose'})
        with patch.object(checker, 'resolve_project_root', return_value=self.project):
            checker.record_readiness_snapshot(checker.HookResult(True, (finding,)), 'codex')
            original = apps.project_records()[0]['readiness']
            checker.record_readiness_snapshot(checker.HookResult(False), 'codex')
            self.assertEqual(apps.project_records()[0]['readiness'], original)
            self.assertNotIn('action', original['findings'][0])
            checker.record_readiness_snapshot(checker.HookResult(True, internal_error=True), 'codex')
            self.assertEqual(apps.project_records()[0]['readiness']['status'], 'failed')
            checker.record_readiness_snapshot(checker.HookResult(True), 'codex')
            self.assertEqual(apps.project_records()[0]['readiness']['status'], 'passed')


if __name__ == '__main__':
    unittest.main()
