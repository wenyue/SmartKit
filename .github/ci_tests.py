"""Select SmartKit CI tests for the checked-out merge result, or run a selected suite."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

# Setup and maintenance share a renderer, test fixtures and public entry points.
SETUP = (
    'test_setup_*', 'test_project_config*', 'test_maintenance_entry_point',
    'test_repository_upgrade', 'test_sync_project*', 'test_worktree_configuration',
    'test_recommended_tools', 'test_codegraph_runtime', 'test_config_backup_hook',
    'test_runtime_project_state', 'test_python_entry_points',
)
FEATURES = {
    'skills/setup-project-agents/scripts/': SETUP,
    'skills/maintain-project-config/scripts/': SETUP,
    'skills/setup-project-agents/references/migrations/': SETUP,
    'skills/review-for-humans/scripts/': ('test_review_completion',),
    'skills/create-worktree/scripts/': ('test_worktree_configuration', 'test_create_worktree_carry', 'test_python_entry_points'),
    'runtime/session_diagnostics/': ('test_session_gate_*', 'test_diagnose_agent_session', 'test_plugin_manifests', 'test_python_entry_points'),
    'skills/diagnose-agent-session/scripts/': ('test_diagnose_agent_session', 'test_python_entry_points'),
    'skills/write-rules-and-skills/scripts/': ('test_write_rules_and_skills_*', 'test_plugin_manifests', 'test_python_entry_points'),
    'skills/rule-markdown-writing/scripts/': ('test_chinese_markdown', 'test_markdown_rendering', 'test_plugin_manifests', 'test_python_entry_points'),
}
DOC_TESTS = (
    'test_plugin_manifests', 'test_markdown_rendering',
    'test_setup_source.SetupSourceTest.test_validate_source_accepts_the_actual_plugin_root',
)


def is_document(path: str, custom_skills: set) -> bool:
    if not path.endswith('.md'):
        return False
    if path.startswith(('docs/', 'openwiki/', 'contexts/', '.agents/')) or '/' not in path:
        return True
    mirror = path.endswith('.zh-CN.md')
    if mirror and path.startswith('rules/'):
        return True
    parts = path.split('/')
    if len(parts) < 3 or parts[0] != 'skills' or parts[1] not in custom_skills:
        return False
    if path.startswith('skills/setup-project-agents/references/migrations/'):
        return False
    if len(parts) == 3:
        return parts[2] in ('SKILL.md', 'SKILL.zh-CN.md', 'AUTHORING.md', 'AUTHORING.zh-CN.md')
    return parts[2] == 'references' or (mirror and parts[2] == 'examples')


def select(paths: list, custom_skills: set) -> str:
    patterns = set()
    for path in paths:
        if is_document(path, custom_skills):
            continue
        owners = [suite for prefix, suite in FEATURES.items() if path.startswith(prefix)]
        if path.startswith('tests/test_') and path.endswith('.py') and path.count('/') == 1:
            name = Path(path).stem
            owners = [suite for suite in FEATURES.values()
                      if any(fnmatch.fnmatchcase(name, pattern) for pattern in suite)]
        if not owners:
            return 'full'
        for suite in owners:
            patterns.update(suite)
    return ' '.join(sorted(patterns))


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args])


def runtime_key(suite: str, custom_skills: set) -> str:
    # Every tracked input contributes its mode and path. Only ordinary documentation
    # blobs may change without invalidating runtime results; docs are checked on every run.
    key = hashlib.sha256(suite.encode())
    for record in git('ls-tree', '-rz', 'HEAD').split(b'\0'):
        if record:
            metadata, path = record.split(b'\t', 1)
            mode = metadata.split()[0]
            if mode == b'100644' and is_document(os.fsdecode(path), custom_skills):
                record = mode + b'\t' + path
            key.update(b'\0' + record)
    return key.hexdigest()


def run_tests(patterns: tuple) -> None:
    modules = set()
    for pattern in patterns:
        if '*' not in pattern:
            modules.add(pattern)
            continue
        matched = list(Path('tests').glob(pattern + '.py'))
        if not matched:
            raise ValueError('No test modules match ' + pattern)
        modules.update(path.stem for path in matched)
    environment = dict(os.environ, PYTHONPATH=str(Path('tests').resolve()))
    subprocess.run([sys.executable, '-m', 'unittest', *sorted(modules)], env=environment, check=True)


def plan() -> None:
    custom = {skill['path'] for skill in json.loads(Path('skills/registry.json').read_bytes())['custom']}
    base = os.environ.get('DIFF_BASE', '')
    has_base = bool(base.strip('0')) and subprocess.run(
        ['git', 'cat-file', '-e', base + '^{commit}'], stderr=subprocess.DEVNULL,
    ).returncode == 0
    if has_base:
        paths = [os.fsdecode(p) for p in git('diff', '--no-renames', '--name-only', '-z', base, 'HEAD').split(b'\0') if p]
        subprocess.run(['git', 'diff', '--check', base, 'HEAD'], check=True)
    else:
        paths = []
        subprocess.run(['git', 'show', '--format=', '--check', 'HEAD'], check=True)

    # The candidate checker is for first-party Rules and Skills, not vendored
    # snapshots, generated Wiki pages, or examples with intentionally unresolved links.
    candidates = []
    for path in paths:
        source = path[len('docs/zh-CN/'):] if path.startswith('docs/zh-CN/') else path
        if (Path(path).is_file() and source.endswith('.md') and
                (source.startswith(('rules/', '.agents/rules/', '.agents/skills/', 'setup-assets/blueprints/'))
                 or (source.startswith('skills/') and source.split('/')[1] in custom))):
            candidates.append(path)
    if candidates:
        subprocess.run([sys.executable, 'skills/write-rules-and-skills/scripts/check_candidate.py', '--', *candidates], check=True)
    docs = DOC_TESTS
    if any(path.startswith(('skills/rule-', 'rules/')) for path in paths):
        docs += ('test_plugin_rules',)
    run_tests(docs)
    suite = select(paths, custom) if has_base and os.environ.get('FORCE_FULL') != 'true' else 'full'
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        print('suite=' + suite, file=output)
        print('key=' + runtime_key(suite, custom), file=output)
    print('Runtime tests:', suite or 'documentation only')


if __name__ == '__main__':
    if sys.argv[1:] == ['plan']:
        plan()
    elif sys.argv[1:] == ['run']:
        suite = os.environ['TEST_SUITE']
        if suite == 'full':
            subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py'], check=True)
        else:
            run_tests(tuple(suite.split()))
    else:
        sys.exit('Usage: ci_tests.py plan|run')
