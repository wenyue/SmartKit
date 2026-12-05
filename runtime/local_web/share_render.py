"""Render one granted live file comparison in a bounded POSIX subprocess."""
from __future__ import annotations

import base64
import difflib
import hashlib
import html
import json
import os
from pathlib import Path
import re
import resource
import signal
import stat
import sys
from typing import Optional

from .apps.comparisons import target_from_query
from .apps.diff import describe


_MAX_FILE = 256 * 1024
_MAX_BASE64 = 4 * ((_MAX_FILE + 2) // 3)
_MAX_QUERY = 32768 - len("/diff/html?")
_MAX_REQUEST = 2 * _MAX_QUERY + _MAX_BASE64 + 128
_MAX_LINES = 2000
_MAX_LINE = 2048
_MAX_HTML = 8 * 1024 * 1024
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _current_file(root: int, path: str) -> Optional[bytes]:
    # Follow a chain of open directories so a concurrent rename cannot redirect the read.
    parent = os.dup(root)
    try:
        parts = path.split("/")
        for part in parts[:-1]:
            child = os.open(part, _DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(parts[-1], flags, dir_fd=parent), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_FILE:
                raise ValueError("Unsupported current file")
            data = stream.read(_MAX_FILE + 1)
            if len(data) > _MAX_FILE:
                raise ValueError("Current file exceeds size limit")
            return data
    except FileNotFoundError:
        return None
    finally:
        os.close(parent)


def _baseline(base: str, encoded: object) -> Optional[bytes]:
    if base == "absent":
        if encoded is not None:
            raise ValueError("Absent baseline cannot include content")
        return None
    if not isinstance(encoded, str) or len(encoded) > _MAX_BASE64:
        raise ValueError("Invalid fixed baseline content")
    data = base64.b64decode(encoded, validate=True)
    if len(data) > _MAX_FILE:
        raise ValueError("Baseline exceeds size limit")
    oid = base[5:]
    # The public worker never opens .git; the issuer captures immutable Git bytes at grant time.
    digest = hashlib.new("sha1" if len(oid) == 40 else "sha256", f"blob {len(data)}\0".encode("ascii") + data)
    if digest.hexdigest() != oid:
        raise ValueError("Baseline object does not match the grant")
    return data


def _source(data: Optional[bytes]) -> str:
    # HtmlDiff reserves NUL and SOH for its internal change markers.
    if data is not None and (b"\0" in data or b"\x01" in data):
        raise ValueError("Unsupported text comparison")
    return "" if data is None else data.decode("utf-8")


def _render(request: bytes) -> bytes:
    if len(request) > _MAX_REQUEST:
        raise ValueError("Oversize renderer request")
    pairs = json.loads(request, object_pairs_hook=tuple)
    if not isinstance(pairs, tuple) or len(pairs) != 4:
        raise ValueError("Invalid renderer request")
    fields = dict(pairs)
    if set(fields) != {"query", "dev", "ino", "before"}:
        raise ValueError("Invalid renderer request")
    query, device, inode = fields["query"], fields["dev"], fields["ino"]
    if (not isinstance(query, str) or len(query) > _MAX_QUERY
            or re.fullmatch(r"[!-~]+", query) is None or "#" in query or "\\" in query
            or type(device) is not int or not 0 <= device < 2**64
            or type(inode) is not int or not 0 < inode < 2**64):
        raise ValueError("Invalid renderer grant")
    target = target_from_query(query)
    if (target.view == "snapshot" or (target.head and target.view != "worktree")
            or (target.base != "absent" and not target.base.startswith("blob:"))):
        raise ValueError("Expected one bound live file")
    before = _baseline(target.base, fields["before"])

    mounts = Path(os.environ.get("SMARTKIT_DIFF_WORKTREES", ""))
    if not mounts.is_absolute():
        raise ValueError("Missing operator worktree mount directory")
    repo = mounts / f"{device}-{inode}"
    # The original repo path is not opened in the renderer's mount namespace.
    root = os.open(repo, _DIRECTORY)
    try:
        info = os.fstat(root)
        if (info.st_dev, info.st_ino) != (device, inode):
            raise ValueError("Worktree binding has changed")
        after = _current_file(root, target.path)
    finally:
        os.close(root)
    if before is None and after is None:
        raise ValueError("Neither comparison side exists")

    old, new = _source(before), _source(after)
    old_lines, new_lines = old.splitlines(), new.splitlines()
    for lines in (old_lines, new_lines):
        if len(lines) > _MAX_LINES or any(len(line) > _MAX_LINE for line in lines):
            raise ValueError("Comparison exceeds line limits")
    newline_note = ("<br />仅换行符或文件末尾换行发生变化。"
                    if old != new and old_lines == new_lines else "")
    title = html.escape(target.path)
    page = difflib.HtmlDiff(tabsize=4, wrapcolumn=120).make_file(
        old_lines, new_lines, fromdesc=title + "<br />评审基线：" + describe(before),
        todesc=title + "<br />当前工作区：" + describe(after) + newline_note,
        context=False, charset="utf-8").strip().encode("utf-8")
    if len(page) > _MAX_HTML:
        raise ValueError("Rendered comparison exceeds output limit")
    return page


def _deadline(signum: int, frame: object) -> None:
    raise TimeoutError("Renderer deadline exceeded")


def main() -> int:
    """Print one complete HTML document, or exit 1 without request diagnostics."""
    try:
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stderr.fileno())
        resource.setrlimit(resource.RLIMIT_AS, (128 * 1024 * 1024, 128 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (2, 3))
        signal.signal(signal.SIGALRM, _deadline)
        signal.signal(signal.SIGXCPU, _deadline)
        signal.setitimer(signal.ITIMER_REAL, 4)
        body = _render(sys.stdin.buffer.read(_MAX_REQUEST + 1))
        sys.stdout.buffer.write(body)
        sys.stdout.buffer.flush()
    except (OSError, ValueError, MemoryError, RecursionError):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
