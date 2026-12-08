"""Exercise issuing and viewing a share against a real loopback SmartKit diff."""

from __future__ import annotations

import asyncio
import json
from contextlib import closing
from dataclasses import replace
from http.client import HTTPConnection
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from typing import Dict, Optional, Sequence, Tuple
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit


RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
sys.path.insert(0, str(RUNTIME))
from local_web import HOST, config, http_server, shared_diff
from local_web.apps.comparisons import Target


PUBLIC_ORIGIN = "https://example.org"
LOCAL_KEY = "f" * 64


@unittest.skipUnless(sys.platform.startswith("linux"), "Live diff sharing is supported on Linux")
class SharedDiffTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="smartkit-share-test-")
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        worktrees = directory / "worktrees"
        worktrees.mkdir()
        checkout = worktrees / "private repo"
        checkout.mkdir()
        identity = checkout.stat()
        self.repo = worktrees / f"{identity.st_dev}-{identity.st_ino}"
        checkout.rename(self.repo)
        shares = directory / "shares"
        shares.mkdir(mode=0o700)
        self.file = self.repo / "sample.py"
        self.upstream_requests = []
        upstream_requests = self.upstream_requests

        class ObservedHandler(http_server.WebHandler):
            def parse_request(self) -> bool:
                accepted = super().parse_request()
                if accepted:
                    upstream_requests.append((self.command, self.path, dict(self.headers.items())))
                return accepted

        self.server = http_server.WebServer((HOST, 0), ObservedHandler)
        self.server.web_state = {"key": LOCAL_KEY, "mode": "applications"}
        self.addCleanup(self.server.server_close)
        environment = patch.dict(os.environ, {
            "HOME": str(directory),
            "USERPROFILE": str(directory),
            "XDG_CONFIG_HOME": str(directory / "config"),
            "LOCALAPPDATA": str(directory / "local"),
            "SMARTKIT_DIFF_SHARES": str(shares),
            "SMARTKIT_DIFF_LOCAL_PORT": str(self.server.server_port),
            "SMARTKIT_DIFF_WORKTREES": str(worktrees),
            "PYTHONPATH": str(RUNTIME),
        })
        environment.start()
        self.addCleanup(environment.stop)

        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(self.server.shutdown)
        self.git("init", "--quiet")
        baseline = self.git("hash-object", "-w", "--stdin", input=b"original baseline\n")
        self.file.write_bytes(b"first revision\n")
        self.target = Target(self.repo, self.file.name, "blob:" + baseline.decode().strip())
        self.local_origin = f"http://{HOST}:{self.server.server_port}"

    def git(self, *arguments: str, input: Optional[bytes] = None) -> bytes:
        return subprocess.run(["git", *arguments], cwd=self.repo, input=input, capture_output=True,
                              check=True, timeout=5).stdout

    def commit_current_files(self) -> str:
        self.git("add", "--", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                 "commit", "--quiet", "-m", "Test checkout state")
        return self.git("rev-parse", "HEAD").decode().strip()

    def local_html(self, target: Target) -> bytes:
        with closing(HTTPConnection(HOST, self.server.server_port, timeout=3)) as connection:
            connection.request("GET", "/diff/html?" + target.query())
            with connection.getresponse() as response:
                self.assertEqual(response.status, 200)
                return response.read()

    def issue(self, url: str, *, base_url: Optional[str] = PUBLIC_ORIGIN) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-B", "-m", "local_web.shared_diff", "--url", url]
        if base_url is not None:
            command.extend(["--base-url", base_url])
        return subprocess.run(command, capture_output=True, text=True, timeout=10)

    def issued_path(self) -> str:
        result = self.issue(self.target.url(origin=self.local_origin))
        self.assertEqual(result.returncode, 0, result.stderr)
        url = result.stdout.strip()
        self.assertRegex(url, r"\Ahttps://example\.org/diff/[A-Za-z0-9_-]{43}\Z")
        self.assertEqual(result.stderr, "")
        return urlsplit(url).path

    def request(self, target: str, *, method: str = "GET",
                headers: Sequence[Tuple[bytes, bytes]] = ()) -> Tuple[int, Dict[bytes, bytes], bytes]:
        parsed = urlsplit(PUBLIC_ORIGIN + target)
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": method, "scheme": "https", "path": unquote(parsed.path),
            "raw_path": parsed.path.encode("ascii"), "root_path": "", "query_string": parsed.query.encode("ascii"),
            "headers": [(b"host", b"example.org"), *headers],
            "client": ("192.0.2.10", 12345), "server": ("example.org", 443),
        }
        events = []

        async def receive() -> dict:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(event: dict) -> None:
            events.append(event)

        asyncio.run(shared_diff.app(scope, receive, send))
        start, *body = events
        self.assertEqual(start["type"], "http.response.start")
        self.assertTrue(body)
        self.assertTrue(all(event["type"] == "http.response.body" for event in body))
        return start["status"], dict(start["headers"]), b"".join(event.get("body", b"") for event in body)

    def test_review_entry_routes_only_equivalent_live_or_fixed_content_to_github(self):
        from local_web.apps import diff
        self.file.write_bytes(b"old content")
        before = self.commit_current_files()
        self.file.write_bytes(b"published content")
        head = self.commit_current_files()
        base = self.git("rev-parse", before + ":sample.py").decode().strip()
        live = replace(self.target, base="blob:" + base, base_commit=before, head=head,
                       github="https://github.com/o/r/pull/1/files", view="worktree", published=True)
        settings = replace(config.load(), base_url=PUBLIC_ORIGIN + "/smartkit", port=self.server.server_port)
        def issue(target):
            link = shared_diff.issue_review(target, (target,), settings, LOCAL_KEY)
            token = urlsplit(link).fragment
            status, headers, data = self.request("/diff/"+token+"/issuer")
            self.assertEqual(status, 200)
            self.assertEqual(headers[b"content-type"], b"application/json")
            self.assertEqual(json.loads(data), {"port":settings.port, "proof":shared_diff.review_links.owner_signature(
                LOCAL_KEY, shared_diff.review_links.grant_digest(token))})
            self.assertEqual(urlsplit(link).path, "/smartkit/diff")
            self.assertEqual(urlsplit(link).query, "")
            return "/diff/" + token
        snapshot = replace(live, view="snapshot", published=False)
        fixed = issue(snapshot)
        current = issue(live)
        self.file.write_bytes(b"dirty at issuance")
        initially_dirty = issue(replace(live, published=False))
        self.assertEqual(self.request(initially_dirty + "/open")[0], 200)
        self.file.write_bytes(b"published content")
        expected = diff.published_destination(snapshot.fields()).encode()
        for path in (fixed, current, initially_dirty):
            code, headers, _ = self.request(path + "/open")
            self.assertEqual((code, headers.get(b"location")), (303, expected))
        self.file.write_bytes(b"unpublished edit")
        for path, content in ((fixed, b"published&nbsp;content"), (current, b"unpublished&nbsp;edit")):
            self.assertIn(content, self.request(path)[2])
        self.assertEqual(self.request(fixed+"/open")[0], 303)
        code, headers, body = self.request(current+"/open")
        self.assertEqual(code, 200)
        self.assertNotIn(b"location", headers)
        self.assertIn(b"unpublished&nbsp;edit", body)
        self.assertIn(b"@container", body)
        # Only the inert dispatcher is public. A raw local comparison query grants no file access.
        code, headers, landing = self.request("/diff?" + self.target.query(), headers=((b"sec-fetch-user",b"?1"),))
        self.assertEqual(code, 200)
        self.assertIn(b"const automatic=true", landing)
        self.assertNotIn(b"unpublished", landing)
        self.assertNotIn(b"/api/diff/open", landing)

    def test_issued_share_rereads_live_diff_without_editor_controls_or_credentials(self) -> None:
        path = self.issued_path()
        (method, upstream_path, upstream_headers), = self.upstream_requests
        self.assertEqual(method, "GET")
        self.assertEqual(upstream_path, "/diff/html?" + self.target.query())
        self.assertTrue({"authorization", "cookie", "origin", "sec-fetch-user"}.isdisjoint(
            name.lower() for name in upstream_headers))
        self.upstream_requests.clear()
        status, headers, body = self.request(path, headers=(
            (b"authorization", b"Bearer " + LOCAL_KEY.encode("ascii")),
            (b"cookie", b"session=private-cookie"),
            (b"origin", b"https://example.org"),
            (b"sec-fetch-user", b"?1"),
        ))
        self.assertEqual(status, 200)
        self.assertIn(b"text/html", headers[b"content-type"])
        self.assertEqual(headers[b"cache-control"], b"no-store")
        self.assertEqual(headers[b"referrer-policy"], b"no-referrer")
        self.assertNotIn(b"location", headers)
        self.assertNotIn(b"set-cookie", headers)
        self.assertIn(b"original&nbsp;baseline", body)
        self.assertIn(b"first&nbsp;revision", body)
        for private in (b"/api/diff/open", b"<script", b"vscode://", LOCAL_KEY.encode("ascii"), b"private-cookie"):
            self.assertNotIn(private, body)

        self.file.write_bytes(b"second revision\n")
        status, _, latest = self.request(path)
        self.assertEqual(status, 200)
        self.assertIn(b"second&nbsp;revision", latest)
        self.assertNotIn(b"first&nbsp;revision", latest)
        status, headers, body = self.request(path, method="HEAD")
        self.assertEqual(status, 200)
        self.assertGreater(int(headers[b"content-length"]), 0)
        self.assertEqual(body, b"")
        self.assertEqual(self.upstream_requests, [])

    def test_issuer_uses_user_base_url_and_port_when_no_overrides_are_supplied(self) -> None:
        local_url = self.target.url(html_only=True, origin=self.local_origin)
        unconfigured = self.issue(local_url, base_url=None)
        self.assertNotEqual(unconfigured.returncode, 0)
        self.assertEqual(unconfigured.stdout, "")
        self.assertEqual(self.upstream_requests, [])

        path = config.load().path
        path.parent.mkdir(parents=True)
        path.write_text(f'[local_web]\nbase_url = "{PUBLIC_ORIGIN}/smartkit"\nport = {self.server.server_port}\n', encoding="utf-8")
        with patch.dict(os.environ):
            del os.environ["SMARTKIT_DIFF_LOCAL_PORT"]
            configured = self.issue(local_url, base_url=None)
        self.assertEqual(configured.returncode, 0, configured.stderr)
        self.assertRegex(configured.stdout.strip(), r"\Ahttps://example\.org/smartkit/diff/[A-Za-z0-9_-]{43}\Z")
        self.assertEqual(self.request(urlsplit(configured.stdout.strip()).path[len("/smartkit"):])[0], 200)

    def test_share_omits_checkout_status_revision_and_git_diagnostics(self) -> None:
        path = self.issued_path()
        diagnostic = "当前版本状态不可用".encode()
        self.assertIn(diagnostic, self.local_html(self.target))
        status, _, shared = self.request(path)
        self.assertEqual(status, 200)
        self.assertNotIn(diagnostic, shared)
        self.assertNotIn(b"Git comparison unavailable", shared)

        unrelated = self.repo / "unrelated.txt"
        unrelated.write_bytes(b"other file\n")
        revision = self.commit_current_files().encode("ascii")
        clean, dirty = "工作区干净".encode(), "存在未提交修改".encode()
        local = self.local_html(self.target)
        self.assertIn(clean, local)
        self.assertIn(revision, local)
        status, _, shared = self.request(path)
        self.assertEqual(status, 200)
        self.assertNotIn(clean, shared)
        self.assertNotIn(revision, shared)

        unrelated.write_bytes(b"unrelated private edit\n")
        self.assertEqual(self.git("status", "--porcelain"), b" M unrelated.txt\n")
        self.assertIn(dirty, self.local_html(self.target))
        status, _, shared = self.request(path)
        self.assertEqual(status, 200)
        self.assertIn(b"first&nbsp;revision", shared)
        self.assertNotIn(dirty, shared)
        self.assertNotIn(revision, shared)
        self.assertNotIn(b"unrelated", shared)

    def test_issuer_refuses_a_valid_fixed_snapshot(self) -> None:
        snapshot = replace(self.target, head=self.commit_current_files(), view="snapshot",
                           github="https://github.com/example/repo/pull/1/files")
        self.file.write_bytes(b"worktree-only edit\n")
        local = self.local_html(snapshot)
        self.assertIn("固定 PR 快照".encode(), local)
        self.assertIn(b"first&nbsp;revision", local)
        self.assertNotIn(b"worktree-only", local)

        self.upstream_requests.clear()
        result = self.issue(snapshot.url(html_only=True, origin=self.local_origin))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.upstream_requests, [])

    def test_share_preserves_wrapped_escaped_and_newline_only_diffs_for_a_renamed_file(self) -> None:
        renamed = self.file.with_name("renamed & old.py")
        self.file.rename(renamed)
        target = replace(self.target, path=renamed.name)
        renamed.write_bytes(b"<script>" + b"x" * 220 + b"end-marker</script>\n")
        result = self.issue(target.url(origin=self.local_origin))
        self.assertEqual(result.returncode, 0, result.stderr)
        path = urlsplit(result.stdout.strip()).path
        status, _, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertIn(b"renamed &amp; old.py", body)
        self.assertIn(b"&lt;script&gt;", body)
        self.assertIn(b"end-marker", body)
        self.assertNotIn(b"<script>", body)

        renamed.write_bytes(b"original baseline\r\n")
        status, _, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertIn("仅换行符或文件末尾换行发生变化".encode(), body)

        renamed.unlink()
        status, _, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertIn("当前工作区：不存在".encode(), body)

    def test_expired_share_cannot_render_the_file_again(self) -> None:
        path = self.issued_path()
        self.assertEqual(self.request(path)[0], 200)
        self.upstream_requests.clear()

        tomorrow = time.time() + 25 * 60 * 60
        with patch.object(shared_diff, "time", wraps=time) as clock:
            clock.time.return_value = tomorrow
            status, headers, body = self.request(path)
        self.assertIn(status, range(400, 500))
        self.assertNotIn(b"location", headers)
        self.assertNotIn(b"first&nbsp;revision", body)
        self.assertEqual(self.upstream_requests, [])

    def test_issuer_does_not_follow_or_pass_through_a_loopback_redirect(self) -> None:
        def redirect(handler: http_server.WebHandler) -> None:
            handler.send_response(303)
            handler.send_header("Location", self.local_origin + "/preview/artifact/index.html")
            handler.send_header("Content-Length", "0")
            handler.end_headers()

        with patch.object(http_server.WebHandler, "do_GET", redirect):
            result = self.issue(self.target.url(origin=self.local_origin))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("/preview/artifact/index.html", result.stderr)
        self.assertEqual([(method, path) for method, path, _ in self.upstream_requests],
                         [("GET", "/diff/html?" + self.target.query())])

    def test_share_refuses_replaced_worktree_identity(self) -> None:
        path = self.issued_path()
        self.assertEqual(self.request(path)[0], 200)
        self.repo.rename(self.repo.with_name("old checkout"))
        self.repo.mkdir()
        self.git("init", "--quiet")
        self.git("hash-object", "-w", "--stdin", input=b"original baseline\n")
        self.file.write_bytes(b"replacement checkout\n")
        self.assertIn(b"replacement&nbsp;checkout", self.local_html(self.target))
        self.upstream_requests.clear()

        status, headers, body = self.request(path)
        self.assertIn(status, range(400, 600))
        self.assertNotIn(b"location", headers)
        self.assertNotIn(b"replacement", body)
        self.assertEqual(self.upstream_requests, [])

    def test_share_uses_the_captured_baseline_without_access_to_git_metadata(self) -> None:
        path = self.issued_path()
        self.upstream_requests.clear()
        (self.repo / ".git").rename(self.repo.parent.parent / "hidden git metadata")
        self.file.write_bytes(b"edited after issuance\n")

        status, _, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertIn(b"original&nbsp;baseline", body)
        self.assertIn(b"edited&nbsp;after&nbsp;issuance", body)
        self.assertEqual(self.upstream_requests, [])

    def test_share_refuses_an_oversized_live_file_without_partial_content(self) -> None:
        path = self.issued_path()
        self.upstream_requests.clear()
        line = b"oversized live content " + b"x" * 1000 + b"\n"
        self.file.write_bytes(line * (256 * 1024 // len(line) + 1))

        status, _, body = self.request(path)
        self.assertIn(status, range(400, 600))
        self.assertNotIn(b"oversized", body)
        self.assertNotIn(b"original", body)
        self.assertEqual(self.upstream_requests, [])

        self.file.write_bytes(b"readable again\n")
        status, _, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertIn(b"readable&nbsp;again", body)

    def test_share_rejects_other_routes_methods_queries_and_unknown_tokens(self) -> None:
        path = self.issued_path()
        self.upstream_requests.clear()
        for target, method in (
            (path, "POST"), (path, "PUT"), (path, "OPTIONS"),
            (path + "?path=other.py", "GET"), (path + "?key=" + LOCAL_KEY, "GET"),
            (path + "/extra", "GET"), (path.replace("/diff/", "/%64iff/", 1), "GET"),
            ("/diff/too-short", "GET"), ("/diff/" + "A" * 43, "GET"),
            ("/api/diff/open?" + self.target.query(), "POST"),
            ("/api/service/health?key=" + LOCAL_KEY, "GET"),
            ("/setup/", "GET"), ("/readiness/", "GET"), ("/review-owner/" + LOCAL_KEY, "GET"),
            ("/preview/artifact/index.html", "GET"),
        ):
            with self.subTest(target=target, method=method):
                status, headers, body = self.request(target, method=method)
                self.assertIn(status, range(400, 500))
                self.assertNotIn(b"location", headers)
                self.assertNotIn(LOCAL_KEY.encode("ascii"), body)
        self.assertEqual(self.upstream_requests, [])

    def test_issuer_does_not_publish_control_preview_or_authenticated_urls(self) -> None:
        for target in (
            "/api/diff/open?" + self.target.query(),
            "/api/service/health?key=" + LOCAL_KEY,
            "/preview/artifact/index.html",
            "/diff?" + self.target.query() + "&key=" + LOCAL_KEY,
        ):
            with self.subTest(target=target):
                result = self.issue(self.local_origin + target)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn(LOCAL_KEY, result.stderr)
        self.assertEqual(self.upstream_requests, [])


if __name__ == "__main__":
    unittest.main()
