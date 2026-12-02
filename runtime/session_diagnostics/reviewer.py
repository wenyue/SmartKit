"""Perform one tool-free inference at the review endpoint selected by the operator."""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
from pathlib import Path
from urllib.parse import urlsplit


REASONS = {
    'reasonable': ('task_scope', 'verified_progress'),
    'abnormal': ('failed_retries', 'redundant_work', 'disproportionate_work'),
    'inconclusive': ('insufficient_evidence',),
}


def review(task, facts):
    base = os.environ.get('SMARTKIT_DIAGNOSTICS_BASE_URL')
    model = os.environ.get('SMARTKIT_DIAGNOSTICS_MODEL')
    if not base or not model:
        return 'inconclusive', 'review_not_configured'
    try:
        target = urlsplit(base)
        if not target.hostname or target.username or target.password or target.query or target.fragment:
            return 'inconclusive', 'review_unavailable'
        if target.scheme == 'https':
            transport = http.client.HTTPSConnection
        elif target.scheme == 'http' and (
            target.hostname == 'localhost' or ipaddress.ip_address(target.hostname).is_loopback
        ):
            transport = http.client.HTTPConnection
        else:
            return 'inconclusive', 'review_unavailable'
        prompt = (Path(__file__).parent / 'prompts' / 'review.md').read_text(encoding='utf-8')
        messages = [
            {'role': 'system', 'content': prompt},
            {'role': 'user', 'content': json.dumps({'user_task': task, 'observations': facts}, ensure_ascii=False)},
        ]
        body = json.dumps({'model': model, 'messages': messages, 'stream': False, 'max_completion_tokens': 1024})
        headers = {'Content-Type': 'application/json'}
        key = os.environ.get('SMARTKIT_DIAGNOSTICS_API_KEY')
        if key:
            headers['Authorization'] = 'Bearer ' + key
        connection = transport(target.hostname, target.port, timeout=30)
        try:
            connection.request('POST', target.path.rstrip('/') + '/chat/completions', body=body, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                return 'inconclusive', 'review_unavailable'
            raw = response.read(65537)
            if len(raw) > 65536:
                return 'inconclusive', 'review_unavailable'
            result = json.loads(raw)
        finally:
            connection.close()
        decision = json.loads(result['choices'][0]['message']['content'])
        verdict, reason = decision['verdict'], decision['reason']
        if reason not in REASONS[verdict]:
            return 'inconclusive', 'review_unavailable'
        # A reviewer lacking the original assignment cannot assess proportionality.
        if not task:
            return 'inconclusive', 'missing_task'
        return verdict, reason
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError, http.client.HTTPException):
        return 'inconclusive', 'review_unavailable'
