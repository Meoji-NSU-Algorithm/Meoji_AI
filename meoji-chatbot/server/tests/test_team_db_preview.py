"""Standalone preview reads the team's event tables read-only, with the fields the list API omits."""
import unittest
from datetime import date

import sqlalchemy as sa

from meoji_chat.preview_catalog import TeamDBRepository


class TeamDBPreview(unittest.TestCase):
    def setUp(self):
        self.repo = TeamDBRepository('sqlite://')
        self.repo.engine = sa.create_engine('sqlite://', poolclass=sa.pool.StaticPool,
                                            connect_args={'check_same_thread': False})
        with self.repo.engine.begin() as conn:
            for ddl in (
                'CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT)',
                'CREATE TABLE sidos (code TEXT PRIMARY KEY, name TEXT)',
                'CREATE TABLE tags (id INTEGER PRIMARY KEY, name TEXT)',
                'CREATE TABLE event_tags (event_id INTEGER, tag_id INTEGER)',
                '''CREATE TABLE events (id INTEGER PRIMARY KEY, title TEXT, start_date DATE, end_date DATE,
                   venue_name TEXT, address TEXT, description TEXT, price INTEGER, is_free BOOLEAN,
                   fee_text TEXT, homepage_url TEXT, play_time TEXT, updated_at TEXT,
                   category_id INTEGER, sido_code TEXT)''',
            ):
                conn.execute(sa.text(ddl))
            conn.execute(sa.text("INSERT INTO categories VALUES (1, '축제')"))
            conn.execute(sa.text("INSERT INTO sidos VALUES ('44', '충청남도')"))
            conn.execute(sa.text("INSERT INTO tags VALUES (1, '야간'), (2, '재즈')"))
            conn.execute(sa.text("INSERT INTO event_tags VALUES (7, 2), (7, 1)"))
            conn.execute(sa.text(
                "INSERT INTO events VALUES (7, '천안 재즈 축제', '2026-11-14', '2026-11-20', '삼거리공원', "
                "'천안시 동남구', '<p>가을밤 재즈</p>', NULL, 1, '무료', 'https://example.test', "
                "'18:00~22:00', '2026-11-16', 1, '44'), "
                "(8, '끝난 행사', '2026-10-01', '2026-10-02', '', '', '', NULL, 0, '', '', '', '', 1, '44')"))

    def test_reads_full_fields_and_skips_ended_events(self):
        events = self.repo.list(date(2026, 11, 16))
        self.assertEqual([e['title'] for e in events], ['천안 재즈 축제'])
        event = events[0]
        self.assertEqual(event['description'], '가을밤 재즈')
        self.assertEqual(event['address'], '천안시 동남구')
        self.assertEqual(event['tags'], ['야간', '재즈'])
        self.assertEqual(event['play_time'], '18:00~22:00')
        self.assertEqual(event['area'], '충청남도')
        self.assertIs(event['is_free'], True)


if __name__ == '__main__':
    unittest.main()
