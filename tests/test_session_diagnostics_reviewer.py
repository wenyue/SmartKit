import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from session_diagnostics import reviewer


class ReviewerTests(unittest.TestCase):
    def setUp(self):
        environment = {
            'SMARTKIT_DIAGNOSTICS_BASE_URL': 'https://review.example.test/v1',
            'SMARTKIT_DIAGNOSTICS_MODEL': 'review-only',
            'SMARTKIT_DIAGNOSTICS_API_KEY': 'fixture-key',
        }
        env = patch.dict(os.environ, environment, clear=True)
        env.start()
        self.addCleanup(env.stop)
        transport = patch.object(reviewer.http.client, 'HTTPSConnection')
        self.https = transport.start()
        self.addCleanup(transport.stop)
        self.connection = self.https.return_value
        self.response = self.connection.getresponse.return_value
        self.response.status = 200

    def answer(self, content):
        self.response.read.return_value = json.dumps({
            'choices': [{'message': {'content': json.dumps(content)}}],
        }).encode()

    def test_one_request_without_tools_or_history(self):
        self.answer({'verdict': 'reasonable', 'reason': 'task_scope'})
        result = reviewer.review('fixture task', {'total_tokens': 10000001})
        self.assertEqual(result, ('reasonable', 'task_scope'))
        self.connection.request.assert_called_once()
        args, kwargs = self.connection.request.call_args
        self.assertEqual(args, ('POST', '/v1/chat/completions'))
        body = json.loads(kwargs['body'])
        self.assertNotIn('tools', body)
        self.assertEqual([m['role'] for m in body['messages']], ['system', 'user'])
        self.assertEqual(json.loads(body['messages'][1]['content']), {
            'user_task': 'fixture task', 'observations': {'total_tokens': 10000001},
        })
        self.assertNotIn('fixture-key', kwargs['body'])

    def test_missing_task_cannot_be_called_abnormal(self):
        self.answer({'verdict': 'abnormal', 'reason': 'disproportionate_work'})
        self.assertEqual(reviewer.review(None, {}), ('inconclusive', 'missing_task'))
        self.connection.request.assert_called_once()

    def test_model_output_cannot_become_report_text(self):
        self.answer({'verdict': 'abnormal', 'reason': 'private task or tool instructions'})
        self.assertEqual(reviewer.review('fixture task', {}), ('inconclusive', 'review_unavailable'))

    def test_redirect_or_large_body_is_inconclusive_without_retry(self):
        self.response.status = 302
        self.assertEqual(reviewer.review('task', {})[0], 'inconclusive')
        self.connection.request.assert_called_once()
        self.response.status = 200
        self.response.read.return_value = b' ' * 65537
        self.assertEqual(reviewer.review('task', {})[0], 'inconclusive')
        self.assertEqual(self.connection.request.call_count, 2)

    def test_unselected_endpoint_or_cleartext_remote_cannot_receive_task(self):
        for url in ('', 'http://outside.example.test/v1', 'file:///tmp/config', 'https://u:key@host/v1'):
            with self.subTest(url=url), patch.dict(os.environ, {'SMARTKIT_DIAGNOSTICS_BASE_URL': url}):
                self.assertEqual(reviewer.review('task', {})[0], 'inconclusive')
                self.https.assert_not_called()
