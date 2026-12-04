"""Regression checks for PR test selection and success-cache invalidation."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('ci_tests', ROOT / '.github/ci_tests.py')
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class TestSelection(unittest.TestCase):
    def test_setup_prose_and_mirror_are_documentation(self):
        paths = ['skills/setup-project-agents/SKILL.md', 'docs/zh-CN/skills/setup-project-agents/SKILL.md']
        self.assertEqual(ci.select(paths, {'setup-project-agents'}), '')

    def test_mixed_pr_collects_both_runtime_groups_on_documentation_followup(self):
        paths = ['skills/review-for-humans/scripts/complete_review.py', 'tests/test_setup_workflow.py', 'README.md']
        patterns = ci.select(paths, set()).split()
        self.assertIn('test_review_completion', patterns)
        self.assertIn('test_setup_*', patterns)
        self.assertIn('test_repository_upgrade', patterns)

    def test_executable_inputs_do_not_become_prose_based_on_extension(self):
        for path in ('runtime/local_web/prompts/diff.md', 'setup-assets/blueprints/rules/constraints.md',
                     'skills/ask-matt/SKILL.md', '.github/workflows/test.yml', 'tests/setup_test_support.py',
                     'new-component/component.py', 'VERSION'):
            with self.subTest(path=path):
                self.assertEqual(ci.select([path], {'setup-project-agents'}), 'full')
        diagnostics = ci.select(['runtime/session_diagnostics/codex.py'], set())
        self.assertIn('test_session_gate_*', diagnostics.split())
        migrations = ci.select(['skills/setup-project-agents/references/migrations/1.2.32.md'], {'setup-project-agents'})
        self.assertIn('test_runtime_project_state', migrations.split())

    def test_cache_binds_runtime_tree_and_suite_but_reuses_prose_edits(self):
        def key(doc=b'a', code=b'b', name=b'README.md', suite='full'):
            tree = b'100644 blob ' + doc + b'\t' + name + b'\x00100644 blob ' + code + b'\truntime/tool.py\x00'
            with patch.object(ci, 'git', return_value=tree):
                return ci.runtime_key(suite, set())

        self.assertEqual(key(), key(doc=b'changed'))
        self.assertNotEqual(key(), key(code=b'changed'))
        self.assertNotEqual(key(), key(name=b'NEW.md'))
        self.assertNotEqual(key(), key(suite='test_review_completion'))
