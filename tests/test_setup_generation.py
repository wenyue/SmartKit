from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
sys.path.insert(0, str(REPO_ROOT / 'skills/maintain-project-config/scripts'))
sys.path.insert(0, str(REPO_ROOT / 'skills/setup-project-agents/scripts'))

from project_state.catalog import load_catalog
from agents_setup.generation import current_contracts, generation_requests
from project_config.models import ProjectConfig
from project_state.ownership import OwnershipError
from project_config.ownership import load_ownership
from project_config.planner import build_plan
from agents_setup.renderer import RenderError, render_desired_state
from project_config.transaction import apply_plan
from agents_setup.validation import validate_rendered_state


class SetupGenerationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.source = root / 'source'
        self.target = root / 'target'
        self.target.mkdir()
        self.generated = root / 'generated'
        self.generated.mkdir()
        self.catalog = load_catalog(REPO_ROOT)
        for asset in self.catalog.assets:
            if asset.control_plane:
                continue
            source = REPO_ROOT / asset.source
            destination = self.source / asset.source
            if asset.kind == 'blueprint' and asset.target is not None and asset.target.name == 'SKILL.md':
                source, destination = source.parent, destination.parent
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, destination, dirs_exist_ok=True)
            else:
                shutil.copyfile(source, destination)
        entry_templates = Path('setup-assets/templates/entry-files')
        shutil.copytree(
            REPO_ROOT / entry_templates,
            self.source / entry_templates,
            dirs_exist_ok=True,
        )

    def requests(self):
        return generation_requests(
            self.source, self.target, self.catalog,
            load_ownership(self.target, catalog=self.catalog),
        )

    def test_skill_resource_membership_and_bytes_are_part_of_its_contract(self):
        def fingerprints():
            return {item.id: item.fingerprint for item in current_contracts(self.source, self.catalog)}
        baseline = fingerprints()
        asset = next(item for item in self.catalog.assets if item.id == 'blueprint-change-set-verification')
        resource = self.source / asset.source.parent / 'target/extra.bin'
        resource.parent.mkdir(parents=True, exist_ok=True)
        resource.write_bytes(b'first\x00\xff')
        added = fingerprints()
        self.assertEqual({key for key in baseline if baseline[key] != added[key]}, {asset.id})
        resource.write_bytes(b'second\x00\xff')
        self.assertNotEqual(fingerprints()[asset.id], added[asset.id])
        resource.unlink()
        self.assertEqual(fingerprints(), baseline)

    def test_rule_contract_does_not_consume_undeclared_siblings(self):
        baseline = current_contracts(self.source, self.catalog)
        sibling = self.source / 'setup-assets/blueprints/rules/unrelated.txt'
        sibling.write_bytes(b'not part of a declared Rule blueprint')
        self.assertEqual(current_contracts(self.source, self.catalog), baseline)

    def sync(self, *, helper=False, mirrors=False):
        requests = self.requests()
        shutil.rmtree(self.generated)
        self.generated.mkdir()
        outputs = []
        for request in requests:
            relative = PurePosixPath(request['target'])
            path = self.generated / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'generated content\n')
            outputs.append(relative)
            if mirrors:
                mirror = relative.with_suffix('.zh-CN.md')
                (self.generated / mirror).write_bytes(b'project translation\n')
                outputs.append(mirror)
            if helper and relative == PurePosixPath('.agents/skills/change-set-verification/SKILL.md'):
                resource = relative.parent / 'references/checks.md'
                (self.generated / resource).parent.mkdir(parents=True)
                (self.generated / resource).write_bytes(b'generated checks\n')
                outputs.append(resource)
        rendered = render_desired_state(
            self.source, self.target, self.catalog, ProjectConfig((), ()),
            self.generated, generated_outputs=tuple(outputs),
        )
        validate_rendered_state(rendered)
        plan = build_plan(
            self.target, rendered.files, rendered.fields,
            delete_paths=rendered.delete_paths, replace_roots=rendered.replace_roots,
        )
        apply_plan(self.target, plan)
        return requests, rendered

    def test_every_full_setup_regenerates_the_complete_set_with_current_project_evidence(self):
        first, _ = self.sync(helper=True)
        self.assertTrue(first)
        self.assertEqual(self.requests(), first)
        rule = self.target / '.agents/rules/constraints.md'
        skill = self.target / '.agents/skills/change-set-verification/SKILL.md'
        helper = skill.parent / 'references/checks.md'
        for path in (rule, skill, helper):
            path.write_bytes(b'project edit\n')
        self.assertEqual(self.requests(), first)
        self.assertEqual(helper.read_bytes(), b'project edit\n')
        requests, _ = self.sync(mirrors=True)
        self.assertEqual(requests, first)
        self.assertEqual(rule.read_bytes(), b'generated content\n')
        self.assertEqual(skill.read_bytes(), b'generated content\n')
        for entry in (rule, skill):
            self.assertEqual(entry.with_suffix('.zh-CN.md').read_bytes(), b'project translation\n')
        self.assertFalse(helper.exists())
        contract = self.source / 'setup-assets/blueprints/rules/constraints.md'
        contract.write_bytes(contract.read_bytes() + b'\nChanged contract.\n')
        self.assertEqual(self.requests(), first)

    def test_removed_contract_deletes_edited_outputs_but_preserves_unrecorded_files(self):
        self.sync(helper=True, mirrors=True)
        rule = self.target / '.agents/rules/constraints.md'
        skill = self.target / '.agents/skills/change-set-verification/SKILL.md'
        helper = skill.parent / 'references/checks.md'
        local = skill.parent / 'notes.md'
        local.write_bytes(b'project notes\n')
        recorded = (rule, skill, helper, rule.with_suffix('.zh-CN.md'), skill.with_suffix('.zh-CN.md'))
        for path in recorded:
            path.write_bytes(b'project edit\n')
        retired = {'blueprint-constraints', 'blueprint-change-set-verification'}
        self.catalog = replace(self.catalog, assets=tuple(
            asset for asset in self.catalog.assets if asset.id not in retired
        ))
        requests, rendered = self.sync()
        self.assertTrue(retired.isdisjoint(item['id'] for item in requests))
        for path in recorded:
            self.assertFalse(path.exists())
        self.assertEqual(local.read_bytes(), b'project notes\n')
        self.assertNotIn(b'.agents/rules/constraints.md', rendered.files_by_path['AGENTS.md'])
        self.assertTrue(retired.isdisjoint(
            item.id for item in load_ownership(self.target).contracts
        ))

    def test_missing_supporting_output_requests_regeneration(self):
        self.sync(helper=True)
        helper = self.target / '.agents/skills/change-set-verification/references/checks.md'
        helper.unlink()
        requests, _ = self.sync(helper=True)
        self.assertIn('blueprint-change-set-verification', [item['id'] for item in requests])
        self.assertTrue(helper.is_file())

    def test_existing_conflicting_mirrors_remain_project_owned(self):
        self.sync()
        for primary in ('.agents/rules/constraints.md', '.agents/skills/change-set-verification/SKILL.md'):
            mirror = (self.target / primary).with_suffix('.zh-CN.md')
            for content in (b'independently maintained\n', b'project translation\n'):
                mirror.write_bytes(content)
                with self.subTest(primary=primary, content=content), self.assertRaisesRegex(RenderError, 'conflicting project mirror'):
                    self.sync(mirrors=True)
                self.assertEqual(mirror.read_bytes(), content)
            mirror.unlink()

    def test_initialization_rejects_changed_translation_even_after_restore(self):
        from unittest import mock
        from project_config import project_configuration as configuration

        entry = self.target.parent / 'entry'
        entry.mkdir()
        mirror = self.target / '.agents/rules/constraints.zh-CN.md'
        mirror.parent.mkdir(parents=True)
        mirror.write_bytes(b'accepted original')
        binding = {'mode': 'repository', 'repository': 'user/config', 'branch': 'main', 'entryDirectory': 'app'}
        (self.target / '.agents/config.json').write_text(json.dumps({'maintenance': binding}))
        with mock.patch.object(configuration, 'entry_root', return_value=entry):
            configuration.initialize_entry(self.target, entry, ['.agents'])
            configuration.apply(self.target)
            with self.assertRaisesRegex(RenderError, 'conflicting project mirror'):
                self.sync(mirrors=True)
        self.assertEqual(mirror.read_bytes(), b'accepted original')
        self.assertFalse((self.target / '.agents/smartkit.lock.json').exists())

    def test_changed_skill_contract_retires_omitted_supporting_output(self):
        self.sync(helper=True)
        helper = self.target / '.agents/skills/change-set-verification/references/checks.md'
        helper.write_bytes(b'project edit\n')
        asset = next(item for item in self.catalog.assets if item.id == 'blueprint-change-set-verification')
        contract = self.source / asset.source
        contract.write_bytes(contract.read_bytes() + b'\nChanged checks.\n')
        self.sync()
        self.assertFalse(helper.exists())

    def test_renamed_contract_destination_retires_old_recorded_path(self):
        self.sync()
        old = self.target / '.agents/rules/constraints.md'
        old.write_bytes(b'project intent before rename\n')
        self.catalog = replace(self.catalog, assets=tuple(
            replace(asset, target=PurePosixPath('.agents/rules/03-renamed-contracts.md'))
            if asset.id == 'blueprint-constraints' else asset
            for asset in self.catalog.assets
        ))
        requests, _ = self.sync()
        self.assertFalse(old.exists())
        self.assertTrue((self.target / '.agents/rules/03-renamed-contracts.md').is_file())
        self.assertEqual(len(requests), len(self.requests()))

    def test_three_old_rule_contracts_consolidate_without_deleting_project_owned_files(self):
        current = self.catalog
        old_names = {
            'blueprint-project-tools': '00-project-tools.md',
            'blueprint-project-contracts': 'contracts.md',
            'blueprint-project-structure': 'structure.md',
        }
        policy = next(asset for asset in current.assets if asset.id == 'blueprint-constraints')
        old_assets = tuple(replace(policy, id=identity, target=PurePosixPath('.agents/rules') / name)
                           for identity, name in old_names.items())
        self.catalog = replace(current, assets=tuple(
            asset for asset in current.assets if asset.id != policy.id
        ) + old_assets)
        self.sync(helper=True)
        for name in old_names.values():
            (self.target / '.agents/rules' / name).write_bytes(b'project intent\n')
        unrecorded = self.target / '.agents/rules/tools.md'
        unrecorded.write_bytes(b'# Independent tooling policy\n')
        custom = self.target / '.agents/skills/change-set-verification/custom.py'
        custom.write_bytes(b'print("project-owned")\n')
        self.catalog = current
        requests, rendered = self.sync(helper=True)
        self.assertEqual({item['id'] for item in requests}, {
            'blueprint-constraints', 'blueprint-change-set-verification',
            'blueprint-prepare-worktree-environment',
        })
        for name in old_names.values():
            self.assertFalse((self.target / '.agents/rules' / name).exists())
            self.assertNotIn(name.encode(), rendered.files_by_path['AGENTS.md'])
        self.assertTrue((self.target / policy.target).is_file())
        self.assertEqual(unrecorded.read_bytes(), b'# Independent tooling policy\n')
        self.assertEqual(custom.read_bytes(), b'print("project-owned")\n')
        self.assertIn(b'.agents/rules/tools.md', rendered.files_by_path['AGENTS.md'])
        self.assertEqual({contract.id for contract in load_ownership(self.target).contracts},
                         {item['id'] for item in requests})

    def test_full_setup_refuses_legacy_conditional_policy_before_target_mutation(self):
        self.sync()
        rule = self.target / '.agents/rules/library.md'
        rule.write_text('# Library\n\n',
                        encoding='utf-8')
        entry = self.target / 'AGENTS.md'
        entry.write_text(entry.read_text(encoding='utf-8') +
                         '\n### On-demand rules\n\n'
                         '| Description | Rule | Strength |\n| --- | --- | --- |\n'
                         '| Library work | `.agents/rules/library.md` | Default |\n',
                         encoding='utf-8')
        before = {p.relative_to(self.target): p.read_bytes()
                  for p in self.target.rglob('*') if p.is_file()}
        with self.assertRaisesRegex(RenderError, 'rule-'):
            self.sync()
        self.assertEqual({p.relative_to(self.target): p.read_bytes()
                          for p in self.target.rglob('*') if p.is_file()}, before)

    def test_removal_rejects_a_recorded_file_replaced_by_a_directory(self):
        self.sync(helper=True)
        helper = self.target / '.agents/skills/change-set-verification/references/checks.md'
        helper.unlink()
        helper.mkdir()
        local = helper / 'project.txt'
        local.write_bytes(b'keep this file')
        self.catalog = replace(self.catalog, assets=tuple(
            asset for asset in self.catalog.assets if asset.id != 'blueprint-change-set-verification'
        ))
        with self.assertRaisesRegex(RenderError, 'not a regular file'):
            self.sync()
        self.assertEqual(local.read_bytes(), b'keep this file')
        self.assertTrue((helper.parent.parent / 'SKILL.md').exists())

    def test_contract_records_reject_paths_outside_the_declared_output(self):
        self.sync()
        path = self.target / '.agents/smartkit.lock.json'
        original = path.read_bytes()
        for entry, extra in (('SKILL.md', '.git/config'), ('constraints.md', '.agents/rules/other.zh-CN.md')):
            lock = json.loads(original)
            contract = next(item for item in lock['contracts'] if item['target'].endswith(entry))
            contract['outputs'].append(extra)
            path.write_text(json.dumps(lock), encoding='utf-8')
            with self.subTest(extra=extra), self.assertRaisesRegex(OwnershipError, 'outside'):
                load_ownership(self.target)
