from __future__ import annotations

from contextlib import contextmanager
from http.client import HTTPConnection
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from typing import Any, Iterator, Optional
import unittest
from urllib.parse import parse_qs, urlsplit


ENTRY = Path(__file__).resolve().parents[1] / 'runtime/local_web/__main__.py'
HOST = '127.0.0.1'
BASE_URL = 'https://preview.example.invalid/smartkit'


def loopback_origin(port: int) -> str:
    return f'http://{HOST}:{port}'


@contextmanager
def disposable_socket() -> Iterator[socket.socket]:
    while True:
        with socket.socket() as candidate:
            candidate.bind((HOST, 0))
            if candidate.getsockname()[1] != 47821:
                yield candidate
                return


class LocalWebConfigCliTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='smartkit-web-config-')
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                        XDG_CONFIG_HOME=str(self.home / 'config'), XDG_CACHE_HOME=str(self.home / 'cache'),
                        XDG_STATE_HOME=str(self.home / 'state'), LOCALAPPDATA=str(self.home / 'local'))
        config_root = self.home / ('local' if os.name == 'nt' else 'config')
        self.config_path = config_root / 'smartkit/config.toml'

    def cli(self, *args: str, payload: Optional[dict] = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, '-B', str(ENTRY), *args], cwd=self.home, env=self.env,
                              input=json.dumps(payload) if payload is not None else '',
                              capture_output=True, text=True, encoding='utf-8', timeout=70)

    def output(self, *args: str, payload: Optional[dict] = None) -> Any:
        result = self.cli(*args, payload=payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def free_port(self) -> int:
        with disposable_socket() as candidate:
            return candidate.getsockname()[1]

    def configure(self, port: int, *, base_url: Optional[str] = None) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        value = f'[local_web]\nport = {port}\n'
        if base_url is not None:
            value += f'base_url = "{base_url}"\n'
        self.config_path.write_text(value, encoding='utf-8')

    def expected_config(self, port: int, *, base_url: Optional[str] = None) -> dict:
        return {'path': str(self.config_path), 'port': port,
                'origin': loopback_origin(port), 'base_url': base_url or loopback_origin(port)}

    def start_configured(self, port: int, *, base_url: Optional[str] = None) -> dict:
        self.configure(port, base_url=base_url)
        # Read back the disposable configuration before starting any listener.
        self.assertEqual(self.output('status')['config'], self.expected_config(port, base_url=base_url))
        self.addCleanup(self.output, 'stop')
        info = self.output('ensure')
        self.assertEqual(info['origin'], loopback_origin(port))
        return info

    def request(self, port: int, path: str, *, headers: Optional[dict] = None) -> tuple[int, bytes]:
        connection = HTTPConnection(HOST, port, timeout=3)
        try:
            connection.request('GET', path, headers=headers or {})
            with connection.getresponse() as response:
                return response.status, response.read()
        finally:
            connection.close()

    def capture(self) -> str:
        (self.home / 'report.html').write_text('<title>Captured preview</title>', encoding='utf-8')
        (self.home / 'private.txt').write_text('Private capture data', encoding='utf-8')
        inputs = self.home / 'capture.json'
        inputs.write_text(json.dumps({'files': {'report.html': 'report.html', 'private.txt': 'private.txt'},
                                      'public': ['report.html']}), encoding='utf-8')
        return self.output('create', '--input', str(inputs))['id']

    def diff_link(self) -> dict:
        repo = self.home / 'repo'
        repo.mkdir()
        subprocess.run(['git', 'init', str(repo)], env=self.env, cwd=self.home,
                       capture_output=True, check=True, timeout=10)
        (repo / 'sample.txt').write_text('local edit\n', encoding='utf-8')
        return self.output('diff', '--input', '-', payload={
            'repo': str(repo), 'base': 'absent', 'files': [{'id': 'F1', 'path': 'sample.txt'}],
        })[0]

    def test_status_without_config_reports_defaults_without_starting(self) -> None:
        self.assertEqual(self.output('status'), {
            'config': self.expected_config(47821), 'running': False, 'service': None,
        })
        if os.name != 'nt':
            self.env.pop('XDG_CONFIG_HOME')
            self.config_path = self.home / '.config/smartkit/config.toml'
            self.assertEqual(self.output('status')['config'], self.expected_config(47821))
        self.assertEqual(list(self.home.iterdir()), [])

    def test_port_only_changes_the_actual_listener_and_generated_links(self) -> None:
        port = self.free_port()
        info = self.start_configured(port)
        origin = loopback_origin(port)
        running = self.output('status')
        self.assertTrue(running['running'])
        self.assertEqual(running['service']['pid'], info['pid'])
        self.assertEqual(running['service']['origin'], origin)

        result = self.diff_link()
        self.assertTrue(result['url'].startswith(origin + '/diff?'))
        self.assertEqual(result['markdown'], f"[sample.txt]({result['url']})")
        target = urlsplit(result['url'])
        code, body = self.request(port, '/diff/html?' + target.query)
        self.assertEqual(code, 200)
        self.assertIn(b'local&nbsp;edit', body)

        identity = self.capture()
        preview_path = f'/preview/{identity}/report.html'
        self.assertEqual(self.output('publish', '--id', identity), {'report.html': origin + preview_path})
        self.assertEqual(self.request(port, preview_path), (200, b'<title>Captured preview</title>'))
        self.assertEqual(self.request(port, preview_path, headers={'Host': f'{HOST}:47821'})[0], 403)
        self.assertEqual(self.request(port, preview_path, headers={'Origin': loopback_origin(47821)})[0], 403)

    def test_external_base_changes_review_and_preview_links_but_keeps_control_local(self) -> None:
        self.env["SMARTKIT_DIFF_SHARES"] = str(self.home / "shares")
        (self.home / "shares").mkdir()
        port = self.free_port()
        info = self.start_configured(port, base_url=BASE_URL)
        origin = loopback_origin(port)
        identity = self.capture()
        preview_path = f'/preview/{identity}/report.html'
        self.assertEqual(self.output('publish', '--id', identity), {'report.html': BASE_URL + preview_path})
        url = self.diff_link()['url']
        self.assertTrue(url.startswith(BASE_URL + '/diff#'))
        self.assertEqual(urlsplit(url).query, '')
        token = urlsplit(url).fragment
        self.assertRegex(token, r"^[A-Za-z0-9_-]{43}$")
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        probe = "/review-owner/" + digest
        public = {"Origin": "https://preview.example.invalid"}
        code, reply = self.request(port, probe, headers=public)
        self.assertEqual(code, 200)
        handoff = json.loads(reply)
        self.assertRegex(handoff["proof"], r"^[a-f0-9]{64}$")
        self.assertEqual(self.request(port, probe, headers={"Origin": "https://unrelated.invalid"})[0], 403)
        self.assertEqual(self.request(port, "/review-owner/" + "b" * 64, headers=public)[0], 404)
        handoff_path = "/review-local/" + digest + "/"
        self.assertEqual(self.request(port, handoff_path + "0" * 64)[0], 404)
        code, opened = self.request(port, handoff_path + handoff["handoff"],
                                    headers={"Sec-Fetch-Mode":"navigate", "Sec-Fetch-Dest":"document"})
        self.assertEqual(code, 200)
        self.assertIn(b"const automatic=true", opened)
        self.assertEqual(self.request(port, preview_path)[0], 200)
        self.assertEqual(self.request(port, f'/preview/{identity}/private.txt')[0], 404)

        for name in ('setup', 'readiness'):
            with self.subTest(app=name):
                url = info['apps'][name]
                self.assertTrue(url.startswith(f'{origin}/{name}/?key='))
                self.assertEqual(self.request(port, f'/{name}/')[0], 403)
        key = parse_qs(urlsplit(info['apps']['setup']).query)['key'][0]
        health = '/api/service/health'
        self.assertEqual(self.request(port, health)[0], 403)
        code, body = self.request(port, health, headers={'Authorization': 'Bearer ' + key})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)['pid'], info['pid'])
        self.assertEqual(self.request(port, preview_path, headers={'Host': 'preview.example.invalid'})[0], 403)
        self.assertEqual(self.request(port, preview_path, headers={'Origin': 'https://preview.example.invalid'})[0], 403)

    def test_invalid_config_fails_before_publishing(self) -> None:
        port = self.free_port()
        self.start_configured(port)
        identity = self.capture()
        preview_path = f'/preview/{identity}/report.html'
        try:
            for content in ('[local_web', '[local_web]\nbase_url = "file:///private"\n'):
                with self.subTest(content=content):
                    self.config_path.write_text(content, encoding='utf-8')
                    result = self.cli('publish', '--id', identity)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn(str(self.config_path), result.stderr)
                    self.assertEqual(result.stdout, '')
                    self.assertEqual(self.request(port, preview_path)[0], 404)
        finally:
            self.configure(port)

    def test_occupied_configured_port_does_not_stop_its_owner(self) -> None:
        with disposable_socket() as occupied:
            occupied.listen()
            port = occupied.getsockname()[1]
            self.configure(port)
            self.assertEqual(self.output('status')['config'], self.expected_config(port))
            result = self.cli('ensure')
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(f'{HOST}:{port}', result.stderr)
            self.assertIn('unverified', result.stderr)
            self.assertFalse(self.output('status')['running'])
            with socket.create_connection((HOST, port), timeout=3):
                pass

    def test_port_change_requires_stopping_the_recorded_instance(self) -> None:
        old_port = self.free_port()
        old = self.start_configured(old_port)
        new_port = self.free_port()
        self.configure(new_port)

        result = self.cli('ensure')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('stop', result.stderr)
        pending = self.output('status')
        self.assertTrue(pending['running'])
        self.assertEqual(pending['service']['origin'], loopback_origin(old_port))
        self.assertEqual(pending['service']['pid'], old['pid'])
        self.assertEqual(pending['config'], self.expected_config(new_port))

        self.assertTrue(self.output('stop')['stopped'])
        self.assertFalse(self.output('status')['running'])
        # Another program can claim the released port while the new service starts.
        with socket.socket() as other:
            if os.name != 'nt':
                other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            other.bind((HOST, old_port))
            other.listen()
            self.assertEqual(self.output('ensure')['origin'], loopback_origin(new_port))
