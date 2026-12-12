"""Build isolated setup sources without repeatedly committing the whole checkout."""
from __future__ import annotations

import atexit
import hashlib
import json
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def project_config_environment(home: Path) -> dict[str, str]:
    """Give the launcher and its isolated setup process the same user settings."""
    root = home.parent / 'settings'
    settings = root / 'smartkit/config.toml'
    settings.parent.mkdir(parents=True)
    settings.write_text('[project_config]\nhome = ' + json.dumps(str(home)), encoding='utf-8')
    return {'XDG_CONFIG_HOME': str(root), 'LOCALAPPDATA': str(root)}


def write_generated_outputs(session: Path) -> None:
    request = json.loads((session / 'request.json').read_text(encoding='utf-8'))
    declarations = []
    for item in request['generation_requests']:
        outputs = []
        for relative in (item['target'], item['mirror']):
            path = session / 'generated' / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'# generated {path.name}\n', encoding='utf-8')
            outputs.append({'path': relative, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        declarations.append({'id': item['id'], 'outputs': outputs})
    (session / 'generated/.setup-generation.json').write_text(
        json.dumps({'version': 2, 'requests': declarations}), encoding='utf-8',
    )


def copy_plugin_source(destination: Path) -> None:
    shutil.copytree(
        REPO_ROOT,
        destination,
        ignore=shutil.ignore_patterns(
            '.git', '.worktrees', '.venv', '.playwright-mcp', '.superpowers',
            '.idea', '.vscode', '__pycache__', '*.pyc', '*.log',
        ),
    )


def _git(directory: Path, *arguments: str) -> None:
    # Host autocrlf defaults must not rewrite cloned fixture bytes.
    subprocess.run(
        ('git', '-c', 'core.autocrlf=false', '-C', str(directory), *arguments),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


@lru_cache(maxsize=1)
def _source_repository() -> Path:
    temporary = tempfile.TemporaryDirectory(prefix='smartkit-setup-source-')
    atexit.register(temporary.cleanup)
    source = Path(temporary.name) / 'source'
    copy_plugin_source(source)
    _git(source, 'init', '--quiet')
    _git(source, 'checkout', '--quiet', '-b', 'master')
    _git(source, 'config', 'user.email', 'test@example.invalid')
    _git(source, 'config', 'user.name', 'Setup Test')
    _git(source, 'add', '.')
    _git(source, 'commit', '--quiet', '-m', 'setup test source')
    # Pack once so Windows clones copy a few files instead of every loose object.
    _git(source, 'repack', '-a', '-d', '-q')
    return source


def make_origin(root: Path) -> tuple[Path, Path]:
    """Give each case independent Git objects, refs, and mutable source files."""
    origin = root / 'origin.git'
    work = root / 'origin-work'
    source = _source_repository()
    _git(root, 'clone', '--bare', '--quiet', '--no-hardlinks', str(source), str(origin))
    _git(root, 'clone', '--quiet', '--no-hardlinks', str(origin), str(work))
    _git(work, 'remote', 'set-url', 'origin', origin.as_uri())
    _git(work, 'config', 'user.email', 'test@example.invalid')
    _git(work, 'config', 'user.name', 'Setup Test')
    return origin, work
