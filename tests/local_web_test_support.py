"""Run the real local host on a private test origin, including child processes."""
import json
import os
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'
sys.path.insert(0, str(RUNTIME))
import local_web
from local_web import config, service


def isolate_local_web(test: unittest.TestCase, directory: Path) -> Path:
    """Patch parent modules and CLI children to use one disposable origin.

    Register server shutdown afterward so it precedes origin restoration.
    """
    with socket.socket() as candidate:
        candidate.bind((local_web.HOST, 0))
        port = candidate.getsockname()[1]
    env = patch.dict(os.environ, {'XDG_CONFIG_HOME': str(directory / 'config'),
                                  'LOCALAPPDATA': str(directory / 'local')})
    env.start()
    test.addCleanup(env.stop)
    path = config.load().path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'[local_web]\nport = {port}\n', encoding='utf-8')
    entry = directory / 'local_web_cli' / '__main__.py'
    entry.parent.mkdir()
    manifest = directory / 'plugin.json'
    manifest.write_text(json.dumps({'version': '1.2.21'}), encoding='utf-8')
    # ensure/serve relaunch this entry with the same config and temporary installation.
    entry.write_text(
        'import sys\n'
        f'sys.path.insert(0, {str(RUNTIME)!r})\n'
        'from local_web import service\n'
        'service.__file__ = __file__\n'
        'from pathlib import Path\n'
        f'service.PLUGIN_ROOT = Path({str(directory)!r})\n'
        f'service.PLUGIN_MANIFEST = Path({str(manifest)!r})\n'
        'from local_web.cli import main\n'
        'raise SystemExit(main())\n',
        encoding='utf-8',
    )
    patcher = patch.object(service, '__file__', str(entry))
    patcher.start()
    test.addCleanup(patcher.stop)
    for name, path in (('PLUGIN_ROOT', directory), ('PLUGIN_MANIFEST', manifest)):
        patcher = patch.object(service, name, path)
        patcher.start()
        test.addCleanup(patcher.stop)
    return entry
