import json
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
sys.path.insert(0, str(REPO_ROOT / 'skills/maintain-project-config/scripts'))
sys.path.insert(0, str(REPO_ROOT / 'skills' / 'setup-project-agents' / 'scripts'))

from project_state.models import ContractError
from project_state.catalog import load_catalog, parse_asset, safe_relative
from project_config.catalog import load_project_config


class SetupCatalogTest(unittest.TestCase):
    def test_maintenance_binding_is_optional_and_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            for binding in ({'mode': 'local'}, {'mode': 'local-only'}, {'mode': 'repository', 'repository': 'owner/config',
                                             'branch': 'main', 'entryDirectory': 'projects/app'},
                            {'mode': 'repository', 'repository': 'https://enterprise.example/owner/config.git',
                             'branch': 'main', 'entryDirectory': 'projects/app'}):
                path.write_text(json.dumps({'maintenance': binding}), encoding='utf-8')
                config = load_project_config(path, catalog=load_catalog(REPO_ROOT))
                self.assertEqual(config.maintenance.mode, binding['mode'])
            for binding in ({'mode': 'repository', 'repository': 'owner/config', 'branch': 'main', 'entry': 'app'},
                            {'mode': 'other'}, {'mode': 'local', 'entry': 'x'}, {'mode': 'local-only', 'repository': 'owner/config'},
                            {'mode': 'repository', 'repository': 'owner/config', 'branch': '../x', 'entryDirectory': 'config/a'},
                            *({'mode': 'repository', 'repository': repo, 'branch': 'main', 'entryDirectory': 'config/a'}
                              for repo in ('https://secret@github.com/a/b',
                                           'https://-enterprise.example/a/b',
                                           'https://enterprise..example/a/b',
                                           'https://enterprise.example/a/b?token=secret',
                                           'https://enterprise.example:443/a/b',
                                           'https://enterprise.example/a/b.git.git'))):
                path.write_text(json.dumps({'maintenance': binding}), encoding='utf-8')
                with self.assertRaises(ValueError):
                    load_project_config(path, catalog=load_catalog(REPO_ROOT))

    def test_rule_entry_defaults_and_restricts_selection_to_root_entry_documents(self):
        schema = json.loads((REPO_ROOT / 'setup-assets/catalog/project-config.schema.json').read_bytes())
        selection = schema['properties']['ruleEntry']
        self.assertEqual(set(selection['enum']), {'AGENTS.md', 'AGENTS.local.md'})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            for document, expected in (({}, 'AGENTS.md'), ({'ruleEntry': 'AGENTS.md'}, 'AGENTS.md'),
                                       ({'ruleEntry': 'AGENTS.local.md'}, 'AGENTS.local.md')):
                with self.subTest(document=document):
                    path.write_text(json.dumps(document), encoding='utf-8')
                    config = load_project_config(path, catalog=load_catalog(REPO_ROOT))
                    self.assertEqual(config.rule_entry, PurePosixPath(expected))
            for value in (None, False, [], {}, 1, '', '../AGENTS.local.md', './AGENTS.local.md',
                          '/AGENTS.local.md', '.agents/AGENTS.local.md', 'CLAUDE.md', 'agents.local.md'):
                with self.subTest(value=value):
                    path.write_text(json.dumps({'ruleEntry': value}), encoding='utf-8')
                    with self.assertRaises(ContractError):
                        load_project_config(path, catalog=load_catalog(REPO_ROOT))

    def test_project_settings_are_scoped_native_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            path.write_text(json.dumps({'settings': [{'path': '.codex/config.toml',
                                                      'key': 'model', 'value': 'chosen-model'}]}), encoding='utf-8')
            config = load_project_config(path, catalog=load_catalog(REPO_ROOT))
            self.assertEqual(config.settings[0].key, 'model')
            for setting in ({'path': [], 'key': 'model', 'value': 'x'},
                            {'path': '../config.toml', 'key': 'model', 'value': 'x'},
                            {'path': '.codex/config.toml', 'key': 'agents.worker', 'value': 'x'},
                            {'path': '.codex/config.toml', 'key': 'mcp_servers.x', 'value': 'x'}):
                path.write_text(json.dumps({'settings': [setting]}), encoding='utf-8')
                with self.assertRaises(ValueError):
                    load_project_config(path, catalog=load_catalog(REPO_ROOT))

    def test_project_config_parses_typed_project_agents(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'config.json'
            path.write_text(json.dumps({
                'agents': [{
                    'id': 'l10n',
                    'source': '.agents/agents/l10n.md',
                    'description': 'Project-local agent: l10n',
                    'harnesses': {
                        'codex': {
                            'model': 'gpt-5.6-terra',
                            'model_reasoning_effort': 'medium',
                            'sandbox_mode': 'workspace-write',
                        },
                        'cursor': {'readonly': False},
                        'copilot': {'disable_model_invocation': False},
                    },
                }],
            }), encoding='utf-8')

            config = load_project_config(path, catalog=load_catalog(REPO_ROOT))

            self.assertEqual(len(config.agents), 1)
            agent = config.agents[0]
            self.assertEqual(agent.id, 'l10n')
            self.assertEqual(agent.source.as_posix(), '.agents/agents/l10n.md')
            self.assertEqual(agent.codex.model, 'gpt-5.6-terra')
            self.assertEqual(agent.codex.model_reasoning_effort, 'medium')
            self.assertFalse(agent.cursor.readonly)
            self.assertFalse(agent.copilot.disable_model_invocation)

    def test_project_config_rejects_invalid_project_agents(self):
        invalid_agents = (
            {'id': 'l10n', 'source': '.agents/agents/other.md', 'description': 'x',
             'harnesses': {'cursor': {'readonly': False}}},
            {'id': 'l10n', 'source': '../l10n.md', 'description': 'x',
             'harnesses': {'cursor': {'readonly': False}}},
            {'id': 'l10n', 'source': '.agents/agents/l10n.md', 'description': 'x',
             'harnesses': {}},
            {'id': 'l10n', 'source': '.agents/agents/l10n.md', 'description': 'x',
             'harnesses': {'cursor': {'readonly': 'false'}}},
            {'id': 'l10n', 'source': '.agents/agents/l10n.md', 'description': 'x',
             'harnesses': {'codex': {}}},
            {'id': 'l10n', 'source': '.agents/agents/l10n.md', 'description': 'x',
             'harnesses': {'copilot': {'disable_model_invocation': False, 'extra': True}}},
        )
        for agent in invalid_agents:
            with self.subTest(agent=agent), tempfile.TemporaryDirectory() as temp_dir:
                path = Path(temp_dir) / 'config.json'
                path.write_text(json.dumps({
                    'agents': [agent],
                }), encoding='utf-8')
                with self.assertRaises(ContractError):
                    load_project_config(path, catalog=load_catalog(REPO_ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'config.json'
            agent = {
                'id': 'l10n', 'source': '.agents/agents/l10n.md', 'description': 'x',
                'harnesses': {'cursor': {'readonly': False}},
            }
            path.write_text(json.dumps({
                'agents': [agent, agent],
            }), encoding='utf-8')
            with self.assertRaisesRegex(ContractError, 'duplicate ids'):
                load_project_config(path, catalog=load_catalog(REPO_ROOT))

    def test_project_config_rejects_retired_platforms_field(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'config.json'
            path.write_text(json.dumps({
                'mcp': [{
                    'id': 'inspector',
                    'command': 'inspector',
                    'platforms': ['codex'],
                }],
            }), encoding='utf-8')
            with self.assertRaisesRegex(ContractError, 'unknown.*platforms'):
                load_project_config(path, catalog=load_catalog(REPO_ROOT))

    def test_project_config_parses_typed_mcp_servers_and_readiness(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'config.json'
            path.write_text(json.dumps({
                'mcp': [
                        {
                            'id': 'inspector',
                            'command': 'cache/inspector.exe',
                            'args': ['--port', '8181'],
                            'env': ['INSPECTOR_TOKEN'],
                            'readiness': {
                                'harnesses': ['codex', 'cursor'],
                                'operatingSystems': ['windows'],
                                'checks': [
                                    {'kind': 'command-exists', 'command': 'inspector'},
                                    {
                                        'kind': 'runtime-version',
                                        'runtime': 'node',
                                        'minimum': '18.0.0',
                                    },
                                    {
                                        'kind': 'workspace-path',
                                        'path': 'cache/inspector.exe',
                                        'executable': True,
                                    },
                                    {
                                        'kind': 'environment-variable',
                                        'name': 'INSPECTOR_TOKEN',
                                    },
                                ],
                            },
                            'overrides': [
                                {
                                    'when': {
                                        'harnesses': ['cursor'],
                                        'operatingSystems': ['windows'],
                                    },
                                    'set': {
                                        'command': '${workspaceFolder}/cache/inspector.exe'
                                    },
                                },
                                {
                                    'when': {'operatingSystems': ['linux']},
                                    'set': {'command': 'cache/inspector'},
                                },
                            ],
                        },
                        {
                            'id': 'sentry',
                            'url': 'https://mcp.sentry.dev/mcp',
                        },
                    ],
            }), encoding='utf-8')

            config = load_project_config(path, catalog=load_catalog(REPO_ROOT))

            self.assertEqual([server.id for server in config.mcp_servers], ['inspector', 'sentry'])
            inspector = config.mcp_servers[0]
            self.assertEqual(inspector.env, ('INSPECTOR_TOKEN',))
            self.assertEqual(
                inspector.overrides[0].command,
                '${workspaceFolder}/cache/inspector.exe',
            )
            self.assertEqual(
                [harness.value for harness in inspector.overrides[0].harnesses or ()],
                ['cursor'],
            )
            self.assertEqual(
                [item.value for item in inspector.overrides[0].operating_systems or ()],
                ['windows'],
            )
            self.assertIsNone(inspector.overrides[1].harnesses)
            self.assertEqual(inspector.transport.value, 'stdio')
            self.assertEqual(
                [harness.value for harness in inspector.readiness.harnesses or ()],
                ['codex', 'cursor'],
            )
            self.assertEqual(
                [item.value for item in inspector.readiness.operating_systems or ()],
                ['windows'],
            )
            self.assertEqual(
                [check['kind'] for check in inspector.readiness.checks or ()],
                [
                    'command-exists',
                    'runtime-version',
                    'workspace-path',
                    'environment-variable',
                ],
            )
            self.assertIsNone(config.mcp_servers[1].readiness)

    def test_project_config_rejects_untyped_or_inconsistent_mcp_contracts(self):
        invalid_servers = (
            {'id': 'bad', 'command': 'x', 'shell': 'echo unsafe'},
            {'id': 'bad', 'command': 'x', 'url': 'https://example.invalid'},
            {'id': 'bad', 'url': 'file:///tmp/server'},
            {'id': 'bad'},
            {
                'id': 'bad', 'url': 'https://example.invalid',
                'overrides': [{
                    'when': {'harnesses': ['codex']},
                    'set': {'command': 'bridge'},
                }],
            },
            {
                'id': 'bad', 'command': 'x',
                'harnesses': ['codex', 'codex'],
            },
            {
                'id': 'bad', 'command': 'x',
                'env': ['TOKEN', 'TOKEN'],
            },
            {
                'id': 'bad', 'command': 'x',
                'harnesses': ['codex'],
                'overrides': [{
                    'when': {'harnesses': ['cursor']},
                    'set': {'command': 'y'},
                }],
            },
            {
                'id': 'bad', 'command': 'x',
                'overrides': [{
                    'when': {'harnesses': ['vscode']},
                    'set': {'command': 'y'},
                }],
            },
            {'id': 'bad', 'command': 'x', 'overrides': {'codex': {'command': 'y'}}},
            {
                'id': 'bad', 'command': 'x',
                'overrides': [{'when': {}, 'set': {'command': 'y'}}],
            },
            {
                'id': 'bad', 'command': 'x',
                'overrides': [{
                    'when': {'operatingSystems': ['macos']},
                    'set': {'command': 'y'},
                }],
            },
            {
                'id': 'bad', 'command': 'x',
                'overrides': [{
                    'when': {'operatingSystems': ['windows']},
                    'set': {},
                }],
            },
            {
                'id': 'bad', 'command': 'x', 'harnesses': ['codex'],
                'readiness': {'harnesses': ['cursor']},
            },
            {
                'id': 'bad', 'command': 'x',
                'readiness': {'operatingSystems': ['macos']},
            },
            {
                'id': 'bad', 'command': 'x',
                'readiness': {'checks': {'kind': 'command-exists', 'command': 'x'}},
            },
            {
                'id': 'bad', 'command': 'x',
                'readiness': {'checks': [{'kind': 'workspace-path', 'path': '../x'}]},
            },
            {
                'id': 'bad', 'command': 'x',
                'readiness': {
                    'checks': [{'kind': 'environment-variable', 'name': 'BAD-NAME'}]
                },
            },
        )
        for server in invalid_servers:
            with self.subTest(server=server), tempfile.TemporaryDirectory() as temp_dir:
                path = Path(temp_dir) / 'config.json'
                path.write_text(json.dumps({
                    'mcp': [server],
                }), encoding='utf-8')
                with self.assertRaises(ContractError):
                    load_project_config(path, catalog=load_catalog(REPO_ROOT))

    def test_project_stdio_mcp_preserves_duplicate_arguments(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'config.json'
            path.write_text(json.dumps({
                'mcp': [{
                    'id': 'example', 'command': 'runner',
                    'args': ['--flag', '--flag'],
                }],
            }), encoding='utf-8')

            config = load_project_config(path, catalog=load_catalog(REPO_ROOT))

            self.assertEqual(config.mcp_servers[0].args, ('--flag', '--flag'))

    def test_catalog_excludes_setup_control_plane(self):
        catalog = load_catalog(REPO_ROOT)

        targets = {
            asset.target.as_posix()
            for asset in catalog.assets
            if asset.target is not None
        }

        self.assertNotIn('.agents/skills/setup-project-agents', targets)
        self.assertFalse(any(target.startswith('docs/agents/') for target in targets))
        for asset in catalog.assets:
            with self.subTest(asset=asset.id):
                if asset.id == 'control-plane':
                    self.assertEqual(asset.skill_id, 'smartkit/setup-project-agents')
                    self.assertEqual(asset.source.as_posix(), 'skills/setup-project-agents')
                    self.assertTrue(asset.control_plane)
                    self.assertIsNone(asset.target)
                elif asset.kind == 'agent':
                    self.assertEqual(
                        asset.source.as_posix(),
                        'agents/codex',
                    )
                    self.assertEqual(
                        asset.target.as_posix(),
                        '.codex/agents',
                    )
                    self.assertEqual(
                        tuple(harness.value for harness in asset.harnesses),
                        ('codex',),
                    )
                elif asset.kind in {'rule', 'skill', 'blueprint', 'template', 'wrapper'}:
                    self.assertTrue(asset.source.as_posix().startswith('setup-assets/'))

        self.assertEqual(
            {
                asset.source.as_posix()
                for asset in catalog.assets
                if asset.source.as_posix().startswith('skills/setup-matt-pocock-skills/')
            },
            set(),
        )

    def test_project_config_loads_current_project_selections(self):
        config = load_project_config(None, catalog=load_catalog(REPO_ROOT))

        self.assertEqual(config.selected_rules, ())
        self.assertEqual(config.selected_skills, ())
        self.assertNotIn('setup-project-agents', config.selected_skills)
        self.assertEqual(config.external_skills, ())
        self.assertEqual(config.agents, ())

    def test_catalog_rejects_escape_and_absolute_targets(self):
        for target in ('../escape', '/tmp/escape', 'C:/escape'):
            with self.subTest(target=target):
                with self.assertRaisesRegex(ContractError, 'relative path'):
                    parse_asset(
                        {
                            'id': 'bad',
                            'kind': 'file',
                            'source': 'README.md',
                            'target': target,
                        }
                    )

    def test_asset_parser_rejects_unknown_fields_and_control_plane_target(self):
        with self.assertRaisesRegex(ContractError, 'unknown asset fields'):
            parse_asset(
                {
                    'id': 'bad',
                    'kind': 'file',
                    'source': 'README.md',
                    'target': 'README.md',
                    'extra': True,
                }
            )

        with self.assertRaisesRegex(ContractError, 'control-plane'):
            parse_asset(
                {
                    'id': 'control-plane',
                    'kind': 'skill',
                    'skill': 'smartkit/setup-project-agents',
                    'target': '.agents/skills/setup-project-agents',
                    'control_plane': True,
                },
                custom_skill_sources={
                    'smartkit/setup-project-agents': PurePosixPath(
                        'skills/setup-project-agents'
                    )
                },
            )

    def test_plugin_agent_asset_contract_is_codex_only(self):
        valid = {
            'id': 'plugin-agents-codex',
            'kind': 'agent',
            'source': 'agents/codex',
            'target': '.codex/agents',
            'harnesses': ['codex'],
        }
        self.assertEqual(parse_asset(valid).target.as_posix(), valid['target'])

        invalid = (
            {'source': 'agents/cursor'},
            {'source': 'agents/codex/change-set-verifier.toml'},
            {'target': '.cursor/agents'},
            {'target': '.codex/agents/change-set-verifier.toml'},
            {'harnesses': ['cursor']},
            {'harnesses': ['codex', 'cursor']},
        )
        for override in invalid:
            with self.subTest(override=override):
                candidate = {**valid, **override}
                with self.assertRaisesRegex(ContractError, 'plugin Agent asset'):
                    parse_asset(candidate)

        with self.assertRaisesRegex(ContractError, 'unknown asset fields: mode'):
            parse_asset({**valid, 'mode': 'copy'})

    def test_control_plane_resolves_custom_skill_id_through_registry_mapping(self):
        asset = {
            'id': 'control-plane',
            'kind': 'skill',
            'skill': 'smartkit/setup-project-agents',
            'control_plane': True,
        }
        parsed = parse_asset(
            asset,
            custom_skill_sources={
                'smartkit/setup-project-agents': PurePosixPath(
                    'skills/setup-project-agents'
                )
            },
        )

        self.assertEqual(parsed.skill_id, 'smartkit/setup-project-agents')
        self.assertEqual(parsed.source, PurePosixPath('skills/setup-project-agents'))
        with self.assertRaisesRegex(ContractError, 'unknown custom Skill'):
            parse_asset(asset, custom_skill_sources={})

    def test_asset_metadata_is_strictly_typed_and_available_to_renderers(self):
        parsed = parse_asset(
            {
                'id': 'rule',
                'kind': 'rule',
                'source': 'rules/rule.md',
                'target': '.agents/rules/rule.md',
                'metadata': {
                    'section': 'global',
                    'loading': 'always', 'description': 'Project tooling and verification.',
                    'cursor': {
                        'description': 'A rule',
                        'alwaysApply': True,
                    },
                    'github': {'applyTo': '**'},
                },
            }
        )
        self.assertEqual(parsed.metadata['section'], 'global')
        self.assertEqual(parsed.metadata['cursor']['alwaysApply'], True)

        for metadata, message in (
            ([], 'metadata must be an object'),
            ({'unknown': True}, 'unknown rule metadata fields'),
            ({
                'section': 'global', 'loading': 'always', 'description': 'Project tooling and verification.',
                'cursor': {'description': 'A rule', 'alwaysApply': 'yes'},
                'github': {'applyTo': '**'},
            }, 'alwaysApply must be true'),
        ):
            with self.subTest(metadata=metadata):
                with self.assertRaisesRegex(ContractError, message):
                    parse_asset(
                        {
                            'id': 'rule',
                            'kind': 'rule',
                            'source': 'rules/rule.md',
                            'target': '.agents/rules/rule.md',
                            'metadata': metadata,
                        }
                    )

    def test_rule_and_project_rule_blueprint_metadata_are_complete(self):
        rule_metadata = {
            'section': 'global',
            'loading': 'always', 'description': 'Project tooling and verification.',
            'cursor': {'description': 'A rule', 'alwaysApply': True},
            'github': {'applyTo': '**'},
        }
        rule = {
            'id': 'rule',
            'kind': 'rule',
            'source': 'rules/rule.md',
            'target': '.agents/rules/rule.md',
            'metadata': rule_metadata,
        }
        for field in ('section', 'loading', 'cursor', 'github'):
            with self.subTest(rule_field=field):
                candidate = dict(rule)
                candidate['metadata'] = dict(rule_metadata)
                del candidate['metadata'][field]
                with self.assertRaises(ContractError):
                    parse_asset(candidate)
        for parent, field in (('cursor', 'description'), ('cursor', 'alwaysApply'), ('github', 'applyTo')):
            with self.subTest(parent=parent, field=field):
                candidate = dict(rule)
                candidate['metadata'] = {**rule_metadata, parent: dict(rule_metadata[parent])}
                del candidate['metadata'][parent][field]
                with self.assertRaises(ContractError):
                    parse_asset(candidate)
        for key, value in (
            ('section', 'unknown'), ('strength', 'Mandatory'), ('loading', 'sometimes'),
            ('loading', True), ('loading', 'on-demand'),
            ('description', ''), ('description', True), ('read_when', 'Always'),
        ):
            with self.subTest(key=key):
                candidate = dict(rule)
                candidate['metadata'] = {**rule_metadata, key: value}
                with self.assertRaises(ContractError):
                    parse_asset(candidate)

        blueprint = {
            'id': 'project-rule', 'kind': 'blueprint', 'source': 'blueprints/rule.md',
            'target': '.agents/rules/project.md',
            'metadata': {
                'section': 'project', 'loading': 'always', 'description': 'Project work',
                'cursor': {'alwaysApply': True}, 'github': {'applyTo': '**'},
            },
        }
        self.assertEqual(parse_asset(blueprint).metadata['section'], 'project')
        always = {**blueprint, 'metadata': {**blueprint['metadata'], 'loading': 'always'}}
        del always['metadata']['description']
        self.assertEqual(parse_asset(always).metadata['loading'], 'always')
        for asset in (rule, blueprint):
            for parent, field, value in (
                ('cursor', 'alwaysApply', False),
                ('cursor', 'globs', '**/*.py'),
                ('github', 'applyTo', '**/*.py'),
            ):
                with self.subTest(kind=asset['kind'], parent=parent, field=field):
                    metadata = asset['metadata']
                    candidate = {**asset, 'metadata': {
                        **metadata, parent: {**metadata[parent], field: value},
                    }}
                    with self.assertRaises(ContractError):
                        parse_asset(candidate)
        blueprint['metadata']['section'] = 'base'
        with self.assertRaises(ContractError):
            parse_asset(blueprint)
        with self.assertRaises(ContractError):
            parse_asset({
                'id': 'skill-blueprint', 'kind': 'blueprint', 'source': 'blueprints/skill.md',
                'target': '.agents/skills/skill/SKILL.md',
                'metadata': {'section': 'project'},
            })

    def test_catalog_and_config_reject_unknown_top_level_fields(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / 'VERSION').write_text('0.1.0\n', encoding='utf-8')
            (root / 'setup-assets' / 'catalog').mkdir(parents=True)
            (root / 'setup-assets' / 'catalog' / 'assets.json').write_text(
                json.dumps(
                    {
                        'plugin': {
                            'id': 'smartkit',
                            'version': '0.1.0',
                            'repository': 'https://github.com/wenyue/SmartKit.git',
                            'ref': 'main',
                        },
                        'assets': [],
                        'unexpected': True,
                    }
                ),
                encoding='utf-8',
            )
            with self.assertRaisesRegex(ContractError, 'unknown catalog fields'):
                load_catalog(root)

            catalog = load_catalog(REPO_ROOT)
            config_path = root / 'config.json'
            config_path.write_text(
                json.dumps({'unknown': True}), encoding='utf-8'
            )
            with self.assertRaisesRegex(ContractError, 'unknown project config fields'):
                load_project_config(config_path, catalog=catalog)

            config_path.write_text(
                json.dumps({'harnesses': ['codex']}), encoding='utf-8'
            )
            with self.assertRaisesRegex(ContractError, 'unknown project config fields'):
                load_project_config(config_path, catalog=catalog)

            config_path.write_text(
                json.dumps({'hooks_enabled': True}), encoding='utf-8'
            )
            with self.assertRaisesRegex(ContractError, 'unknown project config fields'):
                load_project_config(config_path, catalog=catalog)

    def test_catalog_uses_semver_2_for_version_and_plugin_version(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / 'setup-assets' / 'catalog').mkdir(parents=True)
            (root / 'skills').mkdir()
            (root / 'skills' / 'registry.json').write_text(
                json.dumps({'custom': [], 'external_sources': []}),
                encoding='utf-8',
            )
            catalog_path = root / 'setup-assets' / 'catalog' / 'assets.json'

            for version in (
                '1.0.0',
                '1.0.0-alpha.1',
                '1.0.0-rc.1+build.7',
            ):
                with self.subTest(valid=version):
                    (root / 'VERSION').write_text(f'{version}\n', encoding='utf-8')
                    catalog_path.write_text(
                        json.dumps(
                            {
                                'plugin': {
                                    'id': 'smartkit',
                                    'version': version,
                                    'repository': 'https://example.invalid/agents.git',
                                    'ref': 'main',
                                },
                                'assets': [],
                            }
                        ),
                        encoding='utf-8',
                    )
                    self.assertEqual(load_catalog(root).plugin_version, version)

            for version in (
                '01.0.0',
                '1.01.0',
                '1.0.01',
                '1.0.0-alpha..1',
                '1١.0.0',
                '1.0.0-1١',
            ):
                with self.subTest(invalid=version):
                    (root / 'VERSION').write_text(f'{version}\n', encoding='utf-8')
                    catalog_path.write_text(
                        json.dumps(
                            {
                                'plugin': {
                                    'id': 'smartkit',
                                    'version': version,
                                    'repository': 'https://example.invalid/agents.git',
                                    'ref': 'main',
                                },
                                'assets': [],
                            }
                        ),
                        encoding='utf-8',
                    )
                    with self.assertRaisesRegex(ContractError, 'semantic version'):
                        load_catalog(root)

    def test_safe_relative_rejects_windows_unsafe_segments_and_keeps_wrappers(self):
        for value in (
            'rules/bad\x00name.md',
            'rules/bad\nname.md',
            'rules/bad:name.md',
            'rules/bad?.md',
            'rules/bad*.md',
            'rules/bad".md',
            'rules/bad<name>.md',
            'rules/bad|name.md',
            'rules/trailing .md ',
            'rules/trailing..',
            'rules/CON.md',
            'rules/prn.txt',
            'rules/AUX',
            'rules/NUL.data',
            'rules/COM1.json',
            'rules/lpt9.cfg',
            'rules/COM¹.txt',
            'rules/COM²',
            'rules/COM³.cfg',
            'rules/LPT¹.txt',
            'rules/lpt²',
            'rules/LPT³.md',
        ):
            with self.subTest(value=value):
                with self.assertRaises(ContractError):
                    safe_relative(value, 'path')

        self.assertEqual(
            safe_relative('.cursor/rules/{rule-name}.mdc', 'path').as_posix(),
            '.cursor/rules/{rule-name}.mdc',
        )

    def test_project_external_skills_are_current_contracts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'config.json'
            path.write_text(
                json.dumps(
                    {
                        '$schema': 'project-config.schema.json',
                        'skills': [{
                            'source': 'getsentry/plugin-codex',
                            'ref': 'main',
                            'include': [
                                'plugins/sentry/skills/sentry-debug-issue',
                            ],
                        }],
                    }
                ),
                encoding='utf-8',
            )
            config = load_project_config(path, catalog=load_catalog(REPO_ROOT))
            external = {item.name: item for item in config.external_skills}
            self.assertEqual(set(external), {'sentry-debug-issue'})
            self.assertEqual(
                external['sentry-debug-issue'].path.as_posix(),
                'plugins/sentry/skills/sentry-debug-issue',
            )
            document = json.loads(path.read_text(encoding='utf-8'))
            document['skills'][0]['license'] = {'spdx': 'MIT', 'path': 'LICENSE'}
            path.write_text(json.dumps(document), encoding='utf-8')
            with self.assertRaisesRegex(ContractError, 'unknown external source fields: license'):
                load_project_config(path, catalog=load_catalog(REPO_ROOT))
            path.write_text(
                json.dumps(
                    {
                        'skills': [{'source': 'not-a-source', 'include': ['skill']}],
                    }
                ),
                encoding='utf-8',
            )
            with self.assertRaisesRegex(ContractError, 'owner/repository'):
                load_project_config(path, catalog=load_catalog(REPO_ROOT))

    def test_project_config_rejects_duplicate_external_destination(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'config.json'
            path.write_text(
                json.dumps(
                    {
                        'skills': [
                            {'source': 'example/one', 'ref': 'main', 'include': ['debug-mode']},
                            {'source': 'other/two', 'include': ['debug-mode']},
                        ],
                    }
                ),
                encoding='utf-8',
            )

            with self.assertRaisesRegex(ContractError, 'duplicate names'):
                load_project_config(path, catalog=load_catalog(REPO_ROOT))


class SetupMigrationTest(unittest.TestCase):
    def test_migration_guides_must_use_the_declared_version_file(self):
        from project_state.migrations import load_migrations
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            declarations = source / 'setup-assets/catalog/migrations.json'
            declarations.parent.mkdir(parents=True)
            with mock.patch('project_state.migrations.load_catalog', return_value=load_catalog(REPO_ROOT)):
                for guide in (
                    None,
                    'references/migrations.md#project-refresh-and-version-baseline',
                    'references/migrations/1_2_20.md',
                    'references/migrations/1_2_19.md#section',
                    '../migrations/1_2_19.md',
                    '/references/migrations/1_2_19.md',
                ):
                    with self.subTest(guide=guide):
                        declarations.write_text(json.dumps({'migrations': [
                            {'version': '1.2.19', 'guide': guide},
                        ]}), encoding='utf-8')
                        with self.assertRaisesRegex(ContractError, 'must reference'):
                            load_migrations(source)

    def test_missing_or_unreadable_version_guide_stops_migration_loading(self):
        from project_state.migrations import load_migrations
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            declarations = source / 'setup-assets/catalog/migrations.json'
            declarations.parent.mkdir(parents=True)
            declarations.write_text(json.dumps({'migrations': [
                {'version': '1.2.19', 'guide': 'references/migrations/1_2_19.md'},
            ]}), encoding='utf-8')
            guide = source / 'skills/setup-project-agents/references/migrations/1_2_19.md'
            guide.parent.mkdir(parents=True)
            with mock.patch('project_state.migrations.load_catalog', return_value=load_catalog(REPO_ROOT)):
                for content in (None, b'\xff'):
                    with self.subTest(content=content):
                        if content is not None:
                            guide.write_bytes(content)
                        with self.assertRaisesRegex(ContractError, 'guide is unavailable'):
                            load_migrations(source)

    def test_only_the_declared_executable_is_eligible(self):
        from project_state.migrations import applicable_migrations
        selected = applicable_migrations(REPO_ROOT, '1.2.9')
        self.assertEqual([x.version for x in selected if x.script], ['1.2.35', '1.2.36'])
        self.assertEqual([x.version for x in selected[:2]], ['1.2.19', '1.2.20'])
        self.assertEqual([x.version for x in applicable_migrations(REPO_ROOT, '1.2.35')], ['1.2.36'])
        self.assertFalse(applicable_migrations(REPO_ROOT, '1.2.36'))

    def test_release_declarations_select_all_crossed_migrations_not_every_new_version(self):
        from project_state.migrations import applicable_migrations, load_migrations, version_key
        migrations = load_migrations(REPO_ROOT)
        self.assertEqual([item.version for item in applicable_migrations(REPO_ROOT, '1.0.0')],
                         [item.version for item in migrations])
        self.assertEqual(applicable_migrations(REPO_ROOT, migrations[-1].version), ())
        self.assertEqual(applicable_migrations(REPO_ROOT, '9.0.0'), ())
        self.assertLess(version_key('1.2.19-rc.2'), version_key('1.2.19-rc.10'))
        self.assertLess(version_key('1.2.19-rc.10'), version_key('1.2.19'))
        self.assertEqual(version_key('1.2.19+build'), version_key('1.2.19'))

    def test_project_setup_baseline_is_not_inferred_from_plugin_version(self):
        from project_state.migrations import SetupStatus, SetupVersion, project_setup_version
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.assertIs(project_setup_version(target, REPO_ROOT), SetupStatus.UNINITIALIZED)
            folder = target / '.agents'
            folder.mkdir()
            (folder / 'smartkit.lock.json').write_text('{"sources":[],"assets":[]}', encoding='utf-8')
            self.assertIs(project_setup_version(target, REPO_ROOT), SetupStatus.BASELINE_REQUIRED)
            (folder / 'config.json').write_text('{}', encoding='utf-8')
            self.assertIs(project_setup_version(target, REPO_ROOT), SetupStatus.BASELINE_REQUIRED)
            (folder / 'config.json').write_text('{"setupVersion":"1.2.3"}', encoding='utf-8')
            self.assertEqual(project_setup_version(target, REPO_ROOT), SetupVersion('1.2.3'))
            (folder / 'config.json').write_text('{"setupVersion":"bogus"}', encoding='utf-8')
            with self.assertRaises(ValueError):
                project_setup_version(target, REPO_ROOT)

    def test_native_source_is_exclusive_and_shared_prompt_only_required_for_mapped_hosts(self):
        from project_config.catalog import parse_project_agents
        from project_config.models import NativeAgentConfig
        item = {'id':'local','description':'Local agent','harnesses':{
            'codex': {'native_source': '.agents/agents/local.codex.toml'}}}
        parsed = parse_project_agents([item])[0]
        self.assertIsNone(parsed.source)
        self.assertIsInstance(parsed.codex, NativeAgentConfig)
        item['harnesses']['codex']['model'] = 'duplicate-authority'
        with self.assertRaisesRegex(ValueError, 'exclusive'):
            parse_project_agents([item])
        item['harnesses'] = {'qoder': {}}
        with self.assertRaisesRegex(ValueError, 'source is required'):
            parse_project_agents([item])


if __name__ == '__main__':
    unittest.main()
