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
import functools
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

from . import review_links
from .apps import diff_html
from .apps.comparisons import Target
from .config import LocalWebConfig


_HOST = "127.0.0.1"
_ENTRY = "/diff"
_HTML_ENTRY = _ENTRY + "/html"
_ROUTE = _ENTRY + "/"
_TOKEN_ROUTE = re.compile(_ROUTE + r"([A-Za-z0-9_-]{43})")
_TTL = 24 * 60 * 60
_TIMEOUT = 5
_MAX_QUERY = 32768 - len("/diff/html?")
_MAX_BASELINE = 256 * 1024
_MAX_BASE64 = 4 * ((_MAX_BASELINE + 2) // 3)
_MAX_RECORD = 2 * _MAX_QUERY + 2 * _MAX_BASE64 + 65536
_MAX_HTML = 8 * 1024 * 1024
_RENDER_SLOTS = BoundedSemaphore(8)
_CSP = (b"sandbox; default-src 'none'; style-src 'unsafe-inline'; "
        b"base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def _directory() -> Path:
    path = Path(os.environ.get("SMARTKIT_DIFF_SHARES", "/var/lib/smartkit-shared-diff"))
    if not path.is_absolute():
        raise ValueError("SMARTKIT_DIFF_SHARES must name an absolute private directory")
    return path


def _port(default: int) -> int:
    value = os.environ.get("SMARTKIT_DIFF_LOCAL_PORT", str(default))
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
        raise ValueError("SMARTKIT_DIFF_LOCAL_PORT must be a port from 1 to 65535")
    return int(value)


def _record_path(directory: Path, token: str) -> Path:
    return directory / (review_links.grant_digest(token) + ".json")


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
            or not body.startswith(b"<!doctype html>") or not body.endswith(b"</div></html>")
            or b'<meta name="smartkit-after"' not in body
            or '当前工作区</span>'.encode("utf-8") not in body):
        raise ValueError("The local host did not return a complete live comparison")


def _render_in_worker(query: str, device: int, inode: int, before: Optional[str], **snapshot: object) -> bytes:
    deadline = time.monotonic() + _TIMEOUT
    request = json.dumps({"query": query, "dev": device, "ino": inode, "before": before, **snapshot}).encode("ascii")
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
                if (code != 0 or time.monotonic() >= deadline or not output.startswith(b"<!doctype html")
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


def read_grant(digest: str) -> Optional[dict]:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        return None
    try:
        path = _directory() / (digest + ".json")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None
            content = stream.read(_MAX_RECORD + 1)
        if len(content) > _MAX_RECORD:
            return None
        record = json.loads(content)
        now = time.time()
        if (not isinstance(record, dict) or not _valid_query(record.get("query"))
                or type(record.get("expires_at")) is not int or not now < record["expires_at"] <= now + _TTL
                or type(record.get("dev")) is not int or type(record.get("ino")) is not int
                or record["dev"] < 0 or record["ino"] <= 0
                or not all(value is None or isinstance(value, str) and len(value) <= _MAX_BASE64
                           for value in (record["before"], record.get("after")))):
            return None
        return record
    except (KeyError, OSError, ValueError, RecursionError):
        return None


def _read_shared(token: str, *, preferred: bool = False) -> Tuple[int, bytes]:
    record = read_grant(review_links.grant_digest(token))
    if record is None:
        return 404, b"Not found"
    if record.get("choices"):
        from .apps.presentation import page
        import html
        choices = "".join('<li><a href="' + html.escape(url, quote=True) + '">' + html.escape(label) + '</a></li>'
                          for label, url in record["choices"])
        return 200, page("选择工作区", "<h1>选择工作区</h1><ul>" + choices + "</ul>", label="文件对比", compact=True)
    destination = record.get("github")
    if preferred and destination and ("after" in record or record.get("unavailable")):
        return 303, destination.encode("ascii")
    if record.get("unavailable"):
        return 404, "无法读取本次审阅的文件内容。".encode()
    snapshot = {"after": record["after"]} if "after" in record else {}
    if not _RENDER_SLOTS.acquire(blocking=False):
        return 503, b"Comparison unavailable"
    try:
        body = _render_in_worker(record["query"], record["dev"], record["ino"], record["before"], **snapshot)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 502, b"Comparison unavailable"
    finally:
        _RENDER_SLOTS.release()
    if time.time() >= record["expires_at"]:
        return 404, b"Not found"
    if preferred and destination and record.get("after_id"):
        marker = ('<meta name="smartkit-after" content="' + record["after_id"] + '">').encode("ascii")
        if marker in body[:1024]:
            return 303, destination.encode("ascii")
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
    leaf = path.rsplit("/", 1)[-1]
    preferred = leaf == "open"
    issuer = leaf == "issuer"
    match = _TOKEN_ROUTE.fullmatch(path.rsplit("/", 1)[0] if preferred or issuer else path)
    gateway = path in (_ENTRY, _HTML_ENTRY)
    policy = _CSP
    location = None
    if not gateway and (match is None or scope.get("query_string", b"")
                         or scope.get("raw_path", path.encode("ascii")) != path.encode("ascii")):
        status, body = 404, b"Not found"
    elif method not in ("GET", "HEAD"):
        status, body = 405, b"Method not allowed"
    elif issuer:
        record = read_grant(review_links.grant_digest(match[1]))
        if record and record.get("owner") and type(record.get("port")) is int:
            status, body = 200, json.dumps({"port": record["port"], "proof": record["owner"]}).encode("ascii")
        else:
            status, body = 404, b"Not found"
    elif gateway:
        request_headers = dict(scope.get("headers", ()))
        automatic = (request_headers.get(b"sec-fetch-user") == b"?1"
                     or request_headers.get(b"sec-fetch-site") in (b"none", b"same-origin"))
        status, body = 200, review_links.gateway(automatic=automatic, direct=path == _HTML_ENTRY)
        policy = (b"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                  b"connect-src 'self' http://127.0.0.1:*; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    else:
        status, body = await asyncio.get_running_loop().run_in_executor(
            None, functools.partial(_read_shared, match[1], preferred=preferred))
        if status == 303:
            location, body = body, b""

    media = b"application/json" if issuer else b"text/html; charset=utf-8"
    headers = [(b"content-type", media if status == 200 else b"text/plain; charset=utf-8"),
               (b"content-length", str(len(body)).encode("ascii")), (b"cache-control", b"no-store"),
               (b"cloudflare-cdn-cache-control", b"no-store"), (b"referrer-policy", b"no-referrer"), (b"x-content-type-options", b"nosniff"),
               (b"content-security-policy", policy), (b"x-frame-options", b"DENY"),
               (b"x-robots-tag", b"noindex, nofollow")]
    if location:
        headers.append((b"location", location))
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
    if base is None or not base.startswith("https://"):
        raise ValueError("The sharing base URL must be HTTPS with an optional mount prefix and no credentials")
    if len(url) > 32864 or re.search(r"[^!-~]|[\\#]", url):
        raise ValueError("--url must be a SmartKit loopback diff URL without a fragment")
    parsed, port = urlsplit(url), _port(settings.port)
    origin_matches = parsed.netloc == f"{_HOST}:{port}" or (port == 80 and parsed.netloc == _HOST)
    if (parsed.scheme != "http" or not origin_matches or parsed.path not in (_ENTRY, _HTML_ENTRY)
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
    record = {"query": query, "expires_at": int(time.time()) + _TTL, "dev": source.st_dev,
              "ino": source.st_ino, "before": before}
    return base + _ROUTE + _store(directory, record)


def _store(directory: Path, fields: dict, owner_key: Optional[str] = None) -> str:
    token = secrets.token_urlsafe(32)
    if owner_key:
        fields["owner"] = review_links.owner_signature(owner_key, review_links.grant_digest(token))
    record = _record_path(directory, token)
    content = json.dumps(fields).encode("ascii")
    if len(content) > _MAX_RECORD:
        raise ValueError("Review grant exceeds size limit")
    descriptor, temporary = tempfile.mkstemp(dir=directory, prefix=".share-")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            if os.name == "posix":
                os.fchmod(stream.fileno(), 0o640)
            os.fsync(stream.fileno())
        # Windows needs the writer closed before the temporary name can be removed.
        # Linking the complete file publishes it without replacing an existing grant.
        os.link(temporary, record)
    finally:
        os.unlink(temporary)
    if os.name == "posix":
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    return token


def issue_review(target: Target, targets: Sequence[Target], settings: LocalWebConfig, owner_key: str) -> str:
    """Grant this file only. The remote renderer never opens the supplied checkout path."""
    from .apps.comparisons import read_comparison
    from .apps.diff import published_destination, published_snapshot

    directory = _directory()
    if not directory.is_dir():
        raise ValueError("Configure the shared review grant directory before using local_web.base_url for reviews")
    source = target.repo.stat() if target.repo.is_dir() else directory.stat()
    record = {"query": target.query(), "port": settings.port, "expires_at": int(time.time()) + _TTL,
              "dev": source.st_dev, "ino": source.st_ino, "before": None}
    if len(targets) > 1:
        record["choices"] = [(str(choice.repo), issue_review(choice, (choice,), settings, owner_key)) for choice in targets]
    elif not targets:
        record.update(unavailable=True, github=published_destination(target.fields()))
    else:
        comparison = read_comparison(target)
        record["before"] = _capture_baseline(target.repo, target.base)
        if target.view == "snapshot":
            if comparison.after is not None and len(comparison.after) > _MAX_BASELINE:
                raise ValueError("Snapshot exceeds shared file size limit")
            record["after"] = None if comparison.after is None else base64.b64encode(comparison.after).decode("ascii")
            record["github"] = published_destination(target.fields())
        else:
            fixed = published_snapshot(target)
            if fixed is not None:
                record.update(github=published_destination(fixed.target.fields()), after_id=diff_html.content_id(fixed.after))
    if targets and target.view != "snapshot":
        current = target.repo.stat()
        if (current.st_dev, current.st_ino) != (source.st_dev, source.st_ino):
            raise ValueError("The review worktree changed during issuance")
    token = _store(directory, record, owner_key)
    return settings.base_url + _ENTRY + "#" + token


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Issue one link after verifying a live local HTML comparison. Print only the link."""
    parser = argparse.ArgumentParser(description="Issue a read-only SmartKit diff link valid for 24 hours.")
    parser.add_argument("--url", required=True, help="Original SmartKit loopback diff URL")
    parser.add_argument("--base-url", help="HTTPS SmartKit mount URL, defaults to local_web.base_url")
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
