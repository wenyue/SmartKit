#!/usr/bin/env python
"""Apply a native child verdict once to the original completed turn."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


REASONS = {
    'reasonable': ('task_scope', 'verified_progress'),
    'abnormal': ('failed_retries', 'redundant_work', 'disproportionate_work'),
    'inconclusive': ('insufficient_evidence', 'missing_task', 'reviewer_unavailable'),
}
MESSAGES = {
    'reviewer_unavailable': ('A read-only subagent verdict was unavailable.', '本次未取得有效的模型评审结果。'),
    'missing_task': ('The triggering user task could not be attributed to this turn.', '无法将用户任务准确归属到这一轮。'),
    'insufficient_evidence': ('The available observations cannot establish whether this usage was reasonable.',
                              '现有记录不足以判断这次消耗是否合理。'),
    'failed_retries': ('The reviewer identified repeated failed attempts in relation to the task.',
                       '评审结合本轮任务，发现重复失败的尝试造成了额外消耗。'),
    'redundant_work': ('The reviewer identified repeated work beyond what the task required.',
                       '评审发现本轮重复执行了超出任务所需的工作。'),
    'disproportionate_work': ('The reviewer judged the observed work disproportionate to the assignment.',
                              '评审认为，本轮任务范围不足以解释实际消耗。'),
}


def complete(ticket, verdict, reason, *, client, session_id):
    if verdict not in REASONS or reason not in REASONS[verdict]:
        raise ValueError('Invalid review verdict and reason.')
    from session_diagnostics import provider, report, state
    frozen = state.take_review(ticket, client=client, session_id=session_id)
    if frozen is None:
        return ''
    counts, chinese = frozen['counts'], frozen['chinese']
    if not frozen['has_task']:
        verdict, reason = 'inconclusive', 'missing_task'
    if verdict == 'reasonable':
        return ''
    explanation = MESSAGES[reason][int(chinese)]
    if verdict == 'inconclusive':
        return (f"末轮消耗 {counts['total_tokens']:,} token，诊断证据不足。" if chinese else
                f"Turn diagnosis inconclusive ({counts['total_tokens']:,} tokens). ") + explanation

    try:
        result = provider.acquire_tokscale_evidence(client, frozen['session_id'], None, None)
        session = report.session_counts(result['rows'])
    except (provider.UsageError, OSError, ValueError, OverflowError, RecursionError):
        result = {'rows': [], 'outcome': 'failed'}
        session = {}
    if not session and 'session_tokens' in counts:
        session['total_tokens'] = counts['session_tokens']
    if 'completed_tools' in counts and 'failed_tools' in counts:
        completed, failed = counts['completed_tools'], counts['failed_tools']
        explanation += (f' 已观察到 {completed:,} 次完成的工具调用，其中 {failed:,} 次失败。' if chinese else
                        f' Of {completed:,} observed completed tool calls, {failed:,} failed.')
    if not result['rows']:
        if result['outcome'] == 'failed':
            explanation += ' Tokscale 取价失败。' if chinese else ' The Tokscale lookup failed.'
        else:
            explanation += ' Tokscale 没有可归属到该会话的费用。' if chinese else ' Tokscale returned no matching session cost.'
    if 'cost' in session:
        explanation += (' 整段费用截至取价时，可能包含评审续跑。' if chinese else
                        ' The session estimate at lookup can include the review continuation.')
    title = '本轮 token 消耗异常。' if chinese else 'Abnormal token use in the completed turn.'
    return report.render(counts, session, title, explanation, chinese=chinese)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ticket')
    parser.add_argument('verdict', choices=REASONS)
    parser.add_argument('reason')
    args = parser.parse_args(argv)
    if args.reason not in REASONS[args.verdict]:
        parser.error('The reason must match the verdict.')
    if re.fullmatch(r'[0-9a-f]{32}', args.ticket) is None:
        parser.error('Invalid review ticket.')
    # The parent may have read-only filesystem access. The native post-tool hook
    # owns the original turn receipt and pricing; this command only signals a verdict.
    print(f'SMARTKIT_REVIEW_RESULT {args.ticket} {args.verdict} {args.reason}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
