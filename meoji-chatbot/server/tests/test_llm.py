import json
import os
import unittest
from datetime import date
from unittest.mock import patch, MagicMock
from meoji_chat.llm import extract, validate
from meoji_chat.engine import respond, today_kst


class LocalModelTests(unittest.TestCase):
    def test_disabled_without_model(self):
        with patch.dict(os.environ,{'MEOJI_DISABLE_LLM':'1'},clear=True):
            self.assertIsNone(extract('추천',today_kst()))

    def test_model_contract_and_validation(self):
        response=MagicMock()
        response.__enter__.return_value.read.return_value=json.dumps({'message':{'content':'{"area":"천안","preferences":["재즈"]}'}}).encode()
        with patch.dict(os.environ,{'MEOJI_DISABLE_LLM':'0'}),patch('meoji_chat.llm.urlopen',return_value=response) as open_url:
            self.assertEqual(extract('천안 재즈',today_kst())['area'],'천안')
            payload=json.loads(open_url.call_args.args[0].data)
            self.assertFalse(payload['stream'])
            self.assertNotIn('num_gpu', payload['options'])
            self.assertEqual(payload['keep_alive'], '15m')
            self.assertEqual(payload['model'], 'gemma4:e2b')
            self.assertEqual(payload['format']['type'],'object')

    def test_indefinite_keep_alive_is_sent_as_a_number(self):
        import importlib
        import meoji_chat.llm as llm
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"done":true}'
        try:
            with patch.dict(os.environ, {"MEOJI_OLLAMA_KEEP_ALIVE": "-1", "MEOJI_DISABLE_LLM": "0"}):
                importlib.reload(llm)
                with patch("meoji_chat.llm.urlopen", return_value=response) as open_url:
                    self.assertTrue(llm.warm_model())
                    payload = json.loads(open_url.call_args.args[0].data)
                    self.assertEqual(payload["keep_alive"], -1)
                    self.assertIsInstance(payload["keep_alive"], int)
        finally:
            importlib.reload(llm)

    def test_background_warm_runs_once_at_a_time(self):
        import threading
        import meoji_chat.llm as llm
        release = threading.Event()
        calls = []
        def slow_warm(*, timeout):
            calls.append(timeout)
            release.wait(5)
            return True
        with patch.dict(os.environ, {'MEOJI_DISABLE_LLM': '0'}), patch('meoji_chat.llm.warm_model', side_effect=slow_warm):
            self.assertTrue(llm.warm_in_background())
            self.assertFalse(llm.warm_in_background())
            release.set()
            llm._warm_thread.join(5)
            self.assertEqual(len(calls), 1)
            self.assertTrue(llm.warm_in_background())
            llm._warm_thread.join(5)
            self.assertEqual(len(calls), 2)

    def test_background_warm_disabled_and_failure_is_logged(self):
        import meoji_chat.llm as llm
        with patch.dict(os.environ, {'MEOJI_DISABLE_LLM': '1'}), patch('meoji_chat.llm.warm_model') as warm:
            self.assertFalse(llm.warm_in_background())
            warm.assert_not_called()
        with patch.dict(os.environ, {'MEOJI_DISABLE_LLM': '0'}), patch('meoji_chat.llm.warm_model', side_effect=TimeoutError()):
            with self.assertLogs('meoji_chat.llm', level='WARNING') as logs:
                self.assertTrue(llm.warm_in_background())
                llm._warm_thread.join(5)
            self.assertIn('chat_model_warm_failed type=TimeoutError', logs.output[0])

    def test_reject_invented_fields(self):
        for value in [{'url':'https://evil.test'}, {'max_price':-1}, {'indoor':'yes'}, {'from':'2026-02-30'}, {'preferences':[1]}]:
            with self.assertRaises(ValueError):
                validate(value)

    def test_explicit_constraints_win(self):
        reply,_=respond('천안 무료 추천',{},[],intent={'area':'서울','max_price':100000})
        self.assertEqual(reply['context']['areas'],['천안'])
        self.assertEqual(reply['context']['max_price'],0)

    def test_answer_only_accepts_known_id_and_style(self):
        from meoji_chat.llm import compose_answer
        recommendations = [{'event': {'id': 'a', 'title': '전시', 'price': 12000}, 'reasons': ['지역 일치']}]
        with patch.dict(os.environ, {'MEOJI_DISABLE_LLM': '0'}):
            with patch('meoji_chat.llm._chat', return_value={'event_id': 'a', 'style': 'price'}):
                self.assertEqual(compose_answer('얼마야?', recommendations), '‘전시’ 요금 안내해 드릴게요.\n💰 12,000원부터')
            for invalid in ({'event_id': 'other', 'style': 'price'},
                            {'event_id': 'a', 'style': 'price', 'answer': '검증되지 않은 문구'},
                            {'event_id': 'a', 'style': 'freeform'}):
                with patch('meoji_chat.llm._chat', return_value=invalid):
                    with self.assertRaises(ValueError):
                        compose_answer('얼마야?', recommendations)


class FriendlyAnswerTests(unittest.TestCase):
    TODAY = date(2026, 11, 16)

    def event(self, **extra):
        base = dict(id='a', title='천안 재즈 축제', start_date='2026-11-14', end_date='2026-11-20',
                    venue='천안삼거리공원', address='충남 천안시 동남구', is_free=True,
                    description='가을밤 재즈 공연이 열립니다. 푸드트럭도 함께해요. ' + '긴 설명 ' * 80,
                    tags=['재즈', '야간'], homepage_url='https://example.test')
        base.update(extra)
        return {'event': base, 'reasons': ['지역 일치', '무료']}

    def render(self, item, style, **kwargs):
        from meoji_chat.llm import render_answer
        return render_answer(item, style, today=self.TODAY, **kwargs)

    def test_summary_lists_db_facts_in_friendly_lines(self):
        text = self.render(self.event(), 'summary', others=['다른 행사'])
        self.assertEqual(text.splitlines()[:4], [
            '‘천안 재즈 축제’ 어떠세요? 😊',
            '📅 11월 14일 ~ 11월 20일 (지금 진행 중이고 4일 남았어요)',
            '📍 천안삼거리공원 (충남 천안시 동남구)',
            '💰 무료로 즐길 수 있어요',
        ])
        self.assertIn('가을밤 재즈 공연이 열립니다.', text)
        self.assertIn('✔ 추천 이유: 지역 일치 · 무료', text)
        self.assertIn('다른 선택지로 ‘다른 행사’도 있어요.', text)

    def test_empty_fields_are_left_out_not_guessed(self):
        text = self.render(self.event(venue='', address='', is_free=None, description='', tags=[]), 'summary')
        self.assertNotIn('📍', text)
        self.assertNotIn('💰', text)
        self.assertNotIn('확인 필요', text)

    def test_period_status(self):
        upcoming = self.render(self.event(start_date='2026-11-17', end_date='2026-11-17'), 'schedule')
        self.assertIn('📅 11월 17일 (내일 시작해요)', upcoming)
        last_day = self.render(self.event(end_date='2026-11-16'), 'schedule')
        self.assertIn('오늘이 마지막 날이에요!', last_day)

    def test_detail_without_model_shows_everything(self):
        from meoji_chat.llm import compose_answer
        with patch.dict(os.environ, {'MEOJI_DISABLE_LLM': '1'}):
            text = compose_answer('1번 자세히', [self.event()], detail=True)
        self.assertTrue(text.startswith('‘천안 재즈 축제’ 자세히 알려 드릴게요'))
        self.assertIn('🏷 #재즈 #야간', text)
        self.assertIn('🔗 https://example.test', text)

    def test_no_model_uses_asked_style(self):
        from meoji_chat.llm import compose_answer
        with patch.dict(os.environ, {'MEOJI_DISABLE_LLM': '1'}):
            text = compose_answer('어디서 해?', [self.event()])
        self.assertTrue(text.startswith('‘천안 재즈 축제’ 장소 알려 드릴게요.'))
