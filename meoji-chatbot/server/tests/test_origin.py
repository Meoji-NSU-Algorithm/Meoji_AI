import tempfile
import unittest
from pathlib import Path

from meoji_chat.api import same_site
from meoji_chat.standalone import create_app


class OriginTests(unittest.TestCase):
    def test_https_origin_matches_same_host_behind_proxy(self):
        self.assertTrue(same_site('https://meoji.example', 'meoji.example', []))
        self.assertTrue(same_site('https://meoji.example:443/', 'meoji.example', []))

    def test_other_hosts_and_bad_origins_rejected(self):
        self.assertFalse(same_site('https://evil.example', 'meoji.example', []))
        self.assertFalse(same_site('null', 'meoji.example', []))
        self.assertFalse(same_site('https://meoji.example.evil.com', 'meoji.example', []))

    def test_explicit_allowlist_still_works(self):
        self.assertTrue(same_site('http://127.0.0.1:5173', 'other:5001', ['http://127.0.0.1:5173']))

    def test_route_rejects_foreign_origin(self):
        with tempfile.TemporaryDirectory() as d:
            app = create_app({'TESTING': True, 'SECRET_KEY': 'x' * 40, 'CHAT_STORE_PATH': str(Path(d) / 's.sqlite3')})
            response = app.test_client().delete('/api/chat/history', headers={'Origin': 'https://evil.example'})
            self.assertEqual(response.status_code, 403)


if __name__ == '__main__':
    unittest.main()
