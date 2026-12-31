"""Shared Setup project and installed plugin fixtures."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def project_config_environment(home: Path) -> dict[str, str]:
    """Give the launcher and its isolated setup process the same isolated data directory."""
    return {'XDG_DATA_HOME': str(home), 'LOCALAPPDATA': str(home)}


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
