"""Coordinate one authenticated local host, independently of request handling."""
from __future__ import annotations

import contextlib
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
from typing import TYPE_CHECKING, Dict, Iterator, Optional
import urllib.request
from urllib.parse import quote

from hook_language import text
from . import HOST, SERVICE_SCHEMA, config
from . import artifacts
from .installation import identity_changed, installation_identity, InstallationObservation
from .storage import prepare_cache, prepare_state, read_json, redirected, state_dir, write_json, file_lock
from .apps.status import hook_page_links, record_project

if TYPE_CHECKING:
    from .http_server import WebServer

START_TIMEOUT = 60.0
CLEANUP_INTERVAL = 60.0
PLUGIN_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_MANIFEST = PLUGIN_ROOT / ".claude-plugin/plugin.json"
_SEMVER = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)


def _version_key(value: object) -> tuple:
    """Order SemVer releases and prereleases; build metadata has no precedence."""
    if not isinstance(value, str) or _SEMVER.fullmatch(value) is None:
        raise ValueError("local host plugin version must be a semantic version")
    release, _, prerelease = value.split("+", 1)[0].partition("-")
    identifiers = tuple((0, int(part)) if part.isdigit() else (1, part)
                        for part in prerelease.split(".") if part)
    return tuple(int(part) for part in release.split(".")), not prerelease, identifiers


def _installed_version() -> str:
    manifest = read_json(PLUGIN_MANIFEST)
    version = manifest.get("version") if isinstance(manifest, dict) else None
    _version_key(version)
    return version


def load_state() -> Optional[dict]:
    try:
        state = read_json(state_dir() / "service.json")
    except FileNotFoundError:
        return None
    if (not isinstance(state, dict) or set(state) != {"schema", "port", "key", "mode", "pid"}
            or state["schema"] != SERVICE_SCHEMA or type(state["port"]) is not int or not 1 <= state["port"] <= 65535
            or not isinstance(state["key"], str) or len(state["key"]) != 64
            or any(c not in "0123456789abcdef" for c in state["key"])
            or state["mode"] not in ("applications", "previews")
            or type(state["pid"]) is not int or state["pid"] < 0):
        raise ValueError("invalid local host state; preserve service.json for diagnosis")
    return state


@contextlib.contextmanager
def start_lock(*, deadline: Optional[float] = None) -> Iterator[None]:
    with file_lock(prepare_state() / "start.lock", deadline=(
            time.monotonic() + START_TIMEOUT if deadline is None else deadline)):
        yield


def service_info(state: dict, running: Optional[dict] = None) -> dict:
    running = state if running is None else running
    origin = config.loopback_origin(state["port"])
    return {"origin": origin, "pid": running["pid"], "mode": running["mode"],
            "plugin_version": running.get("plugin_version"),
            "plugin_identity": running.get("plugin_identity"),
            "apps": {feature: origin + "/" + feature + "/?key=" + state["key"]
                     for feature in ("readiness", "setup")}}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def health(state: dict) -> Optional[dict]:
    request = urllib.request.Request(config.loopback_origin(state["port"]) + "/api/service/health",
                                     headers={"Authorization": "Bearer " + state["key"]})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=0.4) as response:
            value = json.loads(response.read(8192).decode("utf-8"))
        if (isinstance(value, dict) and value.get("schema") == SERVICE_SCHEMA
                and value.get("artifact_cache_schema") == artifacts.SCHEMA
                and type(value.get("pid")) is int and value["pid"] > 0
                and value.get("mode") in ("applications", "previews")):
            return value
    except (OSError, ValueError):
        return None
    return None


def port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if os.name == "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
        return True


def startup_state(port: int) -> Optional[dict]:
    """Keep the sole service record until its previous listener has released the port."""
    state = load_state()
    if state and state["port"] != port:
        if not port_available(state["port"]):
            raise OSError(f"previous local host port {state['port']} is occupied; "
                          "run stop for the verified service, or release the old port if another program owns it")
        return None
    return state


def ensure_service(mode: str = "applications", *, session_start: bool = False, port: Optional[int] = None) -> dict:
    """Return a verified loopback host; an unknown port owner is never stopped.

    Native failures may leave a child host running, but never return an unverified
    URL. Replace an older or outdated authenticated installation while retaining
    its credential. Reuse newer compatible peers. Invalid versions fail before
    replacement. Preview callers cannot downgrade an application host.
    """
    if mode not in ("applications", "previews"):
        raise ValueError("unknown local host mode")
    if port is None:
        port = config.load().port
    deadline = time.monotonic() + START_TIMEOUT
    with start_lock(deadline=deadline):
        required_version = _version_key(_installed_version())
        observation = InstallationObservation.read(PLUGIN_ROOT) if session_start else None
        prepare_cache()
        state = startup_state(port)
        running = health(state) if state else None
        if running:
            state["pid"] = running["pid"]
            running_version = _version_key(running["plugin_version"]) if "plugin_version" in running else None
            same_version_update = (observation is not None and running_version == required_version
                                   and _same_version_update(running, observation))
            replacing = running_version is None or running_version < required_version or same_version_update
            if session_start and replacing:
                state["mode"] = running["mode"]
            else:
                state["mode"] = ("applications" if "applications" in (mode, state["mode"], running["mode"])
                                 else "previews")
            if replacing:
                _stop_owned(state, running, deadline=min(deadline, time.monotonic() + 4))
                state["pid"] = 0
            else:
                write_json(state_dir() / "service.json", state)
                while running["mode"] != state["mode"]:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("local host did not activate permanent applications")
                    time.sleep(0.05)
                    running = health(state)
                    if running is None:
                        raise OSError("local host stopped during mode activation")
                if observation is not None:
                    observation.save()
                return service_info(state, running)
        elif state is None or state["pid"] != 0:
            state = {"schema": SERVICE_SCHEMA, "port": port, "key": secrets.token_hex(32), "mode": mode, "pid": 0}
        elif mode == "applications" and not session_start:
            state["mode"] = mode
        if not port_available(port):
            raise OSError(f"{HOST}:{port} is occupied by an unverified process; it was not stopped")
        if time.monotonic() >= deadline:
            raise TimeoutError("local host startup deadline expired")
        write_json(state_dir() / "service.json", state)
        log_path = state_dir() / "server.log"
        if redirected(log_path):
            raise ValueError("local host log redirects")
        descriptor = os.open(str(log_path), os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "wb") as log:
            options = {"start_new_session": True} if os.name != "nt" else {
                "creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
            process = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("__main__.py")), "serve"],
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       cwd=str(state_dir()), close_fds=True, **options)
        try:
            while time.monotonic() < deadline:
                current = load_state()
                running = health(current) if current else None
                if (running and running["pid"] == process.pid and "plugin_version" in running
                        and _version_key(running["plugin_version"]) >= required_version
                        and (observation is None or running.get("plugin_identity") == observation.identity)):
                    current["pid"] = running["pid"]
                    break
                if process.poll() is not None:
                    raise OSError("SmartKit local host startup failed; inspect " + str(log_path))
                time.sleep(0.05)
            else:
                raise TimeoutError("SmartKit local host startup timed out; inspect " + str(log_path))
        except BaseException as startup_error:
            # Only our child is eligible for cleanup after any readiness failure or cancellation.
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired as stop_error:
                    threading.Thread(target=process.wait, daemon=True).start()
                    raise TimeoutError("local host startup failed and its child did not stop; inspect " + str(log_path)) from stop_error
            # A zero PID keeps the verified credential and mode available for a startup retry.
            try:
                write_json(state_dir() / "service.json", state)
            except (OSError, ValueError) as state_error:
                raise OSError("local host startup failed and pending state could not be restored: "
                              + str(state_error)) from startup_error
            raise
        threading.Thread(target=process.wait, daemon=True).start()
        if observation is not None:
            observation.save()
        return service_info(current, running)


def _same_version_update(running: dict, observation: InstallationObservation) -> bool:
    served = running.get("plugin_identity")
    if served == observation.identity:
        return False
    if served is None:
        # A host started before identity reporting needs a single replacement.
        return True
    if running.get("plugin_root") == observation.source:
        return identity_changed(served, observation.identity)
    return identity_changed(observation.previous, observation.identity)


def cleanup_artifacts() -> None:
    artifacts.cleanup_expired()


def _maintain_artifacts(stopped: threading.Event, logger: logging.Logger) -> None:
    """Own periodic maintenance independently of host readiness and request handling."""
    while not stopped.is_set():
        try:
            cleanup_artifacts()
        except (OSError, ValueError):
            logger.exception("Artifact cleanup failed; prior removals may remain effective")
        if stopped.wait(CLEANUP_INTERVAL):
            return


def publish_artifact(identity: str) -> Dict[str, str]:
    """Publish declared files without renewing expiry; failed delivery retains the group."""
    settings = config.load()
    ensure_service(port=settings.port)
    artifact = artifacts.mark_published(identity)
    return {name: settings.link_base_url + "/preview/" + identity + "/" + quote(name, safe="/")
            for name, entry in artifact.files.items() if entry.public}


def stop_service() -> bool:
    """Stop only a live authenticated instance; an unknown port owner remains untouched."""
    with start_lock():
        state = load_state()
        running = health(state) if state else None
        if not running:
            if not port_available(state["port"] if state else config.load().port):
                raise OSError("refusing to stop an unverified process on the local host port")
            return False
        _stop_owned(state, running, deadline=time.monotonic() + 4)
        (state_dir() / "service.json").unlink()
        return True


def _stop_owned(state: dict, running: dict, *, deadline: float) -> None:
    """Stop an authenticated peer while the caller holds the startup lock."""
    if time.monotonic() >= deadline:
        raise TimeoutError("local host stop deadline expired")
    try:
        os.kill(running["pid"], signal.SIGTERM)
    except ProcessLookupError:
        # The authenticated peer may exit between its health response and SIGTERM.
        pass
    # A missed health response alone does not prove the listener has closed.
    while health(state) is not None or not port_available(state["port"]):
        if time.monotonic() >= deadline:
            raise TimeoutError("verified local host did not release its port")
        time.sleep(0.05)


def serve(*, login: bool = False) -> None:
    from .http_server import WebServer, WebHandler

    plugin_version = _installed_version()
    plugin_identity = installation_identity(PLUGIN_ROOT)
    with contextlib.ExitStack() as sockets:
        # ensure holds the startup lock for its child. A foreground login owns
        # the same lock until its socket is bound and its PID has been recorded.
        with start_lock() if login else contextlib.nullcontext():
            port = config.load().port
            if login:
                state = startup_state(port)
                if state and health(state):
                    return
                if not port_available(port):
                    raise OSError(f"{HOST}:{port} is occupied by an unverified process")
                if state is None or state["pid"] != 0:
                    state = {"schema": SERVICE_SCHEMA, "port": port, "key": secrets.token_hex(32),
                             "mode": "applications", "pid": 0}
                state["mode"] = "applications"
            else:
                state = load_state()
                if state is None or state["port"] != port:
                    raise ValueError("start the local host through ensure on the configured port")

            server = sockets.enter_context(WebServer((HOST, port), WebHandler))
            state["pid"] = os.getpid()
            write_json(state_dir() / "service.json", state)
        server.web_state = state
        # Installation details are fixed at start and stay outside the persisted state schema.
        server.plugin_version = plugin_version
        server.plugin_identity = plugin_identity
        server.plugin_root = os.path.normcase(str(PLUGIN_ROOT))
        _serve_requests(server, state)


def _serve_requests(server: "WebServer", state: dict) -> None:
    logger = logging.getLogger("smartkit.local_web")
    handler = RotatingFileHandler(str(state_dir() / "requests.log"), maxBytes=131072, backupCount=1, encoding="utf-8")
    logger.addHandler(handler)
    maintenance_stopped = threading.Event()
    try:
        server.timeout = 0.5
        stopping = False

        def stop(signum: int, frame: object) -> None:
            nonlocal stopping
            stopping = True

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        started = time.monotonic()
        # The daemon shares the process lifetime. Stopping may leave an expired
        # group partially removed, as with any interrupted explicit cleanup.
        threading.Thread(target=_maintain_artifacts, args=(maintenance_stopped, logger),
                         name="smartkit-artifact-maintenance", daemon=True).start()
        while not stopping:
            current = load_state()
            if current is None or current["key"] != state["key"] or current["pid"] != os.getpid():
                raise ValueError("local host state changed unexpectedly")
            state["mode"] = current["mode"]
            if (state["mode"] == "previews" and time.monotonic() - started > 10
                    and not artifacts.has_unexpired_artifacts(time.time())):
                break
            server.handle_request()
    finally:
        maintenance_stopped.set()
        logger.removeHandler(handler)
        handler.close()


def hook_project(harness: str) -> str:
    content = sys.stdin.read()
    payload = json.loads(content) if content.strip() else {}
    if not isinstance(payload, dict):
        raise ValueError("hook input must be a JSON object")
    project = payload.get("cwd") or payload.get("project_dir") or payload.get("workspaceRoot")
    if project is None and isinstance(payload.get("workspace_roots"), list) and payload["workspace_roots"]:
        project = payload["workspace_roots"][0]
    if project is not None and not isinstance(project, str):
        raise ValueError("hook project path must be a string")
    target = Path(project) if project else Path.cwd()
    record_project(target, harness)
    settings = config.load()
    info = ensure_service(session_start=True, port=settings.port)
    if info["mode"] != "applications":
        return ""
    apps = ({feature: settings.base_url + "/" + feature + "/" for feature in info["apps"]}
            if settings.proxy_token else info["apps"])
    links = hook_page_links(target, harness, apps)
    if not links:
        return ""
    if settings.proxy_token:
        intro = text("These read-only status pages require owner authentication. Viewing them runs no repairs.",
                     "这些只读状态页需要主人身份验证，查看详情不会执行修复。")
    else:
        intro = text("These read-only status pages are private to this computer. Viewing them runs no repairs.",
                     "这些是本机私有的只读状态页，查看详情不会执行修复。")
    return intro + "\n" + "\n".join(
        "- [" + title + "](" + url + ")" for title, url in links.items())
