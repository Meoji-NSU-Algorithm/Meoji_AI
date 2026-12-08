import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from meoji_chat.api import IpWindow, fingerprint_key
from meoji_chat.catalog import normalize
from meoji_chat.engine import today_kst
from meoji_chat.standalone import create_app


class FingerprintKey(unittest.TestCase):
    def test_key_is_derived_not_the_signing_secret(self):
        secret = b'x' * 32
        self.assertNotEqual(fingerprint_key(secret), secret)
        self.assertEqual(fingerprint_key(secret), fingerprint_key(secret))
        self.assertNotEqual(fingerprint_key(secret), fingerprint_key(b'y' * 32))


class IpLimit(unittest.TestCase):
    def test_limit_and_window_reset(self):
        now = [0.0]
        window = IpWindow(limit=3, window=60.0, clock=lambda: now[0])
        self.assertEqual([window.allow('1.2.3.4') for _ in range(4)], [True, True, True, False])
        self.assertTrue(window.allow('5.6.7.8'))  # Other clients are unaffected.
        now[0] = 61.0
        self.assertTrue(window.allow('1.2.3.4'))


class LatencyBudget(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'x' * 40,
                               'CHAT_STORE_PATH': str(Path(self._dir.name) / 'chat.sqlite3')})
        self.client = self.app.test_client()
        store = self.app.extensions['chat_store']
        t = today_kst()
        event = normalize(dict(id='1', title='천안 재즈 공연', start_date=str(t), end_date=str(t + timedelta(days=3)),
                               category='공연', area='충청남도', address='천안시', venue='장소',
                               description='재즈', tags=['재즈'], price=0, is_free=True))
        with store.connect() as db:
            db.execute('INSERT INTO catalog VALUES (?,?)', ('1', json.dumps(event, ensure_ascii=False)))

    def send(self, text='천안 추천'):
        return self.client.post('/api/chat', json={'message': text, 'request_id': uuid4().hex})

    def test_model_wording_skipped_when_budget_is_spent(self):
        with patch('meoji_chat.api._remaining', return_value=1.0), \
             patch('meoji_chat.api.compose_answer', return_value='안내') as compose, \
             patch('meoji_chat.api.extract', return_value=None):
            response = self.send()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['data']['recommendations'][0]['event']['id'], '1')
        # Out of budget: still a friendly DB-based answer, but without calling the model.
        compose.assert_called_once()
        self.assertFalse(compose.call_args.kwargs['use_model'])

    def test_answer_is_friendly_without_model(self):
        with patch.dict('os.environ', {'MEOJI_DISABLE_LLM': '1'}):
            message = self.send().json['data']['message']
        self.assertIn('‘천안 재즈 공연’ 어떠세요?', message)
        self.assertIn('💰 무료로 즐길 수 있어요', message)
        self.assertIn('\n', message)

    def test_model_wording_uses_remaining_budget_as_timeout(self):
        with patch('meoji_chat.api._remaining', return_value=8.0), \
             patch('meoji_chat.api.compose_answer', return_value=None) as compose, \
             patch('meoji_chat.api.extract', return_value=None):
            self.send()
        compose.assert_called_once()
        self.assertEqual(compose.call_args.kwargs['timeout'], 8.0)

    def test_model_calls_never_exceed_eight_seconds(self):
        from meoji_chat.api import _remaining
        self.assertLessEqual(_remaining(float('inf'), 8), 8)


if __name__ == '__main__':
    unittest.main()
