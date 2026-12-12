"""Exercise public Python CLIs on each runtime in the CI matrix."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENTRY_POINTS = (
    'skills/create-worktree/scripts/prepare_configuration.py',
    'skills/maintain-project-config/scripts/maintain.py',
    'skills/rule-markdown-writing/scripts/check_chinese_markdown.py',
    'runtime/recommended-tools/codegraph_runtime.py',
    'runtime/rules/dispatch.py',
    'runtime/session_diagnostics/dispatch.py',
    'runtime/local_web/__main__.py',
    'runtime/local_web/entries/codex.py',
    'runtime/local_web/entries/copilot.py',
    'runtime/local_web/entries/cursor.py',
    'runtime/local_web/entries/qoder.py',
    'runtime/recommended-tools/check_recommended_tools.py',
    'skills/setup-project-agents/scripts/maintain_recommended_tools.py',
    'skills/write-rules-and-skills/scripts/candidate_evidence.py',
    'skills/diagnose-agent-session/scripts/timing.py',
    'skills/setup-project-agents/scripts/workflow.py',
    'scripts/sync_mcp_adapters.py',
    'scripts/sync_plugin_version.py',
    'scripts/update_external_skills.py',
)


class PythonEntryPointTests(unittest.TestCase):
    def test_public_help_runs_outside_the_repository(self):
        with tempfile.TemporaryDirectory(prefix='python CLI caller ') as caller:
            for relative in ENTRY_POINTS:
                with self.subTest(entry=relative):
                    result = subprocess.run(
                        [sys.executable, '-B', str(ROOT / relative), '--help'],
                        cwd=caller, capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn('usage:', result.stdout.lower())


if __name__ == '__main__':
    unittest.main()
