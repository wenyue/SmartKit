"""Map SmartKit routes to HTTP with separate local and authenticated owner access."""
from __future__ import annotations

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import re
import os
import socket
import time
from typing import Optional
from urllib.parse import parse_qs, unquote, urlsplit

from . import HOST, SERVICE_SCHEMA, config
from . import artifacts, owner_login
from .apps import diff, diff_html, status
from .apps.comparisons import ForeignWorktree


class WebHandler(BaseHTTPRequestHandler):
    server_version = "SmartKitLocalWeb/1"
    renewed_cookie = ""

    def log_message(self, format: str, *args: object) -> None:
        # Targets contain private paths and status-page credentials.
        pass

    def respond(self, code: int, body: bytes, content_type: str = "text/plain; charset=utf-8", *, preview: bool = False, interactive: bool = False,
                diff_page: bool = False, login_form: bool = False, retry_after: Optional[int] = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin" if login_form else "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if self.renewed_cookie and 200 <= code < 300:
            self.send_header("Set-Cookie", self.renewed_cookie)
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        if preview:
            policy = "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'"
        elif interactive:
            policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'"
        elif diff_page:
            policy = f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{diff_html.SCRIPT_HASH}'"
        elif login_form:
            policy = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-"
                      + owner_login.FORM_SCRIPT_HASH + "'")
        else:
            policy = "default-src 'none'; style-src 'unsafe-inline'"
        action = "'self'" if login_form else "'none'"
        self.send_header("Content-Security-Policy",
                         policy + f"; base-uri 'none'; form-action {action}; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, code: int, value: object) -> None:
        self.respond(code, json.dumps(value, ensure_ascii=True).encode("utf-8"), "application/json; charset=utf-8")

    @property
    def origin(self) -> str:
        return config.loopback_origin(self.server.server_port)

    def allowed_host(self) -> bool:
        port = self.server.server_port
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        return (len(hosts) == 1 and hosts[0] in (f"{HOST}:{port}", urlsplit(self.origin).netloc)
                and origins in ([], [self.origin])
                and owner_login.LEGACY_PROXY_HEADER not in self.headers
                and owner_login.SESSION_PROXY_HEADER not in self.headers)

    def owner_settings(self) -> Optional[config.LocalWebConfig]:
        legacy = self.headers.get_all(owner_login.LEGACY_PROXY_HEADER, [])
        session = self.headers.get_all(owner_login.SESSION_PROXY_HEADER, [])
        supplied = legacy + session
        if len(supplied) != 1 or re.fullmatch(r"[0-9a-f]{64}", supplied[0]) is None:
            return None
        try:
            settings = config.load()
        except (OSError, ValueError) as error:
            logging.getLogger("smartkit.local_web").warning("Cannot load owner proxy configuration: %s", error)
            return None
        # A session-only proxy does not authenticate against an older or unconfigured runtime.
        if (bool(session) != (settings.owner_login_socket is not None)
                or not settings.proxy_token or settings.port != self.server.server_port
                or self.headers.get_all("Host", []) != [urlsplit(settings.proxy_origin).netloc]
                or self.headers.get_all("Origin", []) not in ([], [settings.proxy_origin])
                or not hmac.compare_digest(supplied[0].encode("ascii"), settings.proxy_token)):
            return None
        return settings

    def private_access(self, query: str) -> bool:
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return False
        authorization = self.headers.get("Authorization", "")
        supplied = authorization[7:] if authorization.startswith("Bearer ") else ""
        if not supplied:
            keys = parse_qs(query).get("key", [])
            supplied = keys[0] if len(keys) == 1 else ""
        return hmac.compare_digest(supplied.encode("utf-8"), self.server.web_state["key"].encode("ascii"))

    def owner_session(self) -> str:
        return owner_login.session_from_cookie("; ".join(self.headers.get_all("Cookie", [])))

    def owner_redirect(self, location: str, session: str, *, remember: bool = False) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Set-Cookie", owner_login.cookie(session, remember=remember))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def owner_get(self, path: str, settings: config.LocalWebConfig) -> bool:
        """Serve the login boundary before routing any protected content."""
        session = self.owner_session()
        try:
            authorized = self.server.owner_sessions.valid(session, settings)
        except (OSError, ValueError) as error:
            self.owner_unavailable(error)
            return True
        if (authorized and settings.owner_session_password_file is not None and self.command == "GET"
                and self.headers.get("Sec-Fetch-Dest") in (None, "document")):
            self.renewed_cookie = owner_login.cookie(session, remember=True)
        if path == "/logout" and authorized:
            self.respond(200, owner_login.logout_page(settings), "text/html; charset=utf-8", login_form=True)
        elif authorized and path != "/login":
            return False
        elif self.command != "GET" or path.startswith("/api/") or self.headers.get("Sec-Fetch-Dest") not in (None, "document"):
            self.respond(401, b"Sign in required")
        else:
            original = self.headers.get_all(owner_login.REQUEST_URI_HEADER, [])
            target = owner_login.destination(original[0] if len(original) == 1 else "", settings)
            self.respond(401, owner_login.login_page(settings, target), "text/html; charset=utf-8", login_form=True)
        return True

    def owner_unavailable(self, error: Exception) -> None:
        # Verifier and session storage errors can include private data.
        logging.getLogger("smartkit.local_web").warning("Owner sign-in unavailable: %s", type(error).__name__)
        self.respond(503, b"Sign-in temporarily unavailable")

    def owner_post(self, settings: config.LocalWebConfig) -> None:
        self.close_connection = True
        if (self.headers.get_all("Origin", []) != [settings.proxy_origin]
                or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin")):
            self.respond(403, b"Forbidden")
            return
        sessions = self.server.owner_sessions
        previous = self.owner_session()
        if self.path == "/logout":
            try:
                sessions.revoke(previous, settings)
            except (OSError, ValueError) as error:
                self.owner_unavailable(error)
                return
            self.owner_redirect(urlsplit(settings.base_url).path + "/login", "")
            return
        lengths = self.headers.get_all("Content-Length", [])
        if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,6}", lengths[0])
                or not 0 < int(lengths[0]) <= owner_login.MAX_FORM
                or self.headers.get("Transfer-Encoding") is not None
                or self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded"):
            self.respond(400, b"Invalid sign-in form")
            return
        try:
            length = int(lengths[0])
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("Incomplete sign-in form")
            fields = parse_qs(body.decode("ascii"), strict_parsing=True, keep_blank_values=True,
                              max_num_fields=2, errors="strict")
            if set(fields) != {"password", "next"} or any(len(values) != 1 for values in fields.values()):
                raise ValueError("Sign-in form needs one password and one destination")
            password = fields["password"][0]
            if not 0 < len(password.encode("utf-8")) <= owner_login.MAX_PASSWORD_BYTES:
                raise ValueError("Invalid password length")
            target = owner_login.destination(fields["next"][0], settings)
        except (OSError, ValueError):
            self.respond(400, b"Invalid sign-in form")
            return
        if not sessions.reserve_attempt():
            form = owner_login.login_page(settings, target, "登录尝试过多，请稍后再试。")
            self.respond(429, form, "text/html; charset=utf-8", login_form=True, retry_after=owner_login.ATTEMPT_WINDOW)
            return
        try:
            session = sessions.sign_in(settings, password, previous)
        except (OSError, ValueError) as error:
            self.owner_unavailable(error)
            return
        if session is None:
            form = owner_login.login_page(settings, target, "密码有误，请重试。")
            self.respond(401, form, "text/html; charset=utf-8", login_form=True)
            return
        self.owner_redirect(target, session, remember=settings.owner_session_password_file is not None)

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        self.renewed_cookie = ""
        local = self.allowed_host()
        owner = None if local else self.owner_settings()
        if not local and owner is None:
            self.respond(403, b"Forbidden")
            return
        if len(self.path) > 32768:
            self.respond(414, b"URL too long")
            return
        try:
            parsed = urlsplit(self.path)
            path = unquote(parsed.path, errors="strict")
            if (not self.path.startswith("/") or parsed.netloc or parsed.fragment or "\\" in path
                    or any(ord(c) < 32 for c in path) or ".." in path.split("/")):
                self.respond(404, b"Not found")
                return
            if owner is not None and path == "/api/service/health":
                self.respond(403, b"Local process control only")
                return
            if owner is not None and owner.owner_login_socket is not None and self.owner_get(path, owner):
                return
            if owner is not None and path.startswith("/diff/"):
                from . import review_locations

                match = review_locations.ROUTE.fullmatch(path)
                if not match or parsed.path != path or parsed.query:
                    self.respond(404, b"Not found")
                    return
                try:
                    content = review_locations.render(*match.groups(), owner)
                except FileNotFoundError:
                    self.respond(404, b"Review unavailable")
                except (OSError, ValueError, KeyError, RecursionError) as error:
                    # Changed locator or source state must not expose filesystem diagnostics to the browser.
                    logging.getLogger("smartkit.local_web").warning("Owner review could not be rendered: %s", type(error).__name__)
                    self.respond(409, b"Review source changed or is unavailable")
                else:
                    self.respond(200, content, "text/html; charset=utf-8", diff_page=True)
                return
            if local and path in ("/diff", "/diff/html"):
                # Only an explicit top-level browser navigation may leave the local service.
                redirect_published = (self.headers.get("Sec-Fetch-User") == "?1"
                                      and self.headers.get("Sec-Fetch-Mode") == "navigate"
                                      and self.headers.get("Sec-Fetch-Dest") == "document")
                try:
                    target = diff.target_from_query(parsed.query)
                except ForeignWorktree as error:
                    page = diff.unavailable_page(error.fields, "此工作区路径不适用于本机。",
                                                 redirect_published=redirect_published and path == "/diff")
                except ValueError as error:
                    self.respond(400, str(error).encode("utf-8"))
                    return
                else:
                    # An untrusted preview can navigate, despite its blocked fetch access.
                    automatic = (self.headers.get("Sec-Fetch-User") == "?1"
                                 or self.headers.get("Sec-Fetch-Site") in ("none", "same-origin"))
                    try:
                        page = diff.render_page(target, origin=self.origin, html_only=path.endswith("/html"), automatic=automatic,
                                                redirect_published=redirect_published and path == "/diff")
                    except OSError as error:
                        code = 404 if isinstance(error, FileNotFoundError) else 409
                        body = diff.render_unavailable(target.fields(), str(error))
                        self.respond(code, body, "text/html; charset=utf-8")
                        return
                if page.redirect:
                    self.send_response(303)
                    self.send_header("Location", page.redirect)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.respond(200, page.content, "text/html; charset=utf-8", interactive=path == "/diff",
                             diff_page=path == "/diff/html")
                return
            if path.startswith("/preview/"):
                parts = path.split("/", 3)
                if len(parts) != 4:
                    self.respond(404, b"Not found")
                    return
                artifact = artifacts.load_artifact(parts[2], confined=owner is not None)
                if artifact is None or not artifact.published:
                    self.respond(404, b"Preview unavailable")
                    return
                if time.time() >= artifact.expires_at:
                    self.respond(410, "此产物已超过保留期，请重新生成。".encode("utf-8"))
                    return
                name = artifacts.filename(parts[3])
                entry = artifact.files.get(name)
                if entry is None or not entry.public:
                    self.respond(404, b"Not found")
                    return
                try:
                    content = artifacts.read_file(entry, confined=owner is not None)
                except ValueError:
                    self.respond(409, b"Captured preview changed; regenerate it")
                    return
                mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
                self.respond(200, content, mime + ("; charset=utf-8" if mime.startswith("text/") else ""), preview=True)
                return
            if owner is None and not self.private_access(parsed.query):
                self.respond(403, b"Private SmartKit page: use the URL returned by the local host CLI")
                return
            state = self.server.web_state
            if path == "/api/service/health":
                self.json(200, {"schema": SERVICE_SCHEMA, "pid": os.getpid(), "mode": state["mode"],
                                "artifact_cache_schema": artifacts.SCHEMA,
                                "plugin_version": self.server.plugin_version,
                                "plugin_identity": self.server.plugin_identity,
                                "plugin_root": self.server.plugin_root})
                return
            parts = path.strip("/").split("/")
            api = parts[0] == "api"
            if api:
                parts = parts[1:]
            if len(parts) not in (1, 2) or parts[0] not in ("readiness", "setup"):
                self.respond(404, b"Not found")
                return
            if state["mode"] != "applications":
                self.respond(404, b"Permanent applications are not enabled")
                return
            data = status.application_data(parts[0], parts[1] if len(parts) == 2 else "")
            if api:
                self.json(200, data)
            else:
                key = state["key"] if owner is None else ""
                prefix = "" if owner is None else urlsplit(owner.base_url).path
                logout = prefix + "/logout" if owner is not None and owner.owner_login_socket is not None else ""
                content = status.render_application(parts[0], key, data, parts[1] if len(parts) == 2 else "",
                                                    prefix=prefix, logout=logout)
                self.respond(200, content, "text/html; charset=utf-8")
        except FileNotFoundError:
            self.respond(404, "比较或记录不可用；请检查仓库路径、Git 基线及所属功能的记录。".encode("utf-8"))
        except (OSError, ValueError) as error:
            # Reads cannot repair evidence; retain it and make this operation's failure visible.
            logging.getLogger("smartkit.local_web").error("Local page read failed: %s", error)
            detail = "无法读取比较或记录" if owner is not None else "无法读取比较或记录：" + str(error)
            self.respond(409, detail.encode("utf-8"))

    def do_POST(self) -> None:
        if self.path in ("/login", "/logout"):
            owner = self.owner_settings()
            if owner is not None and owner.owner_login_socket is not None:
                self.owner_post(owner)
                return
        if (not self.allowed_host() or self.headers.get("Origin") != self.origin
                or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin")):
            self.json(403, {"message": "Forbidden"})
            return
        if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length", "0") != "0":
            self.close_connection = True
            self.json(400, {"message": "The launch operation takes URL parameters only"})
            return
        if len(self.path) > 32768:
            self.json(414, {"message": "URL too long"})
            return
        parsed = urlsplit(self.path)
        if parsed.path != "/api/diff/open":
            self.json(404, {"message": "Not found"})
            return
        try:
            target = diff.target_from_query(parsed.query)
        except ValueError as error:
            self.json(400, {"message": str(error)})
            return
        try:
            self.json(200, diff.open_editor(target, origin=self.origin))
        except (OSError, ValueError) as error:
            self.json(409, {"message": "无法打开比较：" + str(error)})


class WebServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"

    def __init__(self, server_address, request_handler, bind_and_activate=True):
        self.owner_sessions = owner_login.Sessions()
        super().__init__(server_address, request_handler, bind_and_activate)

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(2)
        return connection, address

    def handle_error(self, request: object, client_address: object) -> None:
        logging.getLogger("smartkit.local_web").exception("Local host request failed")
