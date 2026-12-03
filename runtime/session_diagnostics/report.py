"""Compact public report format shared with manual session diagnostics."""

from __future__ import annotations

from datetime import datetime, timezone

from . import provider


def counters(evidence):
    result = {key: evidence[key] for key in (
        'turn_id', 'total_tokens', 'session_tokens', 'input_tokens', 'output_tokens',
        'cache_read', 'cache_write') if key in evidence}
    result['captured_at'] = datetime.now(timezone.utc).isoformat()
    if 'tools' in evidence:
        outcomes = [tool.get('failed') for tool in evidence['tools']
                    if tool.get('completed', type(tool.get('failed')) is bool) is True]
        result['completed_tools'] = len(outcomes)
        if all(type(failed) is bool for failed in outcomes):
            result['failed_tools'] = sum(outcomes)
    return result


def session_counts(rows):
    if not rows:
        return {}
    _, totals = provider._aggregate_usage(rows)
    return session_counts_from_totals(totals)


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
        if all(k in metrics for k in ('input_tokens', 'cache_read', 'cache_write')):
            return f"{metrics['input_tokens'] - metrics['cache_read'] - metrics['cache_write']:,}"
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
