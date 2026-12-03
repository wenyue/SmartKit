from __future__ import annotations
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / 'skills/maintain-project-config/scripts'))
sys.path.insert(0, str(REPO_ROOT / 'skills' / 'setup-project-agents' / 'scripts'))

from project_config.models import ChangeKind, DesiredField, DesiredFile  # noqa: E402
from project_config.planner import PlanningError, build_plan  # noqa: E402
from project_config.transaction import TransactionError, apply_plan  # noqa: E402


class SetupPlannerTest(unittest.TestCase):
    @staticmethod
    def write(target: Path, relative: str, content: bytes) -> Path:
        path = target.joinpath(*PurePosixPath(relative).parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_force_convergence_creates_updates_and_keeps_matching_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            self.write(target, 'update.md', b'user edit\n')
            self.write(target, 'same.md', b'same\n')
            plan = build_plan(
                target,
                (
                    DesiredFile(PurePosixPath('create.md'), b'new\n'),
                    DesiredFile(PurePosixPath('update.md'), b'canonical\n'),
                    DesiredFile(PurePosixPath('same.md'), b'same\n'),
                ),
            )
            self.assertEqual(
                [(item.path.as_posix(), item.kind) for item in plan.changes],
                [
                    ('create.md', ChangeKind.CREATE),
                    ('same.md', ChangeKind.UNCHANGED),
                    ('update.md', ChangeKind.UPDATE),
                ],
            )
            by_path = {item.path.as_posix(): item for item in plan.changes}
            self.assertIsNone(by_path['create.md'].expected)
            self.assertEqual(by_path['same.md'].expected.content, b'same\n')
            self.assertEqual(by_path['update.md'].expected.content, b'user edit\n')
            self.assertTrue(all(
                item.expected.mode >= 0 and len(item.expected.identity) == 2
                for item in (by_path['same.md'], by_path['update.md'])
            ))

    def test_explicit_retired_path_is_deleted_without_a_lock(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            self.write(target, '.agents/lock.json', b'old\n')
            plan = build_plan(
                target,
                (),
                delete_paths=(PurePosixPath('.agents/lock.json'),),
            )
            self.assertEqual(plan.changes[0].kind, ChangeKind.DELETE)

    def test_agent_can_retire_with_its_last_role_reference(self):
        agent = PurePosixPath('.codex/agents/old.toml')
        config = PurePosixPath('.codex/config.toml')
        for retire_config in (False, True):
            with self.subTest(retire_config=retire_config), tempfile.TemporaryDirectory() as temp:
                target = Path(temp)
                self.write(target, str(agent), b'name = "old"\n')
                self.write(target, str(config), b'[agents.review]\nconfig_file = "agents/old.toml"\n')
                desired = () if retire_config else (DesiredFile(config, b'# remaining settings\n'),)
                retired = (agent, config) if retire_config else (agent,)
                plan = build_plan(target, desired, delete_paths=retired, protect_agent_references=True)
                apply_plan(target, plan)
                self.assertFalse((target / agent).exists())
                if retire_config:
                    self.assertFalse((target / config).exists())
                else:
                    self.assertEqual((target / config).read_bytes(), desired[0].content)

    def test_new_reference_during_retirement_rolls_back_and_keeps_the_role(self):
        agent = PurePosixPath('.codex/agents/old.toml')
        config = PurePosixPath('.codex/config.toml')
        new_role = b'[agents.review]\nconfig_file = "agents/old.toml"\n'
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            self.write(target, str(agent), b'name = "old"\n')
            self.write(target, str(config), b'')
            plan = build_plan(
                target, (DesiredFile(config, b''),), delete_paths=(agent,),
                protect_agent_references=True,
            )
            def add_role():
                self.assertFalse((target / agent).exists())
                (target / config).write_bytes(new_role)

            with self.assertRaisesRegex(TransactionError, 'target changed after planning'):
                apply_plan(target, plan, postcondition=add_role)
            self.assertEqual((target / config).read_bytes(), new_role)
            self.assertEqual((target / agent).read_bytes(), b'name = "old"\n')

    def test_explicit_retired_directory_is_deleted_without_touching_siblings(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            retired = self.write(
                target,
                '.agents/skills/setup-project-agents/scripts/setup.py',
                b'old\n',
            ).parents[1]
            sibling = self.write(
                target,
                '.agents/skills/project-owned/SKILL.md',
                b'keep\n',
            )

            plan = build_plan(
                target,
                (),
                delete_paths=(PurePosixPath('.agents/skills/setup-project-agents'),),
            )
            apply_plan(target, plan)

            self.assertFalse(retired.exists())
            self.assertEqual(sibling.read_bytes(), b'keep\n')
            self.assertTrue(all(
                change.expected is not None
                for change in plan.changes
                if change.kind in {ChangeKind.DELETE, ChangeKind.DELETE_DIRECTORY}
            ))

    def test_replace_root_removes_stale_files_and_preserves_other_directories(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            self.write(target, '.agents/skills/shared/stale.md', b'stale\n')
            self.write(target, '.agents/skills/local/SKILL.md', b'local\n')
            desired = DesiredFile(
                PurePosixPath('.agents/skills/shared/SKILL.md'), b'canonical\n'
            )
            plan = build_plan(
                target,
                (desired,),
                replace_roots=(PurePosixPath('.agents/skills/shared'),),
            )
            self.assertEqual(
                [(item.path.as_posix(), item.kind) for item in plan.changes],
                [
                    ('.agents/skills/shared/SKILL.md', ChangeKind.CREATE),
                    ('.agents/skills/shared/stale.md', ChangeKind.DELETE),
                ],
            )

    def test_desired_fields_require_a_rendered_file_and_safe_unique_keys(self):
        path = PurePosixPath('.codex/config.toml')
        field = DesiredField(path, 'agents.worker.model', 'gpt', 'toml')
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir)
            with self.assertRaisesRegex(PlanningError, 'requires a rendered desired file'):
                build_plan(target, (), (field,))
            desired = DesiredFile(path, b'[agents.worker]\nmodel = "gpt"\n')
            with self.assertRaisesRegex(PlanningError, 'duplicate desired field'):
                build_plan(target, (desired,), (field, field))

    def test_rejects_overlapping_desired_and_retired_paths(self):
        path = PurePosixPath('owned.md')
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(PlanningError, 'overlap'):
                build_plan(
                    Path(temp_dir),
                    (DesiredFile(path, b'new\n'),),
                    delete_paths=(path,),
                )

    def test_rejects_symlinked_target_components_and_managed_roots(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            outside = root / 'outside'
            outside.mkdir()
            linked = root / 'linked'
            try:
                linked.symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest('symlinks are unavailable')
            with self.assertRaisesRegex(PlanningError, 'symlink'):
                build_plan(
                    linked,
                    (DesiredFile(PurePosixPath('owned.md'), b'new\n'),),
                )

    def test_rejects_symlinks_inside_a_retired_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            retired = root / '.agents' / 'skills' / 'retired'
            retired.mkdir(parents=True)
            outside = self.write(root, 'outside.txt', b'outside\n')
            linked = retired / 'linked.txt'
            try:
                linked.symlink_to(outside)
            except OSError:
                self.skipTest('symlinks are unavailable')

            with self.assertRaisesRegex(PlanningError, 'symlink'):
                build_plan(
                    root,
                    (),
                    delete_paths=(PurePosixPath('.agents/skills/retired'),),
                )
            self.assertEqual(outside.read_bytes(), b'outside\n')


if __name__ == '__main__':
    unittest.main()
