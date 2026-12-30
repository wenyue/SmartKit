"""Render one owner review comparison in a bounded POSIX subprocess."""
from __future__ import annotations

import base64
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import signal
import sys
from typing import Optional

from . import preview_paths
from .apps.comparisons import target_from_query
from .apps.diff import published_destination, render_unavailable
from .apps.diff_html import DiffLimitExceeded, content_id, render
from .review_locations import FILE_LIMIT_MESSAGE, MAX_FILE, MAX_HTML


_MAX_BASE64 = 4 * ((MAX_FILE + 2) // 3)
_MAX_QUERY = 32768 - len("/diff/html?")
_MAX_REQUEST = 900 * 1024
_MAX_SOURCE_LINES = 20000
_MAX_DISPLAY_LINES = 2000
_MAX_LINE = 2048


def _baseline(base: str, encoded: object) -> Optional[bytes]:
    if base == "absent":
        if encoded is not None:
            raise ValueError("Absent baseline cannot include content")
        return None
    if not isinstance(encoded, str) or len(encoded) > _MAX_BASE64:
        raise ValueError("Invalid fixed baseline content")
    data = base64.b64decode(encoded, validate=True)
    if len(data) > MAX_FILE:
        raise ValueError("Baseline exceeds size limit")
    oid = base[5:]
    # The worker never opens .git; the CLI captures immutable Git bytes when creating the locator.
    digest = hashlib.new("sha1" if len(oid) == 40 else "sha256", f"blob {len(data)}\0".encode("ascii") + data)
    if digest.hexdigest() != oid:
        raise ValueError("Baseline object does not match the location")
    return data


def _check_source(data: Optional[bytes]) -> None:
    if data is None:
        return
    if b"\0" in data or b"\x01" in data:
        raise ValueError("Unsupported text comparison")
    lines = data.decode("utf-8").splitlines()
    if len(lines) > _MAX_SOURCE_LINES:
        raise DiffLimitExceeded(f"源文件超过 {_MAX_SOURCE_LINES} 行的预览上限。")
    if any(len(line) > _MAX_LINE for line in lines):
        raise DiffLimitExceeded(f"源文件中有单行超过 {_MAX_LINE} 个字符的预览上限。")


def _render(request: bytes) -> bytes:
    if len(request) > _MAX_REQUEST:
        raise ValueError("Oversize renderer request")
    pairs = json.loads(request, object_pairs_hook=tuple)
    if not isinstance(pairs, tuple) or len(pairs) not in (5, 6, 7):
        raise ValueError("Invalid renderer request")
    fields = dict(pairs)
    published_id = fields.pop("published_id", None)
    if published_id is not None and ("after" in fields or not isinstance(published_id, str)
                                     or not re.fullmatch(r"absent|[a-f0-9]{64}", published_id)):
        raise ValueError("Invalid published content identifier")
    if set(fields) not in ({"query", "dev", "ino", "before", "after"},
                           {"query", "dev", "ino", "before", "root", "anchor"}):
        raise ValueError("Invalid renderer request")
    query, device, inode = fields["query"], fields["dev"], fields["ino"]
    if (not isinstance(query, str) or len(query) > _MAX_QUERY
            or re.fullmatch(r"[!-~]+", query) is None or "#" in query or "\\" in query
            or type(device) is not int or not 0 <= device < 2**64
            or type(inode) is not int or not 0 <= inode < 2**64):
        raise ValueError("Invalid renderer location")
    target = target_from_query(query)
    if ((target.view == "snapshot") != ("after" in fields) or (target.head and target.view == "auto")
            or (target.base != "absent" and not target.base.startswith("blob:"))):
        raise ValueError("Expected one bound live file")
    before = _baseline(target.base, fields["before"])

    if target.view == "snapshot":
        encoded = fields["after"]
        if encoded is not None and (not isinstance(encoded, str) or len(encoded) > _MAX_BASE64):
            raise ValueError("Invalid fixed file")
        after = None if encoded is None else base64.b64decode(encoded, validate=True)
        if after is not None and len(after) > MAX_FILE:
            raise ValueError("Fixed file exceeds size limit")
    else:
        root = Path(fields["root"])
        with preview_paths.directory(root) as anchor:
            if list(preview_paths.identity(anchor)) != fields["anchor"]:
                raise ValueError("Review root identity has changed")
            with preview_paths.subdirectory(anchor, target.repo.relative_to(root).parts) as checkout:
                if preview_paths.identity(checkout) != (device, inode):
                    raise ValueError("Worktree identity has changed")
                try:
                    after = preview_paths.read_file(checkout, target.path.split("/"), MAX_FILE)
                except FileNotFoundError:
                    after = None
                except preview_paths.FileTooLarge:
                    return render_unavailable(target.fields(), FILE_LIMIT_MESSAGE)
    if before is None and after is None:
        raise ValueError("Neither comparison side exists")

    github = None
    if target.view == "snapshot" or published_id == content_id(after):
        github = published_destination(replace(target, view="snapshot").fields())
    try:
        _check_source(before)
        _check_source(after)
        page = render(target.path, before, after, "固定 PR head" if target.view == "snapshot" else "当前工作区",
                      github=github, max_lines=_MAX_DISPLAY_LINES)
        if len(page) > MAX_HTML:
            raise DiffLimitExceeded(f"生成的比较页面超过 {MAX_HTML // 1024**2} MiB 的预览上限。")
        return page
    except DiffLimitExceeded as error:
        return render_unavailable(target.fields(), str(error), github)
    except (TimeoutError, MemoryError, RecursionError):
        return render_unavailable(target.fields(), "生成比较页面超出了预览服务的计算资源限制。", github)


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
