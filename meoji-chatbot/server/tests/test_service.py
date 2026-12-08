import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4
from meoji_chat.catalog import normalize
from meoji_chat.engine import respond, parse, today_kst
from meoji_chat.standalone import create_app
from meoji_chat.store import Conflict


def event(identifier='1', **kwargs):
    today = today_kst()
    raw = dict(id=identifier,title='테스트 전용 행사',start_date=str(today-timedelta(days=2)),
               end_date=str(today+timedelta(days=10)),category='공연',area='충청남도',address='천안시',
               venue='테스트 장소',description='가족 재즈 음악',tags=['가족','재즈'],price=10000,is_free=False)
    raw.update(kwargs)
    return normalize(raw)


class EngineTests(unittest.TestCase):
    def test_overlap_and_expired(self):
        today=today_kst()
        reply,_=respond('천안 오늘 공연 추천',{},[event(),event('2',end_date=str(today-timedelta(days=1)))])
        self.assertEqual([r['event']['id'] for r in reply['recommendations']],['1'])

    def test_unknown_price_is_not_free(self):
        reply,_=respond('무료 추천',{},[event(price=None,is_free=None)])
        self.assertEqual(reply['recommendations'],[])

    def test_unknown_indoor_not_inferred(self):
        reply,_=respond('실내 추천',{},[event()])
        self.assertEqual(reply['recommendations'],[])
        self.assertIn('임의로',reply['message'])

    def test_context_and_budget_reset(self):
        _,state=respond('천안 무료 추천',{},[])
        reply,_=respond('가격 무관',state,[event()])
        self.assertEqual(reply['context']['areas'],['천안'])
        self.assertNotIn('max_price',reply['context'])
        self.assertEqual(state['context']['max_price'],0)

    def test_new_request_drops_previous_hard_filters(self):
        today=today_kst()
        _,state=respond('서울 이번 주말 무료 공연 추천해줘',{},[],today=today)
        self.assertTrue(state['context']['free_only'])
        reply,state=respond('부산에서 볼 만한 행사 알려줘',state,[],today=today)
        self.assertEqual(reply['context']['areas'],['부산'])
        for stale in ('free_only','max_price','category','from','to'):
            self.assertNotIn(stale,reply['context'])
        _,state=respond('부산 무료 재즈 추천',{},[],today=today)
        reply,_=respond('가족이랑 갈 만한 전시 추천해줘',state,[],today=today)
        self.assertEqual(reply['context']['category'],'전시')
        self.assertNotIn('free_only',reply['context'])
        self.assertNotIn('areas',reply['context'])
        self.assertEqual(reply['context']['preferences'],['재즈','가족'])

    def test_province_name_is_not_a_follow_up(self):
        today=today_kst()
        _,state=respond('서울 무료 공연 추천해줘',{},[],today=today)
        reply,_=respond('경기도 축제 추천해줘',state,[],today=today)
        self.assertEqual(reply['context']['areas'],['경기'])
        self.assertEqual(reply['context']['category'],'축제')
        self.assertNotIn('free_only',reply['context'])

    def test_follow_ups_keep_previous_filters(self):
        today=today_kst()
        _,state=respond('서울 이번 주말 무료 공연 추천해줘',{},[],today=today)
        for follow_up in ('부산도 알려줘','부산에서도 찾아줘','부산으로 바꿔줘','전시는?','다른 행사','공연 말고 추천'):
            reply,_=respond(follow_up,state,[],today=today)
            self.assertTrue(reply['context'].get('free_only'),follow_up)
            self.assertIn('from',reply['context'],follow_up)

    def test_long_running_events_rank_after_time_limited_ones(self):
        today=today_kst()
        rows=[event('fixture',start_date='2016-10-02',end_date=str(today+timedelta(days=5)),tags=[],description=''),
              event('late',start_date=str(today-timedelta(days=3)),end_date=str(today+timedelta(days=20)),tags=[],description=''),
              event('soon',start_date=str(today-timedelta(days=1)),end_date=str(today+timedelta(days=2)),tags=[],description='')]
        reply,_=respond('추천',{},rows,today=today)
        self.assertEqual([r['event']['id'] for r in reply['recommendations']],['soon','late','fixture'])

    def test_taste_match_still_beats_timeliness(self):
        today=today_kst()
        rows=[event('fixture',start_date='2016-10-02',end_date=str(today+timedelta(days=5)),tags=['재즈'],description=''),
              event('soon',start_date=str(today),end_date=str(today+timedelta(days=1)),tags=[],description='')]
        reply,_=respond('재즈 추천',{},rows,today=today)
        self.assertEqual(reply['recommendations'][0]['event']['id'],'fixture')

    def test_ranking_and_next(self):
        rows=[event(str(i),description='재즈' if i==5 else '',tags=[]) for i in range(6)]
        first,state=respond('재즈 추천',{},rows)
        self.assertEqual(first['recommendations'][0]['event']['id'],'5')
        second,_=respond('다른 행사',state,rows)
        self.assertFalse({r['event']['id'] for r in first['recommendations']} & {r['event']['id'] for r in second['recommendations']})

    def test_details_re_read_current_record(self):
        _,state=respond('추천',{},[event()])
        reply,_=respond('1번 가격 얼마야',state,[event(price=25000)])
        self.assertEqual(reply['recommendations'][0]['event']['price'],25000)

    def test_bookmark_opt_in(self):
        rows=[event('1',tags=[],description=''),event('2',tags=['사진'],description='')]
        reply,_=respond('찜 기반 추천',{},rows,bookmark_tags=['사진'])
        self.assertEqual(reply['recommendations'][0]['event']['id'],'2')
        self.assertIn('찜한',reply['recommendations'][0]['reasons'][0])

    def test_invalid_date_does_not_modify_context(self):
        reply,state=respond('2026-02-30 추천',{'context':{'area':'아산'}},[])
        self.assertEqual(state,{'context':{'area':'아산'}})
        self.assertIn('날짜',reply['message'])

    def test_sunday_and_next_weekend(self):
        c,_,_=parse('이번 주말',{},date(2026,11,15))
        self.assertEqual(c['from'],'2026-11-14')
        c,_,_=parse('다음 주말',{},date(2026,11,15))
        self.assertEqual(c['from'],'2026-11-21')

    def test_exclusion_and_decimal_budget(self):
        c,_,_=parse('공연 말고 1.5만원 추천',{},today_kst())
        self.assertEqual(c['exclude_category'],'공연')
        self.assertEqual(c['max_price'],15000)

    def test_safe_links(self):
        self.assertEqual(event(homepage_url='javascript:alert(1)')['homepage_url'],'')
        self.assertEqual(event(homepage_url='https://user:pass@example.org')['homepage_url'],'')


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=str(Path(self.temp.name)/'chat.sqlite3')
        self.app=create_app({'TESTING':True,'SECRET_KEY':'test-only-secret','CHAT_STORE_PATH':self.path})
        self.client=self.app.test_client()
        self.store=self.app.extensions['chat_store']

    def tearDown(self):
        self.temp.cleanup()

    def send(self,text='천안 추천',client=None,request_id=None):
        return (client or self.client).post('/api/chat',json={'message':text,'request_id':request_id or uuid4().hex})

    def test_no_seed_data(self):
        status=self.client.get('/api/chat/status').json['data']
        self.assertFalse(status['ready'])

    def test_status_warms_only_an_available_model(self):
        from unittest.mock import patch
        for ai_status, expected in (('available', 1), ('missing', 0), ('unreachable', 0)):
            with patch('meoji_chat.api.model_status', return_value=ai_status), \
                    patch('meoji_chat.api.warm_in_background') as warm:
                self.assertEqual(self.client.get('/api/chat/status').json['data']['ai_status'], ai_status)
                self.assertEqual(warm.call_count, expected)
        self.assertEqual(self.send().json['data']['recommendations'],[])

    def test_imported_catalog_actual_route(self):
        with self.store.connect() as db:
            db.execute('INSERT INTO catalog VALUES (?,?)',('1',json.dumps(event())))
        self.assertEqual(self.send().json['data']['recommendations'][0]['event']['id'],'1')

    def test_history_isolation_and_delete(self):
        self.send()
        other=self.app.test_client()
        self.assertEqual(other.get('/api/chat/history').json['data']['exchanges'],[])
        self.assertEqual(len(self.client.get('/api/chat/history').json['data']['exchanges']),1)
        self.client.delete('/api/chat/history')
        self.assertEqual(self.client.get('/api/chat/history').json['data']['exchanges'],[])

    def test_restart_persistence(self):
        self.send()
        with self.client.session_transaction() as session:
            owner='guest:'+session['meoji_session']
        from meoji_chat.store import Store
        self.assertEqual(Store(self.path).read(owner)[0]['context']['areas'],['천안'])

    def test_idempotency(self):
        identifier=uuid4().hex
        a=self.send(request_id=identifier)
        b=self.send(request_id=identifier)
        self.assertEqual(a.json,b.json)
        self.assertEqual(len(self.client.get('/api/chat/history').json['data']['exchanges']),1)

    def test_idempotency_key_conflict(self):
        identifier=uuid4().hex
        self.send(request_id=identifier)
        self.assertEqual(self.send('아산 추천',request_id=identifier).status_code,409)

    def test_client_cannot_inject_context(self):
        self.assertEqual(self.client.post('/api/chat',json={'message':'추천','request_id':uuid4().hex,'context':{'area':'서울'}}).status_code,400)

    def test_body_validation(self):
        self.assertEqual(self.send(' ').status_code,400)
        self.assertEqual(self.send('x'*501).status_code,400)
        self.assertEqual(self.client.post('/api/chat',json=[]).status_code,400)

    def test_cross_origin_rejected(self):
        self.assertEqual(self.client.delete('/api/chat/history',headers={'Origin':'https://evil.example'}).status_code,403)

    def test_rate_limit(self):
        for _ in range(20):
            self.assertEqual(self.send().status_code,200)
        self.assertEqual(self.send().status_code,429)

    def test_delete_invalidates_inflight(self):
        self.store.clear('owner')
        with self.assertRaises(Conflict):
            self.store.save('owner',0,uuid4().hex,'추천',{}, {})

    def test_no_cache(self):
        self.assertEqual(self.client.get('/api/chat/history').headers['Cache-Control'],'no-store')

if __name__ == '__main__':
    unittest.main()
