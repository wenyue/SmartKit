#!/usr/bin/env python
"""Deliver inline Rules and a semantic loading index through native host Hooks."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hook_language import text

if __package__:
    from .contract import HARNESSES, RuleConfigError, load_registry
else:
    from contract import HARNESSES, RuleConfigError, load_registry

RULE_FILE_START = '<smartkit-rule-file'
RULE_FILE_END = '</smartkit-rule-file>'


def plugin_root() -> Path:
    configured = (
        os.environ.get('PLUGIN_ROOT')
        or os.environ.get('QODER_PLUGIN_ROOT')
        or os.environ.get('CURSOR_PLUGIN_ROOT')
        or os.environ.get('CLAUDE_PLUGIN_ROOT')
    )
    return Path(configured).resolve() if configured else Path(__file__).resolve().parents[2]


def _prompt(name: str) -> str:
    return (Path(__file__).resolve().parent / 'prompts' / name).read_text(encoding='utf-8').rstrip('\r\n')


def context_for(root: Path, *, harness: str | None = None) -> str:
    """Render Rule bodies and pointers for a Hook's active Harness.

    Explicit inline and indexed modes apply to all Harnesses. Active-Harness
    Rules use the index unless the caller supplies their matching Harness.
    """
    if harness is not None and harness not in HARNESSES:
        raise RuleConfigError(f'unsupported Rule Harness: {harness}')
    rules = load_registry(root)
    web = root / 'runtime/local_web'
    entry = web / 'entries' / f'{harness}.py' if harness else web / '__main__.py'
    blocks = [
        _prompt('context-introduction.md'),
        '## SmartKit plugin resources\n\n'
        'Resource locations from this loaded installation (availability remains a prerequisite):\n\n'
        '```json\n' + json.dumps({
            'plugin_root': str(root.resolve()),
            'local_web': str(entry.resolve()),
        }, ensure_ascii=True, indent=2) + '\n```',
    ]
    indexed: list[dict[str, str]] = []
    for rule in rules:
        delivery = rule.get(
            'delivery', 'inline' if rule['id'].startswith('smartkit/core-') else 'indexed',
        )
        inline = delivery == 'inline' or (
            delivery == 'active-harness' and rule['id'] == f'smartkit/harness-{harness}'
        )
        if not inline:
            indexed.append(rule)
            continue
        text = (root / 'rules' / rule['source']).read_text(encoding='utf-8')
        if RULE_FILE_START in text or RULE_FILE_END in text:
            raise RuleConfigError(
                f'reserved Rule file wrapper delimiter in rules/{rule["source"]}'
            )
        body = text.rstrip('\r\n')
        blocks.append(
            f'{RULE_FILE_START} path="rules/{rule["source"]}">\n'
            f'{body}\n{RULE_FILE_END}'
        )
    if indexed:
        rows = [
            _prompt('rule-index-introduction.md'),
            '',
            '| Description | Rule ID | Source |',
            '| --- | --- | --- |',
        ]
        for rule in indexed:
            source = str((root / 'rules' / rule['source']).resolve())
            cells = (rule['description'], rule['id'], source)
            rows.append('| ' + ' | '.join(cell.replace('|', '\\|') for cell in cells) + ' |')
        blocks.append('\n'.join(rows))
    return '\n\n'.join(blocks) + '\n'


def _state_path(root: Path, payload: dict[str, object], harness: str) -> Path:
    session = (
        payload.get('session_id') or payload.get('sessionId') or payload.get('conversation_id')
    )
    identity = str(session) if session else f'{Path.cwd().resolve()}:{os.getppid()}'
    digest = hashlib.sha256(f'{root.resolve()}:{harness}:{identity}'.encode()).hexdigest()
    configured = os.environ.get('PLUGIN_DATA')
    base = Path(configured) if configured else Path(tempfile.gettempdir()) / 'smartkit-rule-state'
    return base / 'rule-compaction' / f'{digest}.json'


def _session_state(path: Path) -> dict[str, int]:
    if not path.exists():
        return {'context_generation': 0, 'restored_generation': 0}
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except OSError as error:
        raise RuleConfigError(f'cannot read Rule compaction state: {error}') from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuleConfigError(f'invalid Rule compaction state: {error}') from error
    if (
        not isinstance(value, dict)
        or set(value) != {'context_generation', 'restored_generation'}
        or any(type(item) is not int or item < 0 for item in value.values())
        or value['restored_generation'] > value['context_generation']
    ):
        raise RuleConfigError('invalid Rule compaction state')
    return value


def _store_session_state(path: Path, state: dict[str, int]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f'.{os.getpid()}.tmp')
        temporary.write_text(json.dumps(state, sort_keys=True) + '\n', encoding='utf-8')
        os.replace(temporary, path)
    except OSError as error:
        raise RuleConfigError(f'cannot write Rule compaction state: {error}') from error


def delivery(
    root: Path, payload: dict[str, object], event: str, harness: str,
) -> dict[str, object]:
    if harness not in HARNESSES:
        raise RuleConfigError(f'unsupported Rule Harness: {harness}')
    events = {'session'}
    if harness == 'codex':
        events.add('subagent')
    elif harness == 'copilot':
        events.update({'prompt', 'compact', 'tool', 'stop'})
    elif harness == 'cursor':
        events.update({'compact', 'tool', 'stop'})
    if event not in events:
        raise RuleConfigError(f'unsupported Rule delivery event for {harness}: {event}')

    if harness in {'copilot', 'cursor'}:
        state_path = _state_path(root, payload, harness)
        state = _session_state(state_path)
        if event == 'compact':
            state['context_generation'] += 1
            _store_session_state(state_path, state)
            return {}
        restore_required = state['restored_generation'] < state['context_generation']
        if event != 'session' and not restore_required:
            return {}
        if harness == 'cursor' and event == 'stop' and payload.get('status') != 'completed':
            return {}

    context = context_for(root, harness=harness)
    # Load the complete response before acknowledging this restoration.
    reason = ''
    if event in {'tool', 'stop'}:
        name = 'restore-before-tool.md' if event == 'tool' else 'restore-before-answer.md'
        reason = context + '\n' + _prompt(name)
    if harness in {'copilot', 'cursor'} and restore_required:
        state['restored_generation'] = state['context_generation']
        _store_session_state(state_path, state)

    if event in {'session', 'subagent'}:
        if harness == 'copilot':
            return {'additionalContext': context}
        if harness == 'cursor':
            return {'additional_context': context}
        return {'hookSpecificOutput': {
            'hookEventName': 'SubagentStart' if event == 'subagent' else 'SessionStart',
            'additionalContext': context,
        }}
    if event == 'prompt':
        original = str(payload.get('transformedPrompt') or payload.get('prompt') or '')
        return {'modifiedTransformedPrompt': f'{context}\n{original}'}
    if event == 'tool':
        if harness == 'cursor':
            return {'permission': 'deny', 'agent_message': reason}
        return {'permissionDecision': 'deny', 'permissionDecisionReason': reason}
    if harness == 'cursor':
        return {'followup_message': reason}
    return {'decision': 'block', 'reason': reason}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument('--harness', choices=HARNESSES, required=True)
    parser.add_argument(
        '--event', choices=('session', 'subagent', 'prompt', 'tool', 'compact', 'stop'), required=True,
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        payload = json.load(sys.stdin)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        print(text('SmartKit Rule delivery skipped: invalid Hook payload: ',
                   'Hook 输入无效，已跳过 SmartKit 规则注入。') + str(error), file=sys.stderr)
        return 1
    if not isinstance(payload, dict):
        print(
            text('SmartKit Rule delivery skipped: invalid Hook payload: expected a JSON object',
                 'Hook 输入应为 JSON 对象，已跳过 SmartKit 规则注入。'),
            file=sys.stderr,
        )
        return 1
    try:
        output = delivery(plugin_root(), payload, args.event, args.harness)
    except (OSError, UnicodeDecodeError, RuleConfigError) as error:
        print(text('SmartKit Rule delivery skipped: ', '已跳过 SmartKit 规则注入。') + str(error), file=sys.stderr)
        return 1
    encoded = json.dumps(output)
    if output:
        details = f'harness={args.harness}, event={args.event}, response_bytes={len(encoded.encode())}'
        print(text(
            f'SmartKit Rule delivery attempted: {details}. '
            'Host trust, acceptance, spill, and truncation remain host-owned; '
            'inspect the host Hook diagnostics if expected Rule behavior is absent.',
            f'SmartKit 已尝试注入规则（{details}）。客户端决定是否信任、接收、转存或截断响应。'
            '如果规则未生效，请查看客户端的 Hook 诊断信息。',
        ), file=sys.stderr)
    print(encoded)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
