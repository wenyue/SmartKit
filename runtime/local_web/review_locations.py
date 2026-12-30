"""Cache comparison locators for an already authenticated owner."""

from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
from threading import BoundedSemaphore
import time
from typing import Dict, Iterator, Optional, Sequence, Tuple

from project_state.models import Harness

from . import artifacts, preview_paths, preview_trust
from .apps.comparisons import LiveFileTooLarge, Target, pin_baseline, read_comparison, target_from_query
from .apps.diff import published_destination, published_snapshot, render_unavailable
from .apps.diff_html import content_id
from .apps.presentation import page
from .config import LocalWebConfig


ROUTE = re.compile(r"/diff/(artifact-[0-9a-f]{32})\.([0-9a-f]{64})")
_NAME = "comparison.json"
_TIMEOUT = 5
_MAX_RECORD = 900 * 1024
_RENDER_SLOTS = BoundedSemaphore(8)
MAX_FILE = 256 * 1024
MAX_HTML = 8 * 1024 * 1024
FILE_LIMIT_MESSAGE = f"源文件超过每侧 {MAX_FILE // 1024} KiB 的预览上限。"


def _seal(identity: str, settings: LocalWebConfig) -> str:
    # Distinguish CLI-issued comparison records from arbitrary captured artifacts.
    return hmac.new(settings.proxy_token, b"review-location:" + identity.encode("ascii"), hashlib.sha256).hexdigest()


def _render_in_worker(query: str, device: int, inode: int, before: Optional[str], **location: object) -> bytes:
    deadline = time.monotonic() + _TIMEOUT
    request = json.dumps({"query": query, "dev": device, "ino": inode, "before": before, **location}).encode("ascii")
    # The bounded input file cannot stall the parent waiting for the child to read a pipe.
    with tempfile.TemporaryFile() as input_file, selectors.DefaultSelector() as selector:
        input_file.write(request)
        input_file.seek(0)
        with subprocess.Popen([sys.executable, "-B", "-m", "local_web.review_render"], stdin=input_file,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
                              cwd=Path(__file__).resolve().parents[1]) as worker:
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
                    chunk = os.read(stream.fileno(), min(65536, MAX_HTML + 1 - len(output)))
                    if not chunk:
                        break
                    output.extend(chunk)
                    if len(output) > MAX_HTML:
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


def _encode(data: Optional[bytes]) -> Optional[str]:
    if data is None:
        return None
    if len(data) > MAX_FILE:
        raise ValueError("Comparison exceeds the review file size limit")
    return base64.b64encode(data).decode("ascii")


def _paths(target: Target) -> Tuple[str, ...]:
    return (target.path, target.base_path) if target.base_path else (target.path,)


@contextmanager
def _checkout(repo: Path, access: preview_trust.PreviewAccess, *,
              files: Sequence[str] = ()) -> Iterator[Tuple[Path, int, int]]:
    root = access.root_for(repo, files=files)
    with preview_paths.directory(root) as anchor:
        with preview_paths.subdirectory(anchor, repo.relative_to(root).parts) as checkout:
            yield root, anchor, checkout


def allow_checkout(repo: Path, access: preview_trust.PreviewAccess) -> None:
    with _checkout(repo, access):
        pass


def capture(target: Target, access: preview_trust.PreviewAccess) -> Tuple[Target, dict]:
    paths = _paths(target)
    with _checkout(target.repo, access, files=paths) as (root, anchor, checkout):
        identity = preview_paths.identity(checkout)
        target = pin_baseline(target, checkout_fd=checkout)
        record: Dict[str, object] = {"query": target.query()}
        try:
            comparison = read_comparison(target, checkout_fd=checkout, limit=MAX_FILE)
        except LiveFileTooLarge as error:
            # The worker reopens the live path on every request, even after it shrinks.
            record["before"] = _encode(error.before)
        except preview_paths.FileTooLarge:
            if not target.head:
                raise
            record["too_large"] = True
        else:
            record["before"] = _encode(comparison.before)
            if target.view == "snapshot":
                record["after"] = _encode(comparison.after)
        if target.view != "snapshot" and "before" in record:
            fixed = published_snapshot(target, checkout_fd=checkout, limit=MAX_FILE)
            if fixed is not None:
                record["published_id"] = content_id(fixed.after)
            record.update(root=str(root), anchor=preview_paths.identity(anchor), checkout=identity,
                          harness=access.harness, trust_config=str(access.config_path) if access.config_path else None)
            # Pinning a staged change can drop the rename source from the public query.
            if len(paths) == 2 and target.base_path is None:
                record["source_path"] = paths[1]
        current = target.repo.stat()
        if identity != (current.st_dev, current.st_ino):
            raise ValueError("The worktree changed during review link generation")
        return target, record


def issue(target: Target, targets: Sequence[Target], settings: LocalWebConfig,
          captures: Dict[Target, dict]) -> str:
    if len(targets) > 1:
        record = {"choices": [(str(choice.repo), issue(choice, (choice,), settings, captures)) for choice in targets]}
    elif not targets:
        record = {"query": target.query(), "unavailable": True}
    else:
        record = captures[target]
    content = json.dumps(record).encode("ascii")
    if len(content) > _MAX_RECORD:
        raise ValueError("Review location exceeds the cache record limit")
    artifact = artifacts.create_artifact({_NAME: content})
    return f"{settings.base_url}/diff/{artifact.id}.{_seal(artifact.id, settings)}"


def render(identity: str, signature: str, settings: LocalWebConfig) -> bytes:
    if not hmac.compare_digest(_seal(identity, settings), signature):
        raise FileNotFoundError("Review location is unknown")
    artifact = artifacts.load_artifact(identity, confined=True)
    if artifact is None or time.time() >= artifact.expires_at:
        raise FileNotFoundError("Review location has expired or is unavailable")
    record = json.loads(artifacts.read_file(artifact.files[_NAME], limit=_MAX_RECORD, confined=True))
    if "choices" in record:
        items = "".join('<li><a href="' + html.escape(url, quote=True) + '">' + html.escape(label) + "</a></li>"
                        for label, url in record["choices"])
        return page("选择工作区", "<h1>选择工作区</h1><ul>" + items + "</ul>", label="文件对比")
    if record.get("too_large"):
        target = target_from_query(record["query"])
        github = published_destination(target.fields()) if target.view == "snapshot" else None
        return render_unavailable(target.fields(), FILE_LIMIT_MESSAGE, github)
    if record.get("unavailable"):
        return render_unavailable(target_from_query(record["query"]).fields(), "本地比较不可用。")
    if "after" not in record:
        # A shared service may have started under another Harness. Never read a path
        # supplied by a locator. Resolve the user's settings independently here.
        harness = Harness(record["harness"]) if record.get("harness") is not None else None
        access = preview_trust.access(settings.preview_roots, harness)
        if record.get("trust_config") != (str(access.config_path) if access.config_path else None):
            raise ValueError("Review and service configuration directories differ")
        target = target_from_query(record["query"])
        paths = (target.path, record["source_path"]) if "source_path" in record else _paths(target)
        access.root_for(target.repo, files=paths, anchor=Path(record["root"]))
    if not _RENDER_SLOTS.acquire(blocking=False):
        raise ValueError("Review rendering is busy")
    try:
        return _render_in_worker(record["query"], *record.get("checkout", (0, 0)), record["before"],
                                 **{name: record[name] for name in ("root", "anchor", "after", "published_id")
                                    if name in record})
    finally:
        _RENDER_SLOTS.release()
