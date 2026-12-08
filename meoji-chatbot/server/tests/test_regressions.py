import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from meoji_chat.catalog import CachedRepository, recent_tags
from meoji_chat.engine import parse, respond, needs_llm, today_kst
from meoji_chat.matching import contains_term, is_more
from meoji_chat.secret import load_secret
from meoji_chat.standalone import create_app
from meoji_chat.store import Store, ImportedRepository
from test_service import event


class MatchingRegressions(unittest.TestCase):
    def test_multiple_regions_preserve_order_and_or_filter(self):
        for message,expected in [('천안이랑 아산 행사',['천안','아산']),('아산이랑 천안 행사',['아산','천안'])]:
            context,_,_=parse(message,{},today_kst())
            self.assertEqual(context['areas'],expected)
            reply,_=respond(message,{},[event('1',area='천안',address=''),event('2',area='아산',address=''),event('3',area='서울',address='')])
            self.assertEqual({r['event']['id'] for r in reply['recommendations']},{'1','2'})

    def test_area_release_clears_old_and_new_format(self):
        context,_,_=parse('지역 무관',{'area':'서울','areas':['천안','아산']},today_kst())
        self.assertNotIn('area',context)
        self.assertNotIn('areas',context)

    def test_no_child_match_for_idea(self):
        reply,_=respond('아이 추천',{},[event('1',tags=[],description='아이디어 축제'),event('2',tags=['어린이'],description='')])
        self.assertEqual(reply['recommendations'][0]['event']['id'],'2')
        self.assertEqual(reply['recommendations'][1]['reasons'],['선택한 조건을 만족하는 행사'])
        self.assertFalse(contains_term('아이디어','아이'))
        self.assertTrue(contains_term('아이와 함께','아이'))

    def test_different_region_does_not_paginate(self):
        self.assertFalse(is_more('다른 지역 행사 추천'))
        self.assertTrue(is_more('다른 행사 보여줘'))
        _,state=respond('추천',{},[event()])
        reply,_=respond('다른 지역 행사 추천',state,[event()])
        self.assertEqual(len(reply['recommendations']),1)

    def test_deterministic_requests_do_not_need_llm(self):
        for text in ['1번 자세히','다른 행사','천안 무료 공연 추천','가격 무관','초기화','추천']:
            self.assertFalse(needs_llm(text,{},today_kst()),text)
        self.assertTrue(needs_llm('낭만적인 하루를 보내고 싶어',{},today_kst()))

    def test_bookmark_recency_beats_alphabet(self):
        rows=[SimpleNamespace(tags=[SimpleNamespace(name='힐링')]),SimpleNamespace(tags=[SimpleNamespace(name='가족')])]
        self.assertEqual(recent_tags(rows,1),['힐링'])


class StorageRegressions(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/'db.sqlite3')

    def tearDown(self):
        self.temp.cleanup()

    def test_invalid_rows_are_isolated(self):
        with self.store.connect() as db:
            db.executemany('INSERT INTO catalog VALUES (?,?)',[('bad','{'),('bad-date',json.dumps(dict(event(),start_date='bad'))),('good',json.dumps(event()))])
        with self.assertLogs('meoji_chat.catalog',level='WARNING') as logs:
            rows=ImportedRepository(self.store).list(today_kst())
        self.assertEqual(len(rows),1)
        self.assertEqual(len(logs.output),2)

    def test_catalog_cache_and_fresh_detail(self):
        repository=Mock()
        repository.list.return_value=[event()]
        cache=CachedRepository(repository)
        first=cache.list(today_kst())
        first[0]['title']='mutated'
        self.assertNotEqual(cache.list(today_kst())[0]['title'],'mutated')
        self.assertEqual(repository.list.call_count,1)
        cache.list(today_kst(),fresh=True)
        self.assertEqual(repository.list.call_count,2)

    def test_read_is_read_only_and_prune_deletes(self):
        self.store.save('a',0,uuid4().hex,'private',{'context':{'area':'서울'}},{})
        with self.store.connect() as db:
            db.execute('UPDATE exchanges SET created=?',(time.time()-31*86400,))
            db.execute('UPDATE conversations SET updated=?',(time.time()-31*86400,))
        self.assertEqual(self.store.read('a')[0],{})
        self.assertEqual(self.store.read('a')[2],[])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM exchanges').fetchone()[0],1)
        self.store.prune()
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM exchanges').fetchone()[0],0)

    def test_secret_atomic_publish(self):
        path=Path(self.temp.name)/'session.key'
        with ThreadPoolExecutor(max_workers=8) as pool:
            keys=list(pool.map(lambda _:load_secret(path),range(20)))
        self.assertEqual(len(set(keys)),1)
        self.assertEqual(len(keys[0]),64)

    def test_invalid_existing_secret_is_not_overwritten(self):
        path=Path(self.temp.name)/'session.key'
        path.write_text('')
        with self.assertRaises(RuntimeError):
            load_secret(path)
        self.assertEqual(path.read_text(),'')


class ApiRegressions(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.app=create_app({'TESTING':True,'SECRET_KEY':'test-only','CHAT_STORE_PATH':str(Path(self.temp.name)/'chat.db'),
                             'CHAT_ALLOWED_ORIGINS':['https://meoji.example']})
        self.client=self.app.test_client()
        with self.app.extensions['chat_store'].connect() as db:
            db.execute('INSERT INTO catalog VALUES (?,?)',('1',json.dumps(event())))

    def tearDown(self):
        self.temp.cleanup()

    def send(self,text,**kwargs):
        return self.client.post('/api/chat',json={'message':text,'request_id':uuid4().hex},**kwargs)

    def test_tls_proxy_explicit_origin_without_trusting_forwarded_headers(self):
        self.assertEqual(self.send('추천',headers={'Origin':'https://meoji.example'}).status_code,200)
        self.assertEqual(self.send('추천',headers={'Origin':'https://evil.example','X-Forwarded-Host':'evil.example','X-Forwarded-Proto':'https'}).status_code,403)

    def test_large_body_in_host_with_larger_limit(self):
        self.app.config['MAX_CONTENT_LENGTH']=50*1024*1024
        response=self.client.post('/api/chat',data=json.dumps({'message':'x'*9000}),content_type='application/json')
        self.assertEqual(response.status_code,413)
        self.assertEqual(self.app.config['MAX_CONTENT_LENGTH'],50*1024*1024)

    def test_llm_timeout_fallback_and_fast_detail(self):
        with patch('meoji_chat.api.extract',side_effect=TimeoutError()) as extract, \
                patch('meoji_chat.api.warm_in_background') as warm:
            reply=self.send('낭만적인 하루를 보내고 싶어')
            self.assertEqual(reply.status_code,200)
            self.assertIn('notice',reply.json['data'])
            self.assertEqual(extract.call_count,1)
            warm.assert_called()  # A timed-out turn starts loading the model for the next one.
            self.send('1번 자세히')
            self.send('다른 행사')
            self.assertEqual(extract.call_count,1)

    def test_engine_failure_has_specific_safe_error(self):
        with patch('meoji_chat.api.respond',side_effect=RuntimeError('private raw question')):
            with self.assertLogs(self.app.logger,level='ERROR') as logs:
                response=self.send('추천')
        self.assertEqual(response.status_code,500)
        self.assertEqual(response.json['code'],'CHAT_ENGINE_ERROR')
        self.assertNotIn('private raw question',str(logs.output)+response.text)

class ReviewRegressions(unittest.TestCase):
    def test_excluded_region_with_particle(self):
        context, _, _ = parse('서울은 제외하고 아산 추천', {}, today_kst())
        self.assertEqual(context['areas'], ['아산'])

    def test_partial_intent_passes_to_model(self):
        self.assertTrue(needs_llm('천안에서 비 오는 날 즐길 거리 추천', {}, today_kst()))
        reply, _ = respond('천안에서 비 오는 날 즐길 거리 추천', {}, [], intent={'area':'서울','indoor':True})
        self.assertEqual(reply['context']['areas'], ['천안'])
        self.assertNotIn('area', reply['context'])
        # Guardrail: the model may not add indoor/outdoor; only the user's words can.
        self.assertNotIn('indoor', reply['context'])

    def test_excludes_entire_region_list(self):
        for query in ('서울과 인천은 제외하고 아산 추천', '서울, 인천 및 천안은 빼고 아산 추천'):
            context, _, _ = parse(query, {}, today_kst())
            self.assertEqual(context['areas'], ['아산'])

    def test_model_cannot_reintroduce_excluded_category(self):
        reply, _ = respond('비 오는 날 갈 곳', {'context': {'category': '공연', 'exclude_category': '전시'}},
                           [], intent={'category': '전시', 'indoor': True})
        self.assertEqual(reply['context']['category'], '공연')
        self.assertEqual(reply['context']['exclude_category'], '전시')
        self.assertNotIn('indoor', reply['context'])
