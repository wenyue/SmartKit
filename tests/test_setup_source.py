from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_ROOT = REPO_ROOT / 'skills' / 'setup-project-agents' / 'scripts'
sys.path.insert(0, str(SCRIPTS_ROOT))

from agents_setup.source import InvalidSource, validate_source  # noqa: E402


CANONICAL_REPOSITORY = 'https://github.com/wenyue/SmartKit.git'
VENDORED_TOMLI_FILES = (
    'runtime/project_state/_vendor/__init__.py',
    'runtime/project_state/_vendor/tomli/LICENSE',
    'runtime/project_state/_vendor/tomli/__init__.py',
    'runtime/project_state/_vendor/tomli/_parser.py',
    'runtime/project_state/_vendor/tomli/_re.py',
    'runtime/project_state/_vendor/tomli/_types.py',
)


def run_git(directory: Path, *args: str) -> str:
    completed = subprocess.run(
        ('git', '-C', str(directory), *args),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return completed.stdout


def write_valid_source(root: Path, *, version: str = '0.1.0') -> None:
    (root / '.codex-plugin').mkdir(parents=True)
    (root / '.cursor-plugin').mkdir()
    (root / '.qoder-plugin').mkdir()
    (root / '.claude-plugin').mkdir()
    (root / 'setup-assets' / 'catalog').mkdir(parents=True)
    entrypoint = root / 'skills' / 'setup-project-agents' / 'scripts' / 'setup_project_agents.py'
    entrypoint.parent.mkdir(parents=True)
    entrypoint.write_text('raise SystemExit(0)\n', encoding='utf-8')
    for relative in VENDORED_TOMLI_FILES:
        vendored_file = root / relative
        vendored_file.parent.mkdir(parents=True, exist_ok=True)
        vendored_file.write_text('test\n', encoding='utf-8')
    for relative in (
        'runtime/project_state/__init__.py',
        'runtime/project_state/catalog.py',
        'runtime/project_state/config_backup.py',
        'runtime/project_state/migrations.py',
        'runtime/project_state/models.py',
        'runtime/project_state/ownership.py',
        'runtime/project_state/paths.py',
        'runtime/project_state/skill_metadata.py',
        'runtime/project_state/skill_registry.py',
        'runtime/project_state/sources.py',
        'runtime/project_state/structured.py',
        'runtime/project_state/worktree_configuration.py',
        'skills/write-rules-and-skills/SKILL.md',
        'skills/write-rules-and-skills/references/author.md',
        'skills/writing-for-agents/SKILL.md',
        'skills/maintain-project-config/SKILL.md',
        'skills/maintain-project-config/scripts/maintain.py',
        'skills/maintain-project-config/scripts/project_config/__init__.py',
        'skills/maintain-project-config/scripts/project_config/project_configuration.py',
        'skills/maintain-project-config/scripts/project_config/project_configuration_cli.py',
        'skills/maintain-project-config/scripts/project_config/repository.py',
    ):
        dependency = root / relative
        dependency.parent.mkdir(parents=True, exist_ok=True)
        dependency.write_text('test\n', encoding='utf-8')
    (root / 'VERSION').write_text(f'{version}\n', encoding='utf-8')
    manifests = {
        '.codex-plugin/plugin.json': {
            'name': 'smartkit', 'version': version,
            'skills': './skills/',
        },
        '.cursor-plugin/plugin.json': {
            'name': 'smartkit', 'version': version,
            'skills': './skills/',
        },
        '.claude-plugin/plugin.json': {
            'name': 'smartkit', 'version': version,
            'skills': './skills/',
        },
        '.qoder-plugin/plugin.json': {
            'name': 'smartkit', 'version': version,
            'skills': './skills/',
        },
    }
    for relative, document in manifests.items():
        (root / relative).write_text(json.dumps(document), encoding='utf-8')
    (root / 'skills' / 'registry.json').write_text(
        json.dumps({
            'custom': [{
                'id': 'smartkit/setup-project-agents',
                'path': 'setup-project-agents',
            }],
            'external_sources': [],
        }),
        encoding='utf-8',
    )
    (root / 'setup-assets' / 'catalog' / 'assets.json').write_text(
        json.dumps(
            {
                'plugin': {
                    'id': 'smartkit',
                    'version': version,
                    'repository': CANONICAL_REPOSITORY,
                    'ref': 'master',
                },
                'assets': [
                    {
                        'id': 'control-plane',
                        'kind': 'skill',
                        'skill': 'smartkit/setup-project-agents',
                        'control_plane': True,
                    }
                ],
            }
        ),
        encoding='utf-8',
    )
    for name in ('harnesses.json', 'project-config.schema.json'):
        (root / 'setup-assets' / 'catalog' / name).write_text('{}\n', encoding='utf-8')


class SetupSourceTest(unittest.TestCase):
    def test_validate_source_rejects_symlinked_root_git_and_entrypoint(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temporary = Path(temp_dir)
            source = temporary / 'source'
            write_valid_source(source)
            alias = temporary / 'alias'
            alias.symlink_to(source, target_is_directory=True)
            with self.assertRaises(InvalidSource):
                validate_source(alias)

            source.joinpath('.git').symlink_to(temporary / 'outside', target_is_directory=True)
            with self.assertRaises(InvalidSource):
                validate_source(source)

            source.joinpath('.git').unlink()
            entrypoint = source / 'skills' / 'setup-project-agents' / 'scripts' / 'setup_project_agents.py'
            entrypoint.unlink()
            entrypoint.symlink_to(temporary / 'outside.py')
            with self.assertRaises(InvalidSource):
                validate_source(source)

    def test_validate_source_confines_link_checks_to_consumed_trees(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temporary = Path(temp_dir)
            source = temporary / 'source'
            write_valid_source(source)
            outside = temporary / 'outside'
            outside.mkdir()

            unrelated = source / 'docs' / 'current'
            unrelated.parent.mkdir()
            unrelated.symlink_to(outside, target_is_directory=True)
            self.assertEqual(validate_source(source), source)

            consumed = source / 'skills/write-rules-and-skills/references/current'
            consumed.symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(InvalidSource, 'source path'):
                validate_source(source)

    def test_validate_source_accepts_the_actual_plugin_root(self):
        self.assertEqual(validate_source(REPO_ROOT), REPO_ROOT)

    def test_installed_catalog_requires_the_plugin_identity_and_ignores_its_fetch_location(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_valid_source(root)
            path = root / 'setup-assets/catalog/assets.json'
            catalog = json.loads(path.read_bytes())
            catalog['plugin'].update(repository='https://example.invalid/plugin', ref='release')
            path.write_text(json.dumps(catalog), encoding='utf-8')
            self.assertEqual(validate_source(root), root)
            catalog['plugin']['id'] = 'different'
            path.write_text(json.dumps(catalog), encoding='utf-8')
            with self.assertRaisesRegex(InvalidSource, 'identity'):
                validate_source(root)

    def test_validate_source_accepts_linked_checkout(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            work = root / 'work'
            write_valid_source(work)
            run_git(work, 'init', '--quiet')
            run_git(work, 'add', '.')
            run_git(work, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                    'commit', '--quiet', '-m', 'setup source')
            linked = root / 'linked'
            run_git(work, 'worktree', 'add', '--quiet', '--detach', str(linked))
            self.assertTrue((linked / '.git').is_file())
            self.assertEqual(validate_source(work), work)
            self.assertEqual(validate_source(linked), linked)

    def test_skill_blueprint_resources_are_validated_but_rule_siblings_are_not(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            write_valid_source(source)
            catalog_path = source / 'setup-assets/catalog/assets.json'
            catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
            catalog['assets'].extend([
                {'id': 'skill-blueprint', 'kind': 'blueprint',
                 'source': 'setup-assets/blueprints/example/SKILL.md',
                 'target': '.agents/skills/example/SKILL.md'},
                {'id': 'rule-blueprint', 'kind': 'blueprint',
                 'source': 'setup-assets/blueprints/rules/example.md',
                 'target': '.agents/rules/example.md', 'metadata': {
                     'section': 'project', 'loading': 'always',
                     'cursor': {'alwaysApply': True}, 'github': {'applyTo': '**'},
                 }},
            ])
            catalog_path.write_text(json.dumps(catalog), encoding='utf-8')
            entry = source / 'setup-assets/blueprints/example/SKILL.md'
            entry.parent.mkdir(parents=True)
            entry.write_bytes(b'blueprint')
            rule = source / 'setup-assets/blueprints/rules/example.md'
            rule.parent.mkdir(parents=True)
            rule.write_bytes(b'rule')
            outside = root / 'outside'
            outside.mkdir()
            try:
                (rule.parent / 'ignored').symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest('symlinks are unavailable')
            self.assertEqual(validate_source(source), source)
            (entry.parent / 'target').symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(InvalidSource, 'source path'):
                validate_source(source)

    def test_validate_source_requires_a_direct_toml_plugin_agent_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / 'source'
            write_valid_source(source)
            catalog_path = source / 'setup-assets/catalog/assets.json'
            catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
            catalog['assets'].append({
                'id': 'plugin-agents-codex',
                'kind': 'agent',
                'source': 'agents/codex',
                'target': '.codex/agents',
                'harnesses': ['codex'],
            })
            catalog_path.write_text(json.dumps(catalog), encoding='utf-8')
            agent_source = source / 'agents/codex'
            agent_source.parent.mkdir()
            agent_source.write_text('not a directory\n', encoding='utf-8')

            with self.assertRaisesRegex(
                InvalidSource, 'Plugin Agent source is not a directory'
            ):
                validate_source(source)

            agent_source.unlink()
            agent_source.mkdir()
            (agent_source / 'README.md').write_text('not an adapter\n', encoding='utf-8')
            with self.assertRaisesRegex(
                InvalidSource, 'only direct TOML adapters'
            ):
                validate_source(source)

    def test_validate_source_requires_complete_maintenance_resources(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            for index, filename in enumerate((
                'SKILL.md', 'scripts/maintain.py', 'scripts/project_config/__init__.py',
                'scripts/project_config/project_configuration.py',
                'scripts/project_config/project_configuration_cli.py',
                'scripts/project_config/repository.py',
            )):
                with self.subTest(filename=filename):
                    source = Path(temp_dir) / f'source-{index}'
                    write_valid_source(source)
                    (source / 'skills/maintain-project-config' / filename).unlink()
                    with self.assertRaises(InvalidSource):
                        validate_source(source)

    def test_validate_source_requires_complete_vendored_tomli(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            for index, relative in enumerate(VENDORED_TOMLI_FILES):
                with self.subTest(relative=relative):
                    source = Path(temp_dir) / f'source-{index}'
                    write_valid_source(source)
                    (source / relative).unlink()

                    with self.assertRaises(InvalidSource):
                        validate_source(source)

    def test_validate_source_requires_exact_harness_manifest_roots(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cases = (
                ('.codex-plugin/plugin.json', {'rules': './rules/'}),
                ('.cursor-plugin/plugin.json', {'rules': '../rules/'}),
                ('.claude-plugin/plugin.json', {'agents': '../agents/'}),
                ('.claude-plugin/plugin.json', {'agents': None}),
                ('.qoder-plugin/plugin.json', {'agents': '../agents/'}),
                ('.qoder-plugin/plugin.json', {'rules': './rules/'}),
            )
            for index, (relative, updates) in enumerate(cases):
                with self.subTest(relative=relative, updates=updates):
                    source = Path(temp_dir) / f'source-{index}'
                    write_valid_source(source)
                    path = source / relative
                    document = json.loads(path.read_text(encoding='utf-8'))
                    document.update(updates)
                    path.write_text(json.dumps(document), encoding='utf-8')
                    with self.assertRaises(InvalidSource):
                        validate_source(source)


if __name__ == '__main__':
    unittest.main()
