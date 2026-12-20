from __future__ import annotations

import json
import hashlib
import sys
import tempfile
import unittest
from dataclasses import replace
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from setup_test_support import load_setup_test_workflow, setup_test_source

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / 'skills/setup-project-agents/scripts'))

import setup_project_agents as setup

workflow = load_setup_test_workflow()


class SetupRegistrationTest(unittest.TestCase):
    def setUp(self):
        readiness = mock.patch.object(workflow, '_verify_codegraph', return_value={'ready': True, 'message': 'ready'})
        readiness.start()
        self.addCleanup(readiness.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name) / 'target'
        self.target.mkdir()
        self.prepare()

    def prepare(self):
        self.session = workflow._create_session()
        session = self.session
        self.addCleanup(lambda: workflow._remove_session(session) if session.exists() else None)
        self.arguments = [
            '--target', str(self.target), '--session', str(session),
            '--source-root', str(setup_test_source()), '--source-commit', 'offline', '--no-bootstrap', '--completion-protocol', 'setup-version-codegraph-v2',
        ]
        self.assertEqual(setup.main(['prepare', *self.arguments]), 0)
        request_path = session / 'request.json'
        self.request = json.loads(request_path.read_bytes())
        workflow._write_workflow_context(session, request_path, self.request)
        self.generated = session / 'generated'
        self.manifest = self.generated / '.setup-generation.json'

    def output(self, relative):
        path = self.generated / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'generated content\n')
        return path

    def output_pair(self, relative):
        primary = self.output(relative)
        mirror = self.output(primary.with_suffix('.zh-CN.md'))
        return primary, mirror

    def register(self, request_id, *paths):
        output, error = StringIO(), StringIO()
        arguments = ['register', '--session', str(self.session), '--request-id', request_id]
        for path in paths:
            arguments.extend(('--output', str(path)))
        with redirect_stdout(output), redirect_stderr(error):
            status = workflow.main(arguments)
        return status, output.getvalue(), error.getvalue()

    def finish(self):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return workflow.main(['finish', '--session', str(self.session)])

    def test_register_aggregates_exact_rule_and_skill_outputs(self):
        rule = '.agents/rules/constraints.md'
        self.assertEqual(self.register('blueprint-constraints', *self.output_pair(rule))[0], 0)
        skill, mirror = self.output_pair('.agents/skills/change-set-verification/SKILL.md')
        helper = self.output('.agents/skills/change-set-verification/references/checks.md')
        status, output, _ = self.register('blueprint-change-set-verification', skill, mirror, helper)
        self.assertEqual(status, 0)
        result = json.loads(output)
        self.assertFalse(result['ready'])
        self.assertEqual(len(result['remaining_requests']), 1)
        manifest = json.loads(self.manifest.read_bytes())
        self.assertEqual(manifest['version'], 2)
        self.assertEqual([
            {'id': entry['id'], 'outputs': [item['path'] for item in entry['outputs']]}
            for entry in manifest['requests']
        ], [
            {'id': 'blueprint-constraints', 'outputs': [rule, '.agents/rules/constraints.zh-CN.md']},
            {'id': 'blueprint-change-set-verification', 'outputs': [
                '.agents/skills/change-set-verification/SKILL.md',
                '.agents/skills/change-set-verification/SKILL.zh-CN.md',
                '.agents/skills/change-set-verification/references/checks.md',
            ]},
        ])
        self.assertTrue(all(
            output['sha256'] == hashlib.sha256((self.generated / output['path']).read_bytes()).hexdigest()
            for entry in manifest['requests'] for output in entry['outputs']
        ))
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertFalse((self.session / workflow._SESSION_CLAIM).exists())

    def test_invalid_registration_preserves_manifest_target_and_retryable_session(self):
        rule = self.output('.agents/rules/constraints.md')
        rule_mirror = self.output(rule.with_suffix('.zh-CN.md'))
        extra_rule = self.output('.agents/rules/extra.zh-CN.md')
        skill = self.output('.agents/skills/change-set-verification/SKILL.md')
        helper = self.output('.agents/skills/change-set-verification/checks.md')
        outside = Path(self.temp.name) / 'outside.md'
        outside.write_bytes(b'outside')
        cases = (
            ('blueprint-constraints', (rule,)),
            ('blueprint-change-set-verification', (skill, helper)),
            ('unknown-request', (rule,)),
            ('blueprint-constraints', (rule, rule)),
            ('blueprint-constraints', (rule, rule_mirror, extra_rule)),
            ('blueprint-change-set-verification', (helper,)),
            ('blueprint-change-set-verification', (skill, extra_rule)),
            ('blueprint-constraints', (outside,)),
            ('blueprint-constraints', ('../outside.md',)),
            ('blueprint-constraints', ('.agents/rules/missing.md',)),
            ('blueprint-constraints', (rule.parent,)),
        )
        original = self.manifest.read_bytes()
        for request_id, paths in cases:
            with self.subTest(request=request_id, paths=paths):
                self.assertEqual(self.register(request_id, *paths)[0], 2)
                self.assertEqual(self.manifest.read_bytes(), original)
                self.assertEqual(list(self.target.iterdir()), [])
                self.assertTrue(self.session.exists())
                self.assertFalse((self.session / workflow._SESSION_CLAIM).exists())
        self.assertEqual(self.register('blueprint-constraints', *self.output_pair(rule))[0], 0)

    def test_duplicate_request_is_rejected_without_replacing_registration(self):
        rule = self.output('.agents/rules/constraints.md')
        self.assertEqual(self.register('blueprint-constraints', *self.output_pair(rule))[0], 0)
        original = self.manifest.read_bytes()
        self.assertEqual(self.register('blueprint-constraints', rule)[0], 2)
        self.assertEqual(self.manifest.read_bytes(), original)

    def test_incomplete_registration_cannot_mutate_target(self):
        rule = self.output('.agents/rules/constraints.md')
        self.assertEqual(self.register('blueprint-constraints', *self.output_pair(rule))[0], 0)
        self.assertEqual(self.finish(), 2)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_registered_finish_then_full_regeneration_requires_new_complete_registration(self):
        for item in self.request['generation_requests']:
            status, output, _ = self.register(item['id'], *self.output_pair(item['target']))
            self.assertEqual(status, 0)
        self.assertTrue(json.loads(output)['ready'])
        self.assertEqual(self.finish(), 0)
        rule = self.target / '.agents/rules/constraints.md'
        rule.write_bytes(b'project edit\n')
        self.prepare()
        self.assertTrue(self.request['generation_requests'])
        self.assertEqual(json.loads(self.manifest.read_bytes()), {'version': 2, 'requests': []})
        self.assertEqual(rule.read_bytes(), b'project edit\n')
        for item in self.request['generation_requests']:
            path = self.output(item['target'])
            mirror = self.output(path.with_suffix('.zh-CN.md'))
            mirror.write_bytes(b'---\nloading: on-demand\n---\nHuman documentation.\n')
            self.assertEqual(self.register(item['id'], path, mirror)[0], 0)
        self.assertEqual(self.finish(), 0)
        self.assertNotEqual(rule.read_bytes(), b'project edit\n')
        lock = json.loads((self.target / '.agents/smartkit.lock.json').read_bytes())
        for contract in lock['contracts']:
            entry = Path(contract['target'])
            mirror = entry.with_suffix('.zh-CN.md')
            self.assertEqual(set(contract['outputs']), {entry.as_posix(), mirror.as_posix()})
            self.assertIn(b'Human documentation.', (self.target / mirror).read_bytes())
        index = (self.target / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertIn('.agents/rules/constraints.md', index)
        self.assertNotIn('.zh-CN.md', index)

    def test_target_drift_rejects_registration(self):
        rule = self.output('.agents/rules/constraints.md')
        original = self.manifest.read_bytes()
        config = self.target / '.agents/config.json'
        config.parent.mkdir(parents=True)
        config.write_bytes(b'{}\n')
        status, _, error = self.register('blueprint-constraints', rule)
        self.assertEqual(status, 2)
        self.assertIn('target changed', error)
        self.assertEqual(self.manifest.read_bytes(), original)
        self.assertEqual(config.read_bytes(), b'{}\n')

    def test_changed_or_missing_registered_bytes_cannot_reach_source_or_target(self):
        for item in self.request['generation_requests']:
            self.assertEqual(self.register(item['id'], *self.output_pair(item['target']))[0], 0)
        path = self.generated / self.request['generation_requests'][0]['target']
        original = path.read_bytes()
        for content in (b'changed after registration', None):
            with self.subTest(content=content):
                if content is None:
                    path.unlink()
                else:
                    path.write_bytes(content)
                with mock.patch.object(setup.project_configuration, 'save_generated') as save, \
                     mock.patch.object(setup, 'apply_plan') as apply, redirect_stderr(StringIO()):
                    self.assertEqual(setup.main(['finish', *self.arguments]), 2)
                save.assert_not_called()
                apply.assert_not_called()
                self.assertEqual(list(self.target.iterdir()), [])
                path.write_bytes(original)

    def test_private_manifest_requires_valid_sealed_output_records(self):
        for item in self.request['generation_requests']:
            self.assertEqual(self.register(item['id'], *self.output_pair(item['target']))[0], 0)
        original = self.manifest.read_bytes()
        for mutation in ('old-version', 'bare-path', 'invalid-hash', 'missing-hash', 'missing-mirror'):
            with self.subTest(mutation=mutation):
                manifest = json.loads(original)
                output = manifest['requests'][0]['outputs'][0]
                if mutation == 'old-version':
                    manifest['version'] = 1
                elif mutation == 'missing-mirror':
                    manifest['requests'][0]['outputs'].pop()
                elif mutation == 'bare-path':
                    manifest['requests'][0]['outputs'][0] = output['path']
                elif mutation == 'invalid-hash':
                    output['sha256'] = 'not a digest'
                else:
                    del output['sha256']
                self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
                with mock.patch.object(setup.project_configuration, 'save_generated') as save, redirect_stderr(StringIO()):
                    self.assertEqual(setup.main(['finish', *self.arguments]), 2)
                save.assert_not_called()
                self.assertEqual(list(self.target.iterdir()), [])

    def test_rendered_generated_bytes_must_match_registration_before_save(self):
        for item in self.request['generation_requests']:
            self.assertEqual(self.register(item['id'], *self.output_pair(item['target']))[0], 0)
        selected = self.request['generation_requests'][0]['target']
        render = setup.render_desired_state

        def altered(*args, **kwargs):
            state = render(*args, **kwargs)
            return replace(state, files=tuple(
                replace(item, content=b'changed during rendering') if str(item.path) == selected else item
                for item in state.files
            ))

        with mock.patch.object(setup, 'render_desired_state', side_effect=altered), \
             mock.patch.object(setup.project_configuration, 'save_generated') as save, \
             mock.patch.object(setup, 'apply_plan') as apply, redirect_stderr(StringIO()) as error:
            self.assertEqual(setup.main(['finish', *self.arguments]), 2)
        self.assertIn('rendered output differs', error.getvalue())
        save.assert_not_called()
        apply.assert_not_called()

    def test_source_save_receives_verified_rendered_bytes_without_staging_reread(self):
        for item in self.request['generation_requests']:
            self.assertEqual(self.register(item['id'], *self.output_pair(item['target']))[0], 0)
        selected = self.request['generation_requests'][0]['target']
        original = (self.generated / selected).read_bytes()
        observe = setup._generated_outputs
        observations = 0

        def changed_after_final_observation(*args, **kwargs):
            nonlocal observations
            result = observe(*args, **kwargs)
            observations += 1
            if observations == 2:
                (self.generated / selected).write_bytes(b'late staging change')
            return result

        with mock.patch.object(setup, '_generated_outputs', side_effect=changed_after_final_observation), \
             mock.patch.object(setup.project_configuration, 'save_generated', side_effect=setup.SetupError('observed save input')) as save, \
             mock.patch.object(setup, 'apply_plan') as apply, redirect_stderr(StringIO()):
            self.assertEqual(setup.main(['finish', *self.arguments]), 2)
        self.assertEqual(save.call_args.args[1][selected], original)
        apply.assert_not_called()
        self.assertEqual(list(self.target.iterdir()), [])

    def test_claimed_session_cannot_register(self):
        rule = self.output('.agents/rules/constraints.md')
        original = self.manifest.read_bytes()
        workflow._claim_session(self.session)
        self.assertEqual(self.register('blueprint-constraints', rule)[0], 2)
        self.assertEqual(self.manifest.read_bytes(), original)
        self.assertEqual(
            (self.session / workflow._SESSION_CLAIM).read_bytes(), workflow._SESSION_CLAIM_CONTENT,
        )

    def test_failed_manifest_replacement_keeps_previous_state(self):
        rule = self.output('.agents/rules/constraints.md')
        original = self.manifest.read_bytes()
        entries = set(self.session.iterdir())
        mirror = self.output(rule.with_suffix('.zh-CN.md'))
        with mock.patch.object(setup.os, 'replace', side_effect=OSError('injected failure')), redirect_stderr(StringIO()):
            status = setup.main([
                'register', *self.arguments, '--request-id', 'blueprint-constraints',
                '--output', str(rule), '--output', str(mirror),
            ])
        self.assertEqual(status, 2)
        self.assertEqual(self.manifest.read_bytes(), original)
        self.assertEqual(set(self.session.iterdir()), entries)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_claim_cleanup_failure_does_not_report_success(self):
        rule = self.output('.agents/rules/constraints.md')
        with mock.patch.object(Path, 'unlink', side_effect=OSError('injected cleanup failure')):
            status, output, error = self.register('blueprint-constraints', rule)
        self.assertEqual(status, 2)
        self.assertEqual(output, '')
        self.assertIn(str(self.session), error)
        self.assertTrue((self.session / workflow._SESSION_CLAIM).exists())
        self.assertEqual(list(self.target.iterdir()), [])

    def test_linked_output_is_rejected(self):
        rule = self.generated / '.agents/rules/constraints.md'
        outside = Path(self.temp.name) / 'outside.md'
        outside.write_bytes(b'outside')
        try:
            rule.symlink_to(outside)
        except OSError:
            self.skipTest('symlinks are unavailable')
        original = self.manifest.read_bytes()
        self.assertEqual(self.register('blueprint-constraints', rule)[0], 2)
        self.assertEqual(self.manifest.read_bytes(), original)
