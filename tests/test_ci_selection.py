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

    def test_colocated_first_party_mirrors_are_documentation(self):
        paths = (
            'skills/setup-project-agents/SKILL.zh-CN.md',
            'skills/setup-project-agents/AUTHORING.zh-CN.md',
            'skills/review-for-humans/examples/repair-report.zh-CN.md',
            'rules/core-instruction-governance.zh-CN.md',
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(ci.select([path], {'setup-project-agents', 'review-for-humans'}), '')

    def test_mixed_pr_collects_both_runtime_groups_on_documentation_followup(self):
        paths = ['skills/review-for-humans/scripts/complete_review.py', 'tests/test_setup_workflow.py', 'README.md']
        patterns = ci.select(paths, set()).split()
        self.assertIn('test_review_completion', patterns)
        self.assertIn('test_setup_*', patterns)
        self.assertIn('test_repository_upgrade', patterns)

    def test_executable_inputs_do_not_become_prose_based_on_extension(self):
        for path in ('runtime/local_web/prompts/diff.md', 'runtime/local_web/prompts/diff.zh-CN.md',
                     'setup-assets/blueprints/rules/constraints.md', 'skills/ask-matt/SKILL.md',
                     'skills/ask-matt/SKILL.zh-CN.md', '.github/workflows/test.yml', 'tests/setup_test_support.py',
                     'new-component/component.py', 'VERSION'):
            with self.subTest(path=path):
                self.assertEqual(ci.select([path], {'setup-project-agents'}), 'full')
        diagnostics = ci.select(['runtime/session_diagnostics/codex.py'], set())
        self.assertIn('test_session_gate_*', diagnostics.split())
        for name in ('1.2.32.md', '1.2.32.zh-CN.md'):
            with self.subTest(name=name):
                migrations = ci.select([f'skills/setup-project-agents/references/migrations/{name}'], {'setup-project-agents'})
                self.assertIn('test_runtime_project_state', migrations.split())

    def test_cache_binds_runtime_tree_and_suite_but_reuses_prose_edits(self):
        def key(doc=b'a', code=b'b', name=b'README.md', suite='full'):
            tree = b'100644 blob ' + doc + b'\t' + name + b'\x00100644 blob ' + code + b'\truntime/tool.py\x00'
            with patch.object(ci, 'git', return_value=tree):
                return ci.runtime_key(suite, {'setup-project-agents'})

        self.assertEqual(key(), key(doc=b'changed'))
        mirror = b'skills/setup-project-agents/AUTHORING.zh-CN.md'
        self.assertEqual(key(name=mirror), key(name=mirror, doc=b'changed'))
        self.assertNotEqual(key(), key(code=b'changed'))
        self.assertNotEqual(key(), key(name=b'NEW.md'))
        self.assertNotEqual(key(), key(suite='test_review_completion'))
