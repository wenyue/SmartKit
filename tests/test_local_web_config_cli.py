from __future__ import annotations

from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from threading import Thread
from typing import Any, Iterator, Optional
import unittest
from urllib.parse import urlsplit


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

    def test_base_url_alone_keeps_links_local(self) -> None:
        port = self.free_port()
        self.start_configured(port, base_url=BASE_URL)
        preview = self.output("publish", "--id", self.capture())["report.html"]
        review = self.diff_link()["url"]
        self.assertTrue(preview.startswith(loopback_origin(port) + "/preview/"))
        self.assertTrue(review.startswith(loopback_origin(port) + "/diff?"))
        self.assertEqual(self.request(port, urlsplit(preview).path, headers={"Host": "preview.example.invalid"})[0], 403)

    @unittest.skipUnless(sys.platform.startswith("linux"), "authenticated deployment is Linux-only")
    def test_owner_proxy_reaches_the_same_service_without_making_links_authorize_access(self) -> None:
        port = self.free_port()
        owner = "test-owner"
        issued = "1" * 64
        token = self.home / "proxy-token"
        token.write_text(issued, encoding="ascii")
        token.chmod(0o600)
        link = self.home / "repo"
        self.configure(port, base_url=BASE_URL)
        with self.config_path.open("a", encoding="utf-8") as config:
            config.write(f'proxy_token_file = {json.dumps(str(token))}\npreview_roots = [{json.dumps(str(link))}]\n')
        self.addCleanup(self.output, "stop")
        local = self.output("ensure")
        cached = self.output("publish", "--id", self.capture())["report.html"]
        live = self.diff_link()["url"]
        self.assertTrue(cached.startswith(BASE_URL + "/preview/"))
        self.assertTrue(live.startswith(BASE_URL + "/diff/"))
        self.assertFalse(urlsplit(live).fragment)
        self.assertNotIn(str(self.home), live)
        self.assertNotIn(issued, live)

        def git(*args):
            return subprocess.check_output(["git", "-C", str(link), *args], env=self.env, timeout=10).decode().strip()

        git("add", "sample.txt")
        git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "snapshot")
        head = git("rev-parse", "HEAD")
        sibling = self.home / "other-checkout"
        git("worktree", "add", "--detach", str(sibling), head)
        (sibling / "sample.txt").write_text("outside comparison", encoding="utf-8")
        batch = {"repo": str(link), "base": "absent",
                 "pr": {"repository": "fixture/repo", "number": 1, "head": head},
                 "files": [{"id": "F1", "path": "sample.txt"}]}
        auto = self.output("diff", "--input", "-", payload=batch)[0]["url"]
        native = self.output("diff", "--local", "--input", "-", payload=dict(batch, view="worktree"))[0]["url"]
        self.assertTrue(native.startswith(loopback_origin(port) + "/diff?"))
        native_html = urlsplit(native)
        self.assertEqual(self.request(port, "/diff/html?" + native_html.query)[0], 200)
        snapshot = self.output("diff", "--input", "-", payload=dict(batch, view="snapshot"))[0]["url"]
        outside_review = self.cli("diff", "--input", "-", payload=dict(batch, repo=str(sibling)))
        self.assertEqual(outside_review.returncode, 1)
        self.assertIn("outside local_web.preview_roots", outside_review.stderr)
        raw_preview = self.output("preview-file", str(link / "sample.txt"))["url"]
        outside = self.home / "outside.txt"
        outside.write_text("confidential fixture", encoding="utf-8")
        forbidden = self.cli("preview-file", str(outside))
        self.assertEqual(forbidden.returncode, 1)
        self.assertIn("outside local_web.preview_roots", forbidden.stderr)
        self.assertNotIn("confidential fixture", forbidden.stderr)
        (link / "outside-link.txt").symlink_to(outside)
        self.assertEqual(self.cli("preview-file", str(link / "outside-link.txt")).returncode, 1)
        os.link(outside, link / "outside-hardlink.txt")
        self.assertEqual(self.cli("preview-file", str(link / "outside-hardlink.txt")).returncode, 1)
        (link / "sample.txt").write_text("later working copy\n", encoding="utf-8")

        class TestProxy(BaseHTTPRequestHandler):
            def handle_request(self):
                if self.headers.get("X-Fixture-Login") != owner:
                    self.send_error(401)
                    return
                if not self.path.startswith("/smartkit/"):
                    self.send_error(404)
                    return
                # The test ingress authenticates before setting trusted values and does not pass client lookalikes.
                headers = {"Host": "preview.example.invalid", "X-SmartKit-Proxy": issued}
                if self.headers.get("Origin") is not None:
                    headers["Origin"] = self.headers["Origin"]
                with closing(HTTPConnection(HOST, port, timeout=6)) as backend:
                    backend.request(self.command, self.path[len("/smartkit"):], headers=headers)
                    with backend.getresponse() as response:
                        status, content = response.status, response.read()
                        self.send_response(status)
                        for name in ("Content-Type", "Content-Length", "Content-Security-Policy",
                                     "Cache-Control", "Referrer-Policy", "X-Frame-Options"):
                            if response.getheader(name):
                                self.send_header(name, response.getheader(name))
                        self.end_headers()
                        self.wfile.write(content)

            do_GET = handle_request
            do_POST = handle_request

            def log_message(self, *args):
                pass

        proxy = ThreadingHTTPServer((HOST, 0), TestProxy)
        thread = Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(proxy.server_close)
        self.addCleanup(proxy.shutdown)
        signed_in = {"X-Fixture-Login": owner}

        def open_link(url, headers=None):
            return self.request(proxy.server_port, urlsplit(url).path, headers=headers)

        for url in (cached, raw_preview, live, auto, snapshot):
            self.assertEqual(open_link(url)[0], 401)
            self.assertEqual(open_link(url, {"X-Fixture-Login": "other", "X-SmartKit-Proxy": issued})[0], 401)
            self.assertEqual(open_link(url, signed_in)[0], 200)
            path = urlsplit(url).path[len("/smartkit"):]
            self.assertEqual(self.request(port, path, headers={"Host": "preview.example.invalid", "X-Forwarded-User": owner})[0], 403)
        with closing(HTTPConnection(HOST, proxy.server_port, timeout=3)) as browser:
            browser.request("GET", urlsplit(cached).path, headers=signed_in)
            with browser.getresponse() as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b"Captured preview", response.read())
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                self.assertEqual(response.getheader("X-Frame-Options"), "DENY")
                self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
                csp = response.getheader("Content-Security-Policy")
                self.assertIn("sandbox allow-scripts", csp)
                self.assertIn("connect-src 'none'", csp)
                self.assertNotIn("allow-same-origin", csp)
        self.assertEqual(open_link(raw_preview, signed_in), (200, b"local edit\n"))
        self.assertEqual(open_link(live[:-1] + ("0" if live[-1] != "0" else "1"), signed_in)[0], 404)
        raw_cache = self.home / "cache/smartkit/local-web/artifacts" / urlsplit(raw_preview).path.split("/")[-2] / "files/sample.txt"
        raw_cache.write_text("changed capture", encoding="utf-8")
        self.assertEqual(open_link(raw_preview, signed_in)[0], 409)
        raw_cache.unlink()
        raw_cache.symlink_to(outside)
        self.assertEqual(open_link(raw_preview, signed_in)[0], 409)
        self.assertIn(b"later&nbsp;working&nbsp;copy", open_link(live, signed_in)[1])
        self.assertIn(b"later&nbsp;working&nbsp;copy", open_link(auto, signed_in)[1])
        self.assertNotIn(b"outside&nbsp;comparison", open_link(auto, signed_in)[1])
        self.assertIn(b"local&nbsp;edit", open_link(snapshot, signed_in)[1])
        self.assertNotIn(b"later&nbsp;working&nbsp;copy", open_link(snapshot, signed_in)[1])
        self.assertEqual(open_link(cached.replace("report.html", "private.txt"), signed_in)[0], 404)
        self.assertEqual(open_link(cached, dict(signed_in, Origin="https://wrong.invalid"))[0], 403)
        self.assertEqual(open_link(BASE_URL + "/api/service/health", signed_in)[0], 403)
        status, body = open_link(BASE_URL + "/setup/", signed_in)
        self.assertEqual(status, 200)
        self.assertIn(b'href="/smartkit/readiness/', body)
        self.assertNotIn(b"?key=", body)
        self.assertEqual(self.request(port, urlsplit(local["apps"]["setup"]).path)[0], 403)
        with closing(HTTPConnection(HOST, proxy.server_port, timeout=3)) as browser:
            browser.request("POST", "/smartkit/api/diff/open", headers=dict(signed_in, Origin="https://preview.example.invalid"))
            self.assertEqual(browser.getresponse().status, 403)

        config_content = self.config_path.read_text(encoding="utf-8")
        self.config_path.write_text(config_content.replace(f'preview_roots = [{json.dumps(str(link))}]',
                                                          'preview_roots = []'), encoding="utf-8")
        self.assertEqual(open_link(live, signed_in)[0], 409)
        self.assertEqual(open_link(snapshot, signed_in)[0], 200)
        self.config_path.write_text(config_content, encoding="utf-8")

        hidden = self.home / "hidden.txt"
        hidden.write_text("must never be rendered", encoding="utf-8")
        (link / "sample.txt").unlink()
        (link / "sample.txt").symlink_to(hidden)
        code, data = open_link(live, signed_in)
        self.assertEqual(code, 409)
        self.assertNotIn(b"must never be rendered", data)
        link.rename(self.home / "old-repo")
        link.mkdir()
        (link / "sample.txt").write_text("replacement", encoding="utf-8")
        self.assertEqual(open_link(live, signed_in)[0], 409)
        self.assertEqual(open_link(snapshot, signed_in)[0], 200)
        token.write_text("2" * 64, encoding="ascii")
        self.assertEqual(open_link(cached, signed_in)[0], 403)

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
