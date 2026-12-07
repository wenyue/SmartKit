"""Map feature routes to HTTP while enforcing the local host's access boundaries."""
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
from . import artifacts, review_links
from .apps import diff, status
from .apps.comparisons import ForeignWorktree


class WebHandler(BaseHTTPRequestHandler):
    server_version = "SmartKitLocalWeb/1"

    def log_message(self, format: str, *args: object) -> None:
        # Targets contain private paths and status-page credentials.
        pass

    def respond(self, code: int, body: bytes, content_type: str = "text/plain; charset=utf-8", *, preview: bool = False, interactive: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if preview:
            policy = "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'"
        elif interactive:
            policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'"
        else:
            policy = "default-src 'none'; style-src 'unsafe-inline'"
        self.send_header("Content-Security-Policy", policy + "; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code: int, value: object) -> None:
        self.respond(code, json.dumps(value, ensure_ascii=True).encode("utf-8"), "application/json; charset=utf-8")

    @property
    def origin(self) -> str:
        return config.loopback_origin(self.server.server_port)

    def allowed_host(self) -> bool:
        port = self.server.server_port
        host = self.headers.get("Host")
        return ((host == f"{HOST}:{port}" or (port == 80 and host == HOST))
                and self.headers.get("Origin") in (None, self.origin))

    def private_access(self, query: str) -> bool:
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return False
        authorization = self.headers.get("Authorization", "")
        supplied = authorization[7:] if authorization.startswith("Bearer ") else ""
        if not supplied:
            keys = parse_qs(query).get("key", [])
            supplied = keys[0] if len(keys) == 1 else ""
        return hmac.compare_digest(supplied.encode("utf-8"), self.server.web_state["key"].encode("ascii"))

    def review_owner(self, digest: str) -> Optional[dict]:
        from .shared_diff import read_grant
        record = read_grant(digest)
        expected = review_links.owner_signature(self.server.web_state["key"], digest)
        return record if record and hmac.compare_digest(record.get("owner", ""), expected) else None

    def owner_probe(self, *, preflight: bool = False) -> None:
        origin = self.headers.get("Origin")
        match = re.fullmatch(r"/review-owner/([0-9a-f]{64})", self.path)
        if (not match or self.headers.get("Host") != urlsplit(self.origin).netloc
                or origin != review_links.configured_origin(config.load().base_url)
                or preflight and self.headers.get("Access-Control-Request-Method") != "GET"):
            self.respond(403, b"Forbidden")
            return
        digest = match[1]
        record = self.review_owner(digest)
        if record is None:
            self.respond(404, b"Not found")
            return
        body = b"" if preflight else json.dumps({
            "proof": record["owner"], "handoff": review_links.owner_signature(self.server.web_state["key"], "open:" + digest)
        }).encode("ascii")
        self.send_response(204 if preflight else 200)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Vary", "Origin")
        if preflight:
            self.send_header("Access-Control-Allow-Methods", "GET")
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.owner_probe(preflight=True)

    def do_GET(self) -> None:
        if self.path.startswith("/review-owner/"):
            self.owner_probe()
            return
        if not self.allowed_host():
            self.respond(403, b"Forbidden")
            return
        if len(self.path) > 32768:
            self.respond(414, b"URL too long")
            return
        parsed = urlsplit(self.path)
        try:
            path = unquote(parsed.path, errors="strict")
            if "\\" in path or any(ord(c) < 32 for c in path) or ".." in path.split("/"):
                self.respond(404, b"Not found")
                return
            handoff = re.fullmatch(r"/review-local/([0-9a-f]{64})/([0-9a-f]{64})", path)
            if handoff:
                grant = self.review_owner(handoff[1])
                expected = review_links.owner_signature(self.server.web_state["key"], "open:" + handoff[1])
                if grant is None or not hmac.compare_digest(expected, handoff[2]):
                    self.respond(404, b"Not found")
                    return
                parsed = parsed._replace(query=grant["query"])
                path = "/diff"
            if path in ("/diff", "/diff/html"):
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
                                 or self.headers.get("Sec-Fetch-Site") in ("none", "same-origin")
                                 or handoff is not None and self.headers.get("Sec-Fetch-Dest") == "document"
                                 and self.headers.get("Sec-Fetch-Mode") == "navigate")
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
                self.respond(200, page.content, "text/html; charset=utf-8", interactive=path == "/diff")
                return
            if path.startswith("/preview/"):
                parts = path.split("/", 3)
                if len(parts) != 4:
                    self.respond(404, b"Not found")
                    return
                artifact = artifacts.load_artifact(parts[2])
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
                    content = artifacts.read_file(entry)
                except ValueError:
                    self.respond(409, b"Captured preview changed; regenerate it")
                    return
                mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
                self.respond(200, content, mime + ("; charset=utf-8" if mime.startswith("text/") else ""), preview=True)
                return
            if not self.private_access(parsed.query):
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
                self.respond(200, status.render_application(parts[0], state["key"], data, parts[1] if len(parts) == 2 else ""), "text/html; charset=utf-8")
        except FileNotFoundError:
            self.respond(404, "比较或记录不可用；请检查仓库路径、Git 基线及所属功能的记录。".encode("utf-8"))
        except (OSError, ValueError) as error:
            # Reads cannot repair evidence; retain it and make this operation's failure visible.
            logging.getLogger("smartkit.local_web").error("Local page read failed: %s", error)
            self.respond(409, ("无法读取比较或记录：" + str(error)).encode("utf-8"))

    def do_POST(self) -> None:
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
