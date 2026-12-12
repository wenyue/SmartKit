"""Password-only sign-in for the authenticated SmartKit proxy profile."""

from __future__ import annotations

import base64
from collections import deque
import hashlib
import hmac
import html
from http.client import HTTPConnection, HTTPException
from pathlib import Path
import re
import secrets
import socket
import stat
from threading import Lock
import time
from typing import Optional
from urllib.parse import unquote, urlsplit

from . import storage
from .apps.presentation import page
from .config import LocalWebConfig


LEGACY_PROXY_HEADER = "X-SmartKit-Proxy"
SESSION_PROXY_HEADER = "X-SmartKit-Session-Proxy"
REQUEST_URI_HEADER = "X-SmartKit-Request-URI"
SESSION_COOKIE = "__Host-smartkit-session"
SESSION_AGE = 8 * 60 * 60
REMEMBER_AGE = 400 * 24 * 60 * 60
MAX_SESSIONS = 32
ATTEMPT_WINDOW = 60
MAX_ATTEMPTS = 8
MAX_PASSWORD_BYTES = 1024
MAX_TARGET = 32768
MAX_FORM = 3 * (MAX_TARGET + MAX_PASSWORD_BYTES) + 64
VERIFY_PATH = "/smartkit-owner-password-ok.txt"
_SESSION_ID = re.compile(r"[A-Za-z0-9_-]{43}")
# Fragments never reach the server. Copy the browser's original fragment to the form before submitting.
_FORM_SCRIPT = 'const next = document.getElementById("return-to"); if (!next.value.includes("#")) next.value += location.hash;'
FORM_SCRIPT_HASH = base64.b64encode(hashlib.sha256(_FORM_SCRIPT.encode("ascii")).digest()).decode("ascii")


def _binding(settings: LocalWebConfig) -> bytes:
    """Bind remembered browsers to the verifier without reading its password database."""
    path = settings.owner_session_password_file
    if path is None:
        return b""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular owner password file")
    # Both in-place updates and atomic htpasswd replacements invalidate earlier sign-ins.
    fields = (settings.proxy_origin, settings.owner_login_socket, path, info.st_ino,
              info.st_ctime_ns, info.st_mtime_ns, info.st_size)
    data = "\0".join(map(str, fields)).encode("utf-8")
    return hmac.digest(settings.proxy_token, b"owner-session-v1\0" + data, "sha256")


def _remembered() -> tuple[Path, list[str]]:
    path = storage.prepare_state() / "owner-sessions.json"
    try:
        entries = storage.read_json(path)
    except FileNotFoundError:
        return path, []
    if (not isinstance(entries, list) or len(entries) > MAX_SESSIONS
            or not all(isinstance(item, str) and re.fullmatch(r"[a-f0-9]{64}", item) for item in entries)):
        raise ValueError("Invalid remembered browser state")
    return path, entries


def _digest(binding: bytes, token: str) -> str:
    return hmac.new(binding, token.encode("ascii"), "sha256").hexdigest()


class Sessions:
    """Serialize session changes for the single local web host and limit sign-in attempts."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._attempts: deque[float] = deque()
        self._sessions: dict[str, tuple[tuple[str, Optional[Path], bytes], float]] = {}

    def reserve_attempt(self) -> bool:
        with self._lock:
            now = time.monotonic()
            while self._attempts and self._attempts[0] <= now - ATTEMPT_WINDOW:
                self._attempts.popleft()
            if len(self._attempts) >= MAX_ATTEMPTS:
                return False
            self._attempts.append(now)
            return True

    @staticmethod
    def _scope(settings: LocalWebConfig) -> tuple[str, Optional[Path], bytes]:
        return settings.proxy_origin, settings.owner_login_socket, settings.proxy_token

    def sign_in(self, settings: LocalWebConfig, password: str, previous: str) -> Optional[str]:
        binding = _binding(settings)
        if not verify_password(settings.owner_login_socket, password):
            return None
        with self._lock:
            token = secrets.token_urlsafe(32)
            if binding:
                # A concurrent password reset must never authorize the old password under the new binding.
                if binding != _binding(settings):
                    raise OSError("Owner password changed during sign-in")
                path, entries = _remembered()
                old = _digest(binding, previous)
                entries = [item for item in entries if item != old]
                entries.append(_digest(binding, token))
                storage.write_json(path, entries[-MAX_SESSIONS:])
                return token
            self._sessions.pop(previous, None)
            now = time.monotonic()
            self._sessions = {key: value for key, value in self._sessions.items() if value[1] > now}
            if len(self._sessions) >= MAX_SESSIONS:
                del self._sessions[next(iter(self._sessions))]
            self._sessions[token] = (self._scope(settings), now + SESSION_AGE)
            return token

    def valid(self, token: str, settings: LocalWebConfig) -> bool:
        if not token:
            return False
        with self._lock:
            binding = _binding(settings)
            if binding:
                _, entries = _remembered()
                return _digest(binding, token) in entries
            value = self._sessions.get(token)
            if value is None:
                return False
            scope, expires = value
            if expires <= time.monotonic() or scope != self._scope(settings):
                del self._sessions[token]
                return False
            return True

    def revoke(self, token: str, settings: LocalWebConfig) -> None:
        with self._lock:
            binding = _binding(settings)
            if binding:
                path, entries = _remembered()
                entry = _digest(binding, token)
                if entry in entries:
                    entries.remove(entry)
                    storage.write_json(path, entries)
                return
            self._sessions.pop(token, None)


def session_from_cookie(header: str) -> str:
    values = [value for part in header.split(";") for name, sep, value in [part.strip().partition("=")]
              if sep and name == SESSION_COOKIE]
    return values[0] if len(values) == 1 and _SESSION_ID.fullmatch(values[0]) else ""


def cookie(token: str, *, remember: bool = False) -> str:
    age = (REMEMBER_AGE if remember else SESSION_AGE) if token else 0
    # Lax retains login on top-level review links opened from another site.
    return f"{SESSION_COOKIE}={token}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite=Lax"


def destination(value: str, settings: LocalWebConfig) -> str:
    """Keep form redirects on the current origin, including links from the old prefix."""
    default = urlsplit(settings.base_url).path + "/setup/"
    if not value or len(value) > MAX_TARGET or re.search(r"[^\x21-\x7e]|\\", value):
        return default
    if not value.startswith("/") or value.startswith("//"):
        return default
    path = unquote(urlsplit(value).path)
    if path.startswith("//") or "\\" in path or any(ord(char) < 32 for char in path):
        return default
    prefixes = ("", "/smartkit", urlsplit(settings.base_url).path)
    auth_paths = {prefix + endpoint for prefix in prefixes for endpoint in ("/login", "/logout")}
    if path.rstrip("/") in auth_paths:
        return default
    return value


def login_page(settings: LocalWebConfig, target: str, message: str = "") -> bytes:
    endpoint = html.escape(urlsplit(settings.base_url).path + "/login", quote=True)
    value = html.escape(target, quote=True)
    alert = '<p role="alert">' + html.escape(message) + "</p>" if message else ""
    content = (f'<h1>登录 SmartKit</h1>{alert}<form action="{endpoint}" method="post">'
               f'<input type="hidden" id="return-to" name="next" value="{value}">'
               '<p><label for="password">密码</label></p>'
               '<p><input id="password" name="password" type="password" autocomplete="current-password" required autofocus></p>'
               '<button class="button primary" type="submit">登录</button></form>'
               f'<script>{_FORM_SCRIPT}</script>')
    return page("登录 SmartKit", content, label="主人访问", compact=True)


def logout_page(settings: LocalWebConfig) -> bytes:
    endpoint = html.escape(urlsplit(settings.base_url).path + "/logout", quote=True)
    return page("退出 SmartKit", f'<h1>退出 SmartKit</h1><form action="{endpoint}" method="post">'
                '<button class="button primary" type="submit">退出登录</button></form>',
                label="主人访问", compact=True)


class _VerifierConnection(HTTPConnection):
    def __init__(self, path: Path) -> None:
        super().__init__("localhost", timeout=3)
        self.path = path

    def connect(self) -> None:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self.timeout)
            connection.connect(str(self.path))
        except OSError:
            connection.close()
            raise
        self.sock = connection


def verify_password(path: Path, password: str) -> bool:
    """Let the existing Nginx verifier check the fixed account's deployed password hash."""
    encoded = base64.b64encode(("smartkit:" + password).encode("utf-8")).decode("ascii")
    connection = _VerifierConnection(path)
    try:
        connection.request("GET", VERIFY_PATH, headers={"Authorization": "Basic " + encoded})
        with connection.getresponse() as response:
            if response.status == 401:
                return False
            if response.status == 200 and response.read(64) == b"SmartKit owner verified\n":
                return True
            raise OSError("Unexpected response from the owner password verifier")
    except HTTPException:
        raise OSError("Invalid response from the owner password verifier") from None
    finally:
        connection.close()
