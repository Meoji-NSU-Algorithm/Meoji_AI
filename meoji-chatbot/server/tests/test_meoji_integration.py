"""Runs against real team ORM/routes with an isolated in-memory DB, never production DB."""
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

BE_PATH=os.environ.get('MEOJI_BE_PATH')

@unittest.skipUnless(BE_PATH, 'Set MEOJI_BE_PATH to the existing Meoji_BE checkout')
class MeojiIntegration(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0,BE_PATH)
        from app import create_app
        from app.core.extensions import db
        from app.domains.events.models import Event, Category, Sido, Tag
        from app.domains.users.models import User
        from flask_jwt_extended import create_access_token
        from meoji_chat.integration import register_chat
        from meoji_chat.engine import today_kst
        self.temp=tempfile.TemporaryDirectory()
        class Config:
            TESTING=True
            CORS_ORIGINS=['http://localhost:5174']
            SQLALCHEMY_DATABASE_URI='sqlite:///:memory:'
            SQLALCHEMY_TRACK_MODIFICATIONS=False
            JWT_SECRET_KEY='isolated-integration-test-secret-32-chars'
            KAKAO_CLIENT_ID='isolated-test-client'
            KAKAO_REDIRECT_URI='http://localhost/test'
            CHAT_STORE_PATH=str(Path(self.temp.name)/'chat.sqlite3')
        self.app=create_app(Config)
        register_chat(self.app)
        self.db=db
        with self.app.app_context():
            with db.engine.connect() as connection:
                connection.exec_driver_sql('PRAGMA foreign_keys=ON')
            db.create_all()
            db.session.add_all([User(id=1,kakao_id=101,nickname='tester1',email='one@example.test'),User(id=2,kakao_id=102,nickname='tester2',email='two@example.test')])
            db.session.add_all([Category(id=1,name='공연'),Sido(code='44',name='충청남도',short_name='충남')])
            db.session.add(Event(id=1,tour_content_id='test-only',category_id=1,sido_code='44',title='격리 테스트 공연',
                                 address='천안시',start_date=today_kst(),end_date=today_kst()+timedelta(days=1),is_free=True))
            db.session.commit()
            self.token=create_access_token(identity='1')
        self.client=self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            self.db.session.remove()
            self.db.engine.dispose()
        self.temp.cleanup()

    def test_existing_jwt_and_orm(self):
        self.assertEqual(self.client.get('/api/chat/history').status_code,401)
        response=self.client.post('/api/chat',headers={'Authorization':'Bearer '+self.token},
                                  json={'message':'천안 무료 공연 추천','request_id':uuid4().hex})
        self.assertEqual(response.status_code,200,response.json)
        self.assertEqual(response.json['data']['recommendations'][0]['event']['title'],'격리 테스트 공연')

    def test_jwt_user_history_isolation(self):
        from flask_jwt_extended import create_access_token
        self.client.post('/api/chat',headers={'Authorization':'Bearer '+self.token},json={'message':'천안 추천','request_id':uuid4().hex})
        with self.app.app_context():
            other=create_access_token(identity='2')
        history=self.client.get('/api/chat/history',headers={'Authorization':'Bearer '+other})
        self.assertEqual(history.json['data']['exchanges'],[])

    def test_withdrawal_cascades_chat_and_blocks_inflight(self):
        from app.domains.users.service import delete_user
        from meoji_chat.store import Conflict
        self.client.post('/api/chat',headers={'Authorization':'Bearer '+self.token},json={'message':'천안 추천','request_id':uuid4().hex})
        with self.app.app_context():
            store=self.app.extensions['chat_store']
            state,version,_=store.read('user:1')
            delete_user(1)
            self.db.session.commit()
            self.assertEqual(store.read('user:1')[2],[])
            with self.assertRaises(Conflict):
                store.save('user:1',version,uuid4().hex,'추천',state,{})
        self.assertNotEqual(self.client.get('/api/chat/history',headers={'Authorization':'Bearer '+self.token}).status_code,200)

    def test_shared_store_clear_and_prune(self):
        with self.app.app_context():
            import time
            store=self.app.extensions['chat_store']
            store.save('user:1',0,uuid4().hex,'추천',{'context':{'areas':['천안']}},{'message':'ok'})
            with self.db.engine.begin() as connection:
                connection.execute(store.exchanges.update().values(created=time.time()-31*86400))
                connection.execute(store.conversations.update().values(updated=time.time()-31*86400))
            self.assertEqual(store.read('user:1')[0],{})

            store.prune()
            self.assertEqual(store.read('user:1')[2],[])
            store.clear('user:1')
            self.assertEqual(store.read('user:1')[0],{})

    def test_migration_upgrade_and_downgrade(self):
        import importlib.util
        import sqlalchemy as sa
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        path=Path(__file__).resolve().parents[2]/'integration/migrations/meoji_chat_v03.py'
        spec=importlib.util.spec_from_file_location('chat_revision',path)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with self.app.app_context():
            store=self.app.extensions['chat_store']
            with self.db.engine.begin() as connection:
                for table in [store.exchanges,store.limits,store.conversations]:
                    table.drop(connection)
                with Operations.context(MigrationContext.configure(connection)):
                    module.upgrade()
                    self.assertIn('chat_exchanges',sa.inspect(connection).get_table_names())
                    module.downgrade()
                    self.assertNotIn('chat_exchanges',sa.inspect(connection).get_table_names())
                    self.assertIn('user',sa.inspect(connection).get_table_names())
