"""Inspect CodeGraph installation, project index, and existing service without starting it."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from time import monotonic
from typing import BinaryIO


# An edit can reach the CLI or the watcher before the index catches up.
_SYNC_RETRY_DELAYS = (1, 2)
_SYNC_MARKERS = ('**Auto-sync disabled:**', '**Auto-sync recovering:**', '**Pending sync:**', '**Pending resolution:**')
_PENDING_REFS = 'index has unresolved references; synchronize CodeGraph'
_PENDING_CHANGES = 'index has pending changes; synchronize CodeGraph'


# The private probe distinguishes a responding watcher from transport failures.
_SYNC_NOT_READY = 3


class _SyncNotReady(ValueError):
    def __init__(self, message: str, detail: str):
        super().__init__(f'{message}: {detail}' if detail else message)


@dataclass(frozen=True)
class Readiness:
    ready: bool
    message: str


def run_command(arguments: list[str], target: Path, timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(
        arguments, cwd=target, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
        timeout=timeout, check=False,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
    )


def index_status(target: Path, executable: str, *, timeout: float = 15) -> dict:
    result = run_command([executable, 'status', str(target), '--json'], target, timeout)
    if result.returncode:
        raise ValueError('index status failed: ' + result.stderr.strip()[-1000:])
    status = json.loads(result.stdout)
    if not isinstance(status, dict) or status.get('initialized') is not True:
        raise ValueError('project index is not initialized')
    project_path = status.get('projectPath')
    if not isinstance(project_path, str) or not project_path:
        raise ValueError('index status has no valid project path')
    if Path(project_path).resolve() != target.resolve():
        raise ValueError('index belongs to another project')
    return status


def index_problem(status: dict) -> str:
    index = status.get('index')
    if not isinstance(index, dict) or index.get('state') != 'complete':
        return 'index is incomplete; complete CodeGraph indexing'
    if index.get('reindexRecommended'):
        return 'index needs rebuilding with the installed CodeGraph version'
    if status.get('worktreeMismatch'):
        return 'index belongs to another Git worktree'
    refs = index.get('pendingRefs')
    changes = status.get('pendingChanges')
    if not isinstance(changes, dict):
        raise ValueError('invalid CodeGraph pendingChanges')
    counts = [changes.get(key) for key in ('added', 'modified', 'removed')]
    if any(type(count) is not int or count < 0 for count in (refs, *counts)):
        raise ValueError('invalid CodeGraph pending counters')
    if refs:
        return _PENDING_REFS
    if any(counts):
        return _PENDING_CHANGES
    return ''


def _rpc(reader: BinaryIO, writer: BinaryIO, identity: int, method: str, params: dict) -> dict:
    writer.write((json.dumps({'jsonrpc': '2.0', 'id': identity, 'method': method, 'params': params}) + '\n').encode())
    writer.flush()
    for _ in range(64):
        line = reader.readline(1_048_577)
        if not line or len(line) > 1_048_576:
            raise ValueError('CodeGraph closed its connection or exceeded the response limit')
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError('invalid CodeGraph response')
        if value.get('id') == identity:
            if 'error' in value or not isinstance(value.get('result'), dict):
                raise ValueError('CodeGraph request failed: ' + str(value.get('error', 'invalid result')))
            return value['result']
    raise ValueError('CodeGraph did not answer the health request')


def verify_health(reader: BinaryIO, writer: BinaryIO, target: Path) -> None:
    _rpc(reader, writer, 1, 'initialize', {
        'protocolVersion': '2024-11-05', 'capabilities': {},
        'clientInfo': {'name': 'smartkit-readiness', 'version': '1'},
        'rootUri': target.resolve().as_uri(),
    })
    writer.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    writer.flush()
    for request_id, delay in enumerate((0, *_SYNC_RETRY_DELAYS), start=2):
        if delay:
            time.sleep(delay)
        text = _health_status(reader, writer, target, request_id)
        marker = next((item for item in _SYNC_MARKERS if item in text), None)
        if marker is None:
            return
        lines = text.split(marker, 1)[1].splitlines()
        detail = next((line.strip('- ') for line in lines if line.strip()), '')[:500]
        if marker == '**Auto-sync disabled:**':
            raise _SyncNotReady('CodeGraph automatic synchronization is disabled', detail)
    raise _SyncNotReady('CodeGraph automatic synchronization is still pending', detail)


def _health_status(reader: BinaryIO, writer: BinaryIO, target: Path, request_id: int) -> str:
    result = _rpc(reader, writer, request_id, 'tools/call', {
        'name': 'codegraph_status', 'arguments': {'projectPath': str(target.resolve())},
    })
    if result.get('isError'):
        raise ValueError('CodeGraph health tool failed')
    content = result.get('content')
    if not isinstance(content, list):
        raise ValueError('CodeGraph health response has no content')
    text = '\n'.join(str(item.get('text', '')) for item in content if isinstance(item, dict))
    if '**CodeGraph Status**' not in text:
        raise ValueError('CodeGraph returned an unexpected health response')
    return text


def _probe(target: Path) -> None:
    """Connect only to an existing local daemon; the parent bounds all blocking I/O."""
    record_path = target / '.codegraph/daemon.pid'
    if record_path.is_symlink() or record_path.stat().st_size > 4096:
        raise ValueError('unsafe CodeGraph daemon record')
    record = json.loads(record_path.read_text(encoding='utf-8'))
    endpoint = record.get('socketPath') if isinstance(record, dict) else None
    if not isinstance(endpoint, str):
        raise ValueError('CodeGraph daemon endpoint is missing')
    if os.name == 'nt':
        if not re.fullmatch(r'\\\\\.\\pipe\\codegraph-[0-9a-f]{16}', endpoint):
            raise ValueError('CodeGraph daemon endpoint is not a local CodeGraph pipe')
        with open(endpoint, 'r+b', buffering=0) as connection:
            _verify_daemon(connection, connection, target, record)
    else:
        import tempfile
        allowed = (target / '.codegraph/daemon.sock', Path(tempfile.gettempdir()) / Path(endpoint).name)
        if Path(endpoint) not in allowed or not re.fullmatch(r'(daemon|codegraph-[0-9a-f]{16})\.sock', Path(endpoint).name):
            raise ValueError('CodeGraph daemon endpoint is not a local CodeGraph socket')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            # CodeGraph may spend eight seconds measuring pending changes.
            connection.settimeout(10)
            connection.connect(endpoint)
            with connection.makefile('rwb', buffering=0) as stream:
                _verify_daemon(stream, stream, target, record)


def _verify_daemon(reader: BinaryIO, writer: BinaryIO, target: Path, record: dict) -> None:
    hello = json.loads(reader.readline(4097))
    pid = record.get('pid')
    if type(pid) is not int or pid <= 0 or not isinstance(hello, dict) or hello.get('pid') != pid or hello.get('protocol') != 1:
        raise ValueError('CodeGraph daemon identity does not match its record')
    verify_health(reader, writer, target)


def check(target: Path) -> Readiness:
    """Read current installation, index and live MCP health; never install or start."""
    target = target.resolve()
    executable = shutil.which('codegraph')
    if executable is None:
        return Readiness(False, 'CodeGraph is not installed or is not on PATH')
    if not (target / '.codegraph/codegraph.db').is_file():
        return Readiness(False, 'CodeGraph index is not initialized in this working tree')
    try:
        # All retries share the original Hook budget, including the daemon probe.
        deadline = monotonic() + 20
        problem = index_problem(index_status(target, executable))
        for delay in _SYNC_RETRY_DELAYS:
            if problem not in (_PENDING_REFS, _PENDING_CHANGES) or deadline - monotonic() <= delay:
                break
            time.sleep(delay)
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            problem = index_problem(index_status(target, executable, timeout=min(15, remaining)))
        if problem:
            return Readiness(False, problem)
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired('CodeGraph readiness check', 20)
        # A separate bounded process prevents an unresponsive Windows named pipe
        # from pinning a Hook thread; it only connects and cannot launch a daemon.
        result = run_command([sys.executable, str(Path(__file__).resolve()), '_probe', '--target', str(target)], target, min(12, remaining))
        if result.returncode == _SYNC_NOT_READY:
            return Readiness(False, result.stderr.strip()[-1500:])
        if result.returncode:
            return Readiness(False, 'CodeGraph is stopped or unhealthy: ' + result.stderr.strip()[-1500:])
        return Readiness(True, 'CodeGraph index is complete and its project MCP service responds')
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return Readiness(False, 'CodeGraph readiness could not be verified: ' + str(error))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('check', '_probe'))
    parser.add_argument('--target', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.operation == '_probe':
            _probe(args.target)
            return 0
        result = check(args.target)
        print(json.dumps(asdict(result)))
        return 0 if result.ready else 1
    except _SyncNotReady as error:
        print(str(error), file=sys.stderr)
        return _SYNC_NOT_READY
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
