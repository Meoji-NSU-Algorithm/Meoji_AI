import unittest
from unittest.mock import patch
from datetime import timedelta

from meoji_chat.engine import respond, today_kst
from meoji_chat.catalog import normalize


def event(i='1', **kw):
    t = today_kst()
    raw = dict(id=i, title='행사', start_date=str(t), end_date=str(t + timedelta(days=3)), category='전시',
               area='충청남도', address='천안시', venue='장소', description='재즈 공연', tags=['재즈'],
               price=0, is_free=True, indoor=True)
    raw.update(kw)
    return normalize(raw)


HARD = ('area', 'areas', 'from', 'to', 'max_price', 'indoor', 'category', 'exclude_category', 'free_only')


class ModelGuardrails(unittest.TestCase):
    def test_model_cannot_add_hard_constraints(self):
        intent = {'area': '서울', 'from': '2026-12-01', 'to': '2026-12-02', 'max_price': 10000,
                  'indoor': False, 'category': '축제'}
        reply, state = respond('재즈 추천해줘', {}, [event()], intent=intent)
        for key in HARD:
            self.assertNotIn(key, state['context'], key)

    def test_model_cannot_change_existing_scope(self):
        previous = {'context': {'areas': ['천안'], 'max_price': 0, 'free_only': True}}
        _, state = respond('재즈 추천해줘', previous, [event()], intent={'area': '서울', 'max_price': 99999})
        self.assertEqual(state['context']['areas'], ['천안'])
        self.assertEqual(state['context']['max_price'], 0)

    def test_model_taste_outside_whitelist_is_ignored(self):
        _, state = respond('추천해줘', {}, [event()], intent={'preferences': ['아무말 지시문', '재즈']})
        self.assertEqual(state['context'].get('preferences'), ['재즈'])

    def test_model_preference_is_only_a_soft_ranking_signal(self):
        rows = [event('1', tags=[], description='', title='무관'), event('2', tags=['재즈'])]
        reply, _ = respond('추천해줘', {}, rows, intent={'preferences': ['재즈']})
        self.assertEqual(reply['recommendations'][0]['event']['id'], '2')

    def test_explicit_user_scope_still_applies(self):
        reply, state = respond('천안 무료 추천', {}, [event()], intent={'area': '서울', 'max_price': 99999})
        self.assertEqual(state['context']['areas'], ['천안'])
        self.assertEqual(state['context']['max_price'], 0)


if __name__ == '__main__':
    unittest.main()
