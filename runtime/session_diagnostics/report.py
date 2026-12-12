"""Compact public report format shared with manual session diagnostics."""

from __future__ import annotations

from datetime import datetime, timezone


def counters(evidence):
    result = {key: evidence[key] for key in (
        'turn_id', 'total_tokens', 'session_tokens', 'input_tokens', 'output_tokens',
        'cache_read', 'cache_write', 'uncached') if key in evidence}
    result['captured_at'] = datetime.now(timezone.utc).isoformat()
    if 'tools' in evidence:
        outcomes = [tool.get('failed') for tool in evidence['tools']
                    if tool.get('completed', type(tool.get('failed')) is bool) is True]
        if evidence.get('tools_partial'):
            if outcomes:
                result['minimum_completed_tools'] = len(outcomes)
        else:
            result['completed_tools'] = len(outcomes)
            if all(type(failed) is bool for failed in outcomes):
                result['failed_tools'] = sum(outcomes)
    return result


def _uncached(metrics: dict) -> int | None:
    if 'uncached' in metrics:
        return metrics['uncached']
    if all(key in metrics for key in ('input_tokens', 'cache_read', 'cache_write')):
        return metrics['input_tokens'] - metrics['cache_read'] - metrics['cache_write']
    return None


def usage_summary(counts: dict, *, chinese: bool) -> str:
    total = counts['total_tokens']
    title = f'**本轮用量 {total:,} token**' if chinese else f'**Turn usage: {total:,} tokens**'
    lines = [title]
    details = []
    reads, writes = counts.get('cache_read'), counts.get('cache_write')
    inputs = counts.get('input_tokens')
    if reads is not None:
        cache = f'缓存读取 {reads:,}' if chinese else f'Cache reads {reads:,}'
        if inputs:
            rate = f'{reads / inputs:.2%}'
            cache += f'（命中率 {rate}）' if chinese else f' (hit rate {rate})'
        details.append(cache)
    if writes:
        details.append(f'缓存写入 {writes:,}' if chinese else f'Cache writes {writes:,}')
    uncached = _uncached(counts)
    if uncached is not None:
        details.append(f'未缓存输入 {uncached:,}' if chinese else f'Uncached input {uncached:,}')
    if 'output_tokens' in counts:
        output = counts['output_tokens']
        details.append(f'输出（含推理）{output:,}' if chinese else f'Output (including reasoning) {output:,}')
    if details:
        lines.append(' · '.join(details).replace('） · ', '）· '))
    if 'completed_tools' in counts:
        completed = counts['completed_tools']
        tools = f'工具调用完成 {completed:,} 次' if chinese else f'Tool calls completed {completed:,}'
        if 'failed_tools' in counts:
            failed = counts['failed_tools']
            tools += f'，失败 {failed:,} 次' if chinese else f', failed {failed:,}'
    elif 'minimum_completed_tools' in counts:
        minimum = counts['minimum_completed_tools']
        tools = f'工具调用至少完成 {minimum:,} 次' if chinese else f'Tool calls completed at least {minimum:,}'
    else:
        tools = '工具调用完成 -' if chinese else 'Tool calls completed -'
    lines.append(tools)
    hint = ('如果觉得数据不合理，可以调用 `$smartkit:diagnose-agent-session` 进一步诊断。' if chinese else
            'If the figures look unexpected, run `$smartkit:diagnose-agent-session` for a diagnosis.')
    return '\n'.join(lines) + '\n\n' + hint


def session_counts_from_totals(totals):
    return {
        'total_tokens': totals['total_tokens'],
        'input_tokens': totals['input'] + totals['cache_read'] + totals['cache_write'],
        'cache_read': totals['cache_read'], 'cache_write': totals['cache_write'],
        'output_tokens': totals['output'] + totals['reasoning'], 'cost': totals['cost'],
    }


def _cell(metrics, key):
    value = metrics.get(key)
    if key == 'uncached':
        uncached = _uncached(metrics)
        if uncached is not None:
            return f'{uncached:,}'
    elif key == 'cache_read' and value is not None:
        inputs = metrics.get('input_tokens')
        return f'{value:,} ({value / inputs:.1%})' if inputs else f'{value:,}'
    elif key == 'tools':
        if 'completed_tools' in metrics:
            failed = metrics.get('failed_tools')
            failed_label = f'{failed:,}' if failed is not None else '-'
            return f"{metrics['completed_tools']:,} ({failed_label})"
    elif key == 'cost' and value is not None:
        return f'${value:,.2f}'
    elif value is not None:
        return f'{value:,}'
    return '-'


def render(turn, session, conclusion, explanation, *, chinese=False):
    columns = ('指标', '末轮', '整段会话') if chinese else ('Metric', 'Final recorded turn', 'Whole session')
    names = [
        ('total_tokens', '总 token', 'Total tokens'),
        ('uncached', '未缓存输入', 'Uncached input'),
        ('cache_read', '缓存读取（占输入）', 'Cache reads (% of input)'),
        ('cache_write', '缓存写入', 'Cache writes'),
        ('output_tokens', '输出（含推理）', 'Output including reasoning'),
        ('tools', '已完成工具调用（其中失败）', 'Tool calls completed (of which failed)'),
        ('cost', '预估 API 费用（美元）', 'Estimated API-equivalent cost (USD)'),
    ]
    table = ['| ' + ' | '.join(columns) + ' |', '| --- | ---: | ---: |']
    for key, zh, en in names:
        if key == 'cache_write' and not (turn.get(key) or session.get(key)):
            continue
        table.append(f'| {zh if chinese else en} | {_cell(turn, key)} | {_cell(session, key)} |')
    return '\n\n'.join((conclusion, explanation, '\n'.join(table)))
