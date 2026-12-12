from __future__ import annotations

from contextlib import closing
from dataclasses import replace
import html
from http.client import HTTPConnection
from http.cookiejar import CookieJar, MozillaCookieJar
import json
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request, build_opener

from test_local_web_config_cli import ENTRY, disposable_socket

DEPLOY = ENTRY.parent / "deploy"
sys.path.insert(0, str(ENTRY.parents[1]))
from local_web import config, owner_login


class OwnerSessionTests(unittest.TestCase):
    def test_expiry_and_rate_limit(self):
        sessions = owner_login.Sessions()
        settings = config.LocalWebConfig(Path("/fixture/config.toml"), 47821, "http://127.0.0.1:47821",
                                         "https://example.invalid", proxy_token=b"fixture",
                                         owner_login_socket=Path("/fixture/verify.sock"))
        with patch.object(owner_login.time, "monotonic", return_value=1000) as clock:
            with patch.object(owner_login, "verify_password", return_value=True):
                token = sessions.sign_in(settings, "fixture", "")
            self.assertTrue(sessions.valid(token, settings))
            for _ in range(owner_login.MAX_ATTEMPTS):
                self.assertTrue(sessions.reserve_attempt())
            self.assertFalse(sessions.reserve_attempt())
            clock.return_value += owner_login.ATTEMPT_WINDOW
            self.assertTrue(sessions.reserve_attempt())
            clock.return_value += owner_login.SESSION_AGE
            self.assertFalse(sessions.valid(token, settings))

    def test_password_replaced_during_verification_does_not_issue_a_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            auth = root / "htpasswd"
            auth.write_text("old")
            settings = config.LocalWebConfig(root / "config.toml", 47821, "http://127.0.0.1:47821",
                                             "https://example.invalid", proxy_token=b"fixture",
                                             owner_login_socket=root / "verify.sock",
                                             owner_session_password_file=auth)
            sessions = owner_login.Sessions()
            with patch.object(owner_login.storage, "prepare_state", return_value=root):
                with patch.object(owner_login, "verify_password", return_value=True):
                    token = sessions.sign_in(settings, "fixture", "")
                self.assertTrue(owner_login.Sessions().valid(token, settings))
                self.assertFalse(sessions.valid(token, replace(settings, proxy_token=b"changed")))
                self.assertFalse(sessions.valid(token, replace(settings, base_url="https://other.invalid")))
                with patch.object(owner_login, "verify_password", side_effect=lambda *_: auth.write_text("rotated")):
                    with self.assertRaises(OSError):
                        sessions.sign_in(settings, "fixture", "")
                self.assertFalse(sessions.valid(token, settings))
                auth.unlink()
                with self.assertRaises(FileNotFoundError):
                    sessions.valid(token, settings)

    def test_navigation_is_same_origin_and_preserves_query_and_fragment(self):
        settings = config.LocalWebConfig(Path("fixture.toml"), 47821, "http://127.0.0.1:47821", "https://example.invalid")
        self.assertEqual(owner_login.destination("/smartkit/diff/fixture?mode=full#L7", settings),
                         "/smartkit/diff/fixture?mode=full#L7")
        for asset in ("/preview/artifact-id/assets/login", "/smartkit/preview/artifact-id/logout"):
            self.assertEqual(owner_login.destination(asset, settings), asset)
        for target in ("//outside.invalid/a", "/\\outside.invalid/a", "/%2foutside.invalid",
                       "/a/%0aLocation:", "http://outside.invalid", "/login", "/smartkit/logout?x=1"):
            with self.subTest(target=target):
                self.assertEqual(owner_login.destination(target, settings), "/setup/")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@unittest.skipUnless(sys.platform.startswith("linux") and all(shutil.which(app) for app in ("nginx", "openssl", "node")),
                     "TLS browser-equivalent check uses Linux Nginx, OpenSSL and Node")
class OwnerLoginIngressTests(unittest.TestCase):
    """Exercise the checked-in HTTPS ingress and the real Nginx password verifier."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="sk-login-")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / "config"),
                        XDG_CACHE_HOME=str(self.home / "cache"), XDG_STATE_HOME=str(self.home / "state"))
        with disposable_socket() as web:
            self.backend = web.getsockname()[1]
            with disposable_socket() as tls:
                self.port = tls.getsockname()[1]
        self.origin = f"https://localhost:{self.port}"
        self.token = "a" * 64
        self.password = "fixture-password+with-unicode-口令"
        self.repo = self.home / "repo"
        self.repo.mkdir()
        self.verifier = self.home / "verify.sock"
        self.config_path = self.home / "config/smartkit/config.toml"
        self.config_path.parent.mkdir(parents=True)
        (self.home / "token").write_text(self.token, encoding="ascii")
        (self.home / "token").chmod(0o600)

    def run_command(self, *args, input=None):
        result = subprocess.run(args, input=input, cwd=self.home, env=self.env,
                                capture_output=True, text=True, encoding="utf-8", timeout=30)
        detail = result.stderr if args[0] == sys.executable else ""
        self.assertEqual(result.returncode, 0, f"{Path(args[0]).name} {args[1]} exited {result.returncode}: {detail}")
        return result.stdout

    def cli(self, *args, payload=None):
        return json.loads(self.run_command(sys.executable, "-B", str(ENTRY), *args,
                                           input=json.dumps(payload) if payload is not None else ""))

    def settings(self, *, session: bool):
        base_url = self.origin if session else self.origin + "/smartkit"
        settings = f'[local_web]\nport = {self.backend}\nbase_url = "{base_url}"\n'
        settings += f'proxy_token_file = "{self.home / "token"}"\npreview_roots = ["{self.repo}"]\n'
        if session:
            settings += f'owner_login_socket = "{self.verifier}"\n'
        self.config_path.write_text(settings, encoding="utf-8")

    def nginx(self):
        certificate = self.home / "tls.pem"
        key = self.home / "tls.key"
        self.run_command("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                         "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                         "-keyout", str(key), "-out", str(certificate))
        hash_value = self.run_command("openssl", "passwd", "-6", "-stdin", input=self.password + "\n").strip()
        auth = self.home / "htpasswd"
        auth.write_text("smartkit:" + hash_value + "\n", encoding="ascii")
        include = self.home / "proxy-token.conf"
        include.write_text(f'proxy_set_header X-SmartKit-Session-Proxy "{self.token}";\n', encoding="ascii")
        ingress = (DEPLOY / "smartkit-owner-session.nginx.conf").read_text(encoding="utf-8")
        ingress = (ingress.replace("smartkit.example.org", f"localhost:{self.port}")
                   .replace("127.0.0.1:47821", f"127.0.0.1:{self.backend}")
                   .replace("/etc/nginx/private/smartkit-owner-session-token.conf", str(include)))
        verifier = (DEPLOY / "smartkit-password-verifier.nginx.conf").read_text(encoding="utf-8")
        verifier = (verifier.replace("/run/smartkit-owner-verify/verify.sock", str(self.verifier))
                    .replace("/etc/nginx/private/smartkit-owner.htpasswd", str(auth))
                    .replace("/opt/smartkit/runtime/local_web/deploy", str(DEPLOY)))
        temp = "\n".join(f"{name}_temp_path {self.home / name};"
                         for name in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
        username = "user root root;" if os.geteuid() == 0 else ""
        config_path = self.home / "nginx.conf"
        config_path.write_text(f"""{username}
daemon off;
master_process off;
pid {self.home / 'nginx.pid'};
error_log {self.home / 'error.log'};
events {{}}
http {{
    server {{
        listen 127.0.0.1:{self.port} ssl;
        ssl_certificate {certificate};
        ssl_certificate_key {key};
{ingress}
    }}
{temp}
{verifier}
}}
""", encoding="utf-8")
        worker = subprocess.Popen(["nginx", "-p", str(self.home), "-c", str(config_path)],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def cleanup():
            if worker.poll() is None:
                worker.terminate()
            worker.wait(timeout=8)

        self.addCleanup(cleanup)
        self.tls = ssl.create_default_context(cafile=str(certificate))
        for _ in range(45):
            if worker.poll() is not None:
                self.fail("Nginx fixture failed to start")
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=1):
                    return
            except ConnectionRefusedError:
                time.sleep(.05)
        self.fail("Nginx fixture did not listen")

    def browser(self, jar=None):
        return build_opener(ProxyHandler({}), HTTPSHandler(context=self.tls), _NoRedirect(),
                            HTTPCookieProcessor(jar if jar is not None else CookieJar()))

    def web(self, browser, target, *, form=None, origin=True, headers=None):
        if target.startswith("/") and not target.startswith("//"):
            target = self.origin + target
        values = dict(headers or {})
        data = None
        if form is not None:
            data = urlencode(form).encode("ascii")
            values["Content-Type"] = "application/x-www-form-urlencoded"
            if origin:
                values["Origin"] = self.origin
        try:
            result = browser.open(Request(target, headers=values, data=data), timeout=7)
        except HTTPError as error:
            result = error
        with result:
            return result.code, result.headers, result.read()

    def fixture_links(self, *, session):
        manifest = self.home / "manifest.json"
        manifest.write_text(json.dumps({"files": {"report.html": str(self.repo / "review.txt"),
                                                  "assets/mark.svg": str(self.home / "mark.svg"),
                                                  "private.txt": str(self.repo / "review.txt")},
                                        "public": ["report.html", "assets/mark.svg"]}), encoding="utf-8")
        artifact = self.cli("create", "--input", str(manifest))["id"]
        urls = self.cli("publish", "--id", artifact)
        head = self.run_command("git", "-C", str(self.repo), "rev-parse", "HEAD").strip()
        batch = {"repo": str(self.repo), "base": "absent", "files": [{"id": "F1", "path": "review.txt"}]}
        live = self.cli("diff", "--input", "-", payload=batch)[0]["url"]
        fixed = self.cli("diff", "--input", "-", payload=dict(batch, view="snapshot",
                         pr={"repository": "fixture/repo", "number": 1, "head": head}))[0]["url"]
        expected = self.origin + ("/" if session else "/smartkit/")
        for url in (urls["report.html"], urls["assets/mark.svg"], live, fixed):
            self.assertTrue(url.startswith(expected))
        return urls, live, fixed

    def test_remember_browser_across_restart_until_logout_or_password_change(self):
        self.settings(session=True)
        auth = self.home / "htpasswd"
        with self.config_path.open("a", encoding="utf-8") as stream:
            stream.write(f'owner_session_password_file = "{auth}"\n')
        self.nginx()
        self.addCleanup(self.cli, "stop")
        self.cli("ensure")
        profile = str(self.home / "fixture-cookies.txt")
        jar = MozillaCookieJar(profile)
        browser = self.browser(jar)
        form = {"next": "/setup/", "password": self.password}
        code, headers, _ = self.web(browser, "/login", form=form)
        self.assertEqual(code, 303)
        cookie = headers["Set-Cookie"]
        self.assertIn("Max-Age=34560000", cookie)
        state = self.home / "state/smartkit/local-web/owner-sessions.json"
        self.assertEqual(state.stat().st_mode & 0o777, 0o600)
        for secret in (cookie.split(";", 1)[0].split("=", 1)[1], self.token, self.password):
            self.assertNotIn(secret, state.read_text())
        jar.save()
        self.cli("stop")
        self.cli("ensure")
        restored = MozillaCookieJar(profile)
        restored.load()
        browser = self.browser(restored)
        code, headers, _ = self.web(browser, "/smartkit/setup/", headers={"Sec-Fetch-Dest": "document"})
        self.assertEqual(code, 200)
        self.assertEqual(headers["Set-Cookie"], cookie)
        code, headers, _ = self.web(browser, "/api/readiness/", headers={"Sec-Fetch-Dest": "empty"})
        self.assertEqual(code, 200)
        self.assertIsNone(headers.get("Set-Cookie"))
        self.assertEqual(self.web(self.browser(), "/")[0], 401)
        second = self.browser()
        self.assertEqual(self.web(second, "/login", form=form)[0], 303)
        self.assertEqual(self.web(browser, "/logout", form={})[0], 303)
        self.cli("stop")
        self.cli("ensure")
        self.assertEqual(self.web(self.browser(), "/", headers={"Cookie": cookie.split(";")[0]})[0], 401)
        self.assertEqual(self.web(second, "/")[0], 200)
        form["password"] = "new fixture password"
        updated = self.run_command("openssl", "passwd", "-6", "-stdin", input=form["password"] + "\n")
        replacement = self.home / "new-htpasswd"
        replacement.write_text("smartkit:" + updated, encoding="ascii")
        replacement.replace(auth)
        self.assertEqual(self.web(second, "/")[0], 401)
        self.assertEqual(self.web(second, "/login", form=form)[0], 303)
        self.assertEqual(self.web(second, "/")[0], 200)
        state.write_text("invalid", encoding="ascii")
        self.assertEqual(self.web(second, "/")[0], 503)
        self.assertEqual(self.web(second, "/logout", form={})[0], 503)
        self.assertEqual(self.web(second, "/login", form=form)[0], 503)
        self.assertEqual(state.read_text(), "invalid")

    def test_password_login_reuses_session_for_root_legacy_diff_and_assets(self):
        self.run_command("git", "init", str(self.repo))
        (self.repo / "review.txt").write_text("committed fixture\n", encoding="utf-8")
        (self.home / "mark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
        self.run_command("git", "-C", str(self.repo), "add", "review.txt")
        self.run_command("git", "-C", str(self.repo), "-c", "user.name=fixture", "-c",
                         "user.email=fixture@example.invalid", "commit", "-m", "fixture")
        self.settings(session=False)
        self.addCleanup(self.cli, "stop")
        self.cli("ensure")
        old, old_live, old_fixed = self.fixture_links(session=False)
        self.settings(session=True)
        new, new_live, new_fixed = self.fixture_links(session=True)
        (self.repo / "review.txt").write_text("later working file\n", encoding="utf-8")
        self.nginx()
        browser = self.browser()
        code, headers, body = self.web(browser, old_live + "#L7")
        self.assertEqual(code, 401)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIsNone(headers.get("WWW-Authenticate"))
        self.assertIn(b'name="password"', body)
        self.assertNotIn(b'name="username"', body)
        decoded = body.decode()
        target = html.unescape(re.search(r'id="return-to" name="next" value="([^"]+)"', decoded)[1])
        script = re.search(r"<script>(.*?)</script>", decoded, re.S)[1]
        # Execute the shipped fragment-preservation script against the browser-facing document values.
        emulate = '''
const field = { value: process.argv[1] };
global.document = { getElementById: id => id === "return-to" ? field : null };
global.location = { hash: "#L7" };
''' + script + '\nconsole.log(field.value);'
        target = self.run_command("node", "-e", emulate, target).rstrip("\n")
        self.assertEqual(target, urlsplit(old_live).path + "#L7")
        code, headers, _ = self.web(browser, "/login", form={"next": target, "password": "invalid"})
        self.assertEqual(code, 401)
        self.assertIsNone(headers.get("Set-Cookie"))
        long_target = "/setup/?fixture=" + "x" * (owner_login.MAX_TARGET - len("/setup/?fixture="))
        self.assertEqual(self.web(browser, "/login", form={"next": long_target, "password": "invalid"})[0], 401)
        self.assertEqual(self.web(browser, "/login", form={"next": target, "password": self.password},
                                  origin=False)[0], 403)
        self.assertEqual(self.web(browser, "/login", form={"next": target, "password": self.password},
                                  headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        code, headers, _ = self.web(browser, "/login", form={"next": target, "password": self.password})
        self.assertEqual((code, headers["Location"]), (303, target))
        for value in ("__Host-smartkit-session=", "Path=/", "Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(value, headers["Set-Cookie"])
        self.assertIn("Max-Age=28800", headers["Set-Cookie"])
        stale_cookie = headers["Set-Cookie"].split(";", 1)[0]
        for status_path in ("/", "/setup/", "/smartkit/setup/", "/api/readiness/"):
            self.assertEqual(self.web(browser, status_path)[0], 200)
        self.assertIn(b'href="/logout"', self.web(browser, "/setup/")[2])
        for url in (old["report.html"], new["report.html"]):
            status, head, body = self.web(browser, url + "?still=present")
            self.assertEqual(status, 200)
            self.assertIn("sandbox allow-scripts", head["Content-Security-Policy"])
            self.assertIn(b"committed fixture", body)
        for url in (old["assets/mark.svg"], new["assets/mark.svg"]):
            code, asset_headers, _ = self.web(browser, url)
            self.assertEqual(code, 200)
            self.assertIn("image/svg+xml", asset_headers["Content-Type"])
            self.assertEqual(self.web(self.browser(), url, headers={"Sec-Fetch-Dest": "image"})[0], 401)
        for url in (old_live, new_live):
            self.assertIn(b"later&nbsp;working&nbsp;file", self.web(browser, url)[2])
        for url in (old_fixed, new_fixed):
            self.assertIn(b"committed&nbsp;fixture", self.web(browser, url)[2])
        self.assertEqual(self.web(browser, "/api/service/health")[0], 403)
        self.assertEqual(self.web(browser, "/api/diff/open", form={})[0], 403)
        self.assertEqual(self.web(browser, "/logout")[0], 200)
        self.assertEqual(self.web(browser, "/setup/")[0], 200)
        self.assertEqual(self.web(browser, "/logout", form={}, origin=False)[0], 403)
        self.assertEqual(self.web(browser, "/logout", form={})[0], 303)
        self.assertEqual(self.web(browser, new_live)[0], 401)
        self.assertEqual(self.web(self.browser(), new_live, headers={"Cookie": stale_cookie})[0], 401)
        self.assertEqual(self.web(self.browser(), new_live,
                                  headers={"X-SmartKit-Proxy": self.token, "X-SmartKit-Session-Proxy": self.token})[0], 401)

        for _ in range(owner_login.MAX_ATTEMPTS - 3):
            self.assertEqual(self.web(browser, "/login", form={"next": target, "password": "invalid"})[0], 401)
        throttled, stuck_headers, _ = self.web(browser, "/login", form={"next": target, "password": self.password})
        self.assertEqual(throttled, 429)
        self.assertEqual(stuck_headers["Retry-After"], str(owner_login.ATTEMPT_WINDOW))

        with closing(HTTPConnection("127.0.0.1", self.backend, timeout=5)) as loopback:
            loopback.request("GET", urlsplit(new["report.html"]).path)
            with loopback.getresponse() as result:
                self.assertEqual(result.status, 200)

        self.settings(session=False)
        self.assertEqual(self.web(self.browser(), "/setup/")[0], 403)
