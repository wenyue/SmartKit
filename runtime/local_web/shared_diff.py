"""Serve expiring web-only diffs granted by a separate, local issuer.

Deploy the ASGI app with a private SMARTKIT_DIFF_SHARES directory, a read-only
service identity, bounded concurrency, and access logging disabled at every hop.
The POSIX service needs the standalone local_web.share_render worker on its
Python path. Run the local issuer on the host that owns the share directory.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import signal
import socket
import stat
import subprocess
import sys
import tempfile
from threading import BoundedSemaphore, Timer
import time
from typing import Any, Awaitable, Callable, Mapping, Optional, Sequence, Tuple
from urllib.parse import urlsplit


_HOST = "127.0.0.1"
_ROUTE = "/smartkit/diff/"
_TOKEN_ROUTE = re.compile(_ROUTE + r"([A-Za-z0-9_-]{43})")
_TTL = 24 * 60 * 60
_TIMEOUT = 5
_MAX_QUERY = 32768 - len("/diff/html?")
_MAX_BASELINE = 256 * 1024
_MAX_BASE64 = 4 * ((_MAX_BASELINE + 2) // 3)
_MAX_RECORD = 2 * _MAX_QUERY + _MAX_BASE64 + 128
_MAX_HTML = 8 * 1024 * 1024
_RENDER_SLOTS = BoundedSemaphore(8)
_CSP = (b"sandbox; default-src 'none'; style-src 'unsafe-inline'; "
        b"base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def _directory() -> Path:
    path = Path(os.environ.get("SMARTKIT_DIFF_SHARES", ""))
    if not path.is_absolute():
        raise ValueError("SMARTKIT_DIFF_SHARES must name an absolute private directory")
    return path


def _port(default: int) -> int:
    value = os.environ.get("SMARTKIT_DIFF_LOCAL_PORT", str(default))
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
        raise ValueError("SMARTKIT_DIFF_LOCAL_PORT must be a port from 1 to 65535")
    return int(value)


def _record_path(directory: Path, token: str) -> Path:
    return directory / (hashlib.sha256(token.encode("ascii")).hexdigest() + ".json")


def _valid_query(value: object) -> bool:
    return (isinstance(value, str) and len(value) <= _MAX_QUERY
            and re.fullmatch(r"[!-~]+", value) is not None and "#" not in value and "\\" not in value)


def _interrupt(sock: socket.socket) -> None:
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        # Completion and timeout may race for the same socket.
        pass


def _verify_local_diff(query: str, port: int) -> None:
    """Verify the original local comparison at issuance. Its HTML never leaves this process."""
    deadline = time.monotonic() + _TIMEOUT
    connection = http.client.HTTPConnection(_HOST, port, timeout=_TIMEOUT)
    try:
        connection.connect()
        sock = connection.sock
        if sock is None:
            raise OSError("Local diff connection was not established")
        # A per-read timeout alone does not bound a slow stream of headers or body bytes.
        timer = Timer(max(0, deadline - time.monotonic()), _interrupt, args=(sock,))
        timer.daemon = True
        timer.start()
        try:
            connection.request("GET", "/diff/html?" + query)
            with connection.getresponse() as response:
                length = response.headers.get_all("Content-Length", [])
                if (response.status != 200 or response.headers.get_content_type() != "text/html"
                        or response.getheader("Transfer-Encoding") is not None
                        or response.getheader("Content-Encoding") is not None
                        or len(length) != 1 or not re.fullmatch(r"[0-9]{1,8}", length[0])
                        or not 0 < int(length[0]) <= _MAX_HTML):
                    raise ValueError("The local host did not return a bounded HTML diff")
                body = response.read(int(length[0]))
        finally:
            timer.cancel()
    finally:
        connection.close()
    # The escaped live comparison has a table, unlike the local failure or chooser pages.
    if (len(body) != int(length[0]) or time.monotonic() >= deadline
            or not body.startswith(b"<!doctype html>") or not body.endswith(b"</table></div></html>")
            or b'<table class="diff" id="difflib_chg_' not in body
            or '当前工作区</th>'.encode("utf-8") not in body):
        raise ValueError("The local host did not return a complete live comparison")


def _render_in_worker(query: str, device: int, inode: int, before: Optional[str]) -> bytes:
    deadline = time.monotonic() + _TIMEOUT
    request = json.dumps({"query": query, "dev": device, "ino": inode, "before": before}).encode("ascii")
    # The bounded input file cannot stall the parent waiting for the child to read a pipe.
    with tempfile.TemporaryFile() as input_file, selectors.DefaultSelector() as selector:
        input_file.write(request)
        input_file.seek(0)
        with subprocess.Popen([sys.executable, "-B", "-m", "local_web.share_render"], stdin=input_file,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True) as worker:
            try:
                stream = worker.stdout
                if stream is None:
                    raise OSError("Could not capture the render worker output")
                selector.register(stream, selectors.EVENT_READ)
                output = bytearray()
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError("The render worker timed out")
                    chunk = os.read(stream.fileno(), min(65536, _MAX_HTML + 1 - len(output)))
                    if not chunk:
                        break
                    output.extend(chunk)
                    if len(output) > _MAX_HTML:
                        raise ValueError("The render worker exceeded its output limit")
                code = worker.wait(timeout=max(0, deadline - time.monotonic()))
                if (code != 0 or time.monotonic() >= deadline or not output.startswith(b"<!DOCTYPE html")
                        or not output.endswith(b"</html>")):
                    raise ValueError("The render worker did not return a complete comparison")
                return bytes(output)
            finally:
                if worker.returncode is None:
                    try:
                        # The isolated group includes any renderer subprocess still holding a pipe.
                        os.killpg(worker.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass


def _read_shared(token: str) -> Tuple[int, bytes]:
    try:
        path = _record_path(_directory(), token)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return 404, b"Not found"
            content = stream.read(_MAX_RECORD + 1)
        if len(content) > _MAX_RECORD:
            return 404, b"Not found"
        fields = json.loads(content, object_pairs_hook=tuple)
        if not isinstance(fields, tuple) or len(fields) != 5:
            return 404, b"Not found"
        record = dict(fields)
        if set(record) != {"query", "expires_at", "dev", "ino", "before"}:
            return 404, b"Not found"
        query, expiry = record.get("query"), record.get("expires_at")
        device, inode = record.get("dev"), record.get("ino")
        before = record["before"]
        now = time.time()
        if (not isinstance(query, str) or not _valid_query(query) or type(expiry) is not int
                or type(device) is not int or device < 0 or type(inode) is not int or inode <= 0
                or (before is not None and (not isinstance(before, str) or len(before) > _MAX_BASE64))
                or not now < expiry <= now + _TTL):
            return 404, b"Not found"
    except (OSError, ValueError, RecursionError):
        # Missing, malformed or unreadable grants disclose nothing about local state.
        return 404, b"Not found"
    if not _RENDER_SLOTS.acquire(blocking=False):
        return 503, b"Comparison unavailable"
    try:
        body = _render_in_worker(query, device, inode, before)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 502, b"Comparison unavailable"
    finally:
        _RENDER_SLOTS.release()
    if time.time() >= expiry:
        return 404, b"Not found"
    return 200, body


async def app(scope: Mapping[str, Any], receive: Callable[[], Awaitable[dict]],
              send: Callable[[dict], Awaitable[None]]) -> None:
    """ASGI entry. Only a current grant can start a bounded file comparison."""
    if scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": 1008})
        return
    if scope["type"] != "http":
        raise ValueError("Only HTTP is supported")

    path, method = scope["path"], scope["method"]
    match = _TOKEN_ROUTE.fullmatch(path)
    if (match is None or scope.get("query_string", b"")
            or scope.get("raw_path", path.encode("ascii")) != path.encode("ascii")):
        status, body = 404, b"Not found"
    elif method not in ("GET", "HEAD"):
        status, body = 405, b"Method not allowed"
    else:
        status, body = await asyncio.get_running_loop().run_in_executor(None, _read_shared, match[1])

    headers = [(b"content-type", b"text/html; charset=utf-8" if status == 200 else b"text/plain; charset=utf-8"),
               (b"content-length", str(len(body)).encode("ascii")), (b"cache-control", b"no-store"),
               (b"cloudflare-cdn-cache-control", b"no-store"), (b"referrer-policy", b"no-referrer"), (b"x-content-type-options", b"nosniff"),
               (b"content-security-policy", _CSP), (b"x-frame-options", b"DENY"),
               (b"x-robots-tag", b"noindex, nofollow")]
    if status == 405:
        headers.append((b"allow", b"GET, HEAD"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": b"" if method == "HEAD" else body})


def _capture_baseline(repo: Path, base: str) -> Optional[str]:
    from .apps.comparisons import git

    if base == "absent":
        return None
    kind, _, oid = base.partition(":")
    if kind != "blob" or re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", oid) is None:
        raise ValueError("Sharing requires a pinned Git blob or an absent baseline")
    if git(repo, "cat-file", "-t", oid).strip() != b"blob":
        raise ValueError("The sharing baseline is not a Git blob")
    size = int(git(repo, "cat-file", "-s", oid).strip())
    if not 0 <= size <= _MAX_BASELINE:
        raise ValueError("The sharing baseline exceeds the file size limit")
    content = git(repo, "cat-file", "blob", oid)
    if len(content) != size:
        raise ValueError("The sharing baseline size did not match the Git object")
    digest = hashlib.new("sha1" if len(oid) == 40 else "sha256")
    digest.update(f"blob {size}\0".encode("ascii"))
    digest.update(content)
    if digest.hexdigest() != oid:
        raise ValueError("The sharing baseline did not match the pinned Git object ID")
    return base64.b64encode(content).decode("ascii")


def _issue(url: str, base_url: Optional[str]) -> str:
    # Only the issuer uses the original SmartKit comparison and config entry points directly.
    from .apps.comparisons import pin_baseline, target_from_query
    from .config import _normalize_base_url, load

    settings = load()
    base = _normalize_base_url(settings.base_url if base_url is None else base_url)
    if base is None or not base.startswith("https://") or urlsplit(base).path:
        raise ValueError("The sharing base URL must be an HTTPS authority with no path or credentials")
    if len(url) > 32864 or re.search(r"[^!-~]|[\\#]", url):
        raise ValueError("--url must be a SmartKit loopback diff URL without a fragment")
    parsed, port = urlsplit(url), _port(settings.port)
    origin_matches = parsed.netloc == f"{_HOST}:{port}" or (port == 80 and parsed.netloc == _HOST)
    if (parsed.scheme != "http" or not origin_matches or parsed.path not in ("/diff", "/diff/html")
            or not _valid_query(parsed.query)):
        raise ValueError("--url must match the SmartKit IPv4 loopback diff route and port")
    target = target_from_query(parsed.query)
    if target.view == "snapshot" or (target.head and target.view == "auto"):
        raise ValueError("Choose a specific live worktree comparison before sharing")

    directory = _directory()
    source = target.repo.resolve(strict=True).stat()
    if not stat.S_ISDIR(source.st_mode):
        raise ValueError("The comparison's worktree is unavailable")
    bound = pin_baseline(target)
    query = parsed.query if bound == target else bound.query()
    if not _valid_query(query):
        raise ValueError("The pinned comparison query exceeds the URL limit")
    before = _capture_baseline(bound.repo, bound.base)
    _verify_local_diff(parsed.query, port)
    verified = target.repo.resolve(strict=True).stat()
    if (source.st_dev, source.st_ino) != (verified.st_dev, verified.st_ino):
        raise ValueError("The comparison's worktree changed during issuance")
    token = secrets.token_urlsafe(32)
    record = _record_path(directory, token)
    content = json.dumps({"query": query, "expires_at": int(time.time()) + _TTL,
                          "dev": source.st_dev, "ino": source.st_ino, "before": before}).encode("ascii")
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".share-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), 0o640)
            os.fsync(stream.fileno())
            # The deployment owns directory access. Link the flushed file without replacing any grant.
            os.link(temporary, record)
        finally:
            temporary.unlink()
    descriptor = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return base + _ROUTE + token


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Issue one link after verifying a live local HTML comparison. Print only the link."""
    parser = argparse.ArgumentParser(description="Issue a read-only SmartKit diff link valid for 24 hours.")
    parser.add_argument("--url", required=True, help="Original SmartKit loopback diff URL")
    parser.add_argument("--base-url", help="HTTPS share authority, defaults to local_web.base_url")
    args = parser.parse_args(argv)
    try:
        link = _issue(args.url, args.base_url)
    except (OSError, ValueError, http.client.HTTPException):
        print("Could not issue a diff share. Check the local diff URL, HTTPS authority, and share directory.",
              file=sys.stderr)
        return 1
    print(link)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
