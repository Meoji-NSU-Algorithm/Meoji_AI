"""One behaviour contract, run against every chat store backend.

The SQLite Store (standalone) and SQLStore (team DB) must agree on versioning,
conflicts, idempotency, rate limits, clearing and retention. The SQLAlchemy
backend needs the team's SQLAlchemy install, so it is skipped elsewhere.
"""
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from meoji_chat.store import Conflict, Store

try:
    import sqlalchemy as sa
    from meoji_chat.sql_store import SQLStore
except ImportError:  # SQLAlchemy is only installed in the team backend environment.
    sa = None


class ContractMixin:
    owner = 'user:1'

    def make(self):
        raise NotImplementedError

    def setUp(self):
        self.store = self.make()

    def save(self, version, request_id=None, question='천안 추천', state=None, response=None):
        self.store.save(self.owner, version, request_id or uuid4().hex, question,
                        state or {'context': {'area': '천안'}}, response or {'message': 'ok', 'recommendations': []})

    def test_empty_owner(self):
        self.assertEqual(self.store.read(self.owner), ({}, 0, []))

    def test_save_bumps_version_and_is_readable(self):
        self.save(0)
        state, version, history = self.store.read(self.owner)
        self.assertEqual(version, 1)
        self.assertEqual(state['context']['area'], '천안')
        self.assertEqual(history[0]['question'], '천안 추천')

    def test_stale_version_conflicts(self):
        self.save(0)
        with self.assertRaises(Conflict):
            self.save(0)

    def test_cached_request_is_idempotent_and_question_bound(self):
        rid = uuid4().hex
        self.save(0, request_id=rid, response={'message': 'first'})
        self.assertEqual(self.store.cached(self.owner, rid, '천안 추천')['message'], 'first')
        with self.assertRaises(Conflict):
            self.store.cached(self.owner, rid, '아산 추천')

    def test_rate_limit_is_twenty_per_minute(self):
        # Freeze the clock so a minute boundary cannot split the 21 calls.
        with patch('time.time', return_value=1_800_000_000.0):
            results = [self.store.limit(self.owner) for _ in range(21)]
        self.assertEqual(results[:20], [True] * 20)
        self.assertFalse(results[20])

    def test_clear_resets_and_blocks_inflight_save(self):
        self.save(0)
        self.store.clear(self.owner)
        self.assertEqual(self.store.read(self.owner)[0], {})
        self.assertEqual(self.store.read(self.owner)[2], [])
        with self.assertRaises(Conflict):
            self.save(0)  # A request that read version 0 before the delete.

    def test_owners_are_isolated(self):
        self.save(0)
        self.assertEqual(self.store.read('user:2'), ({}, 0, []))

    def test_history_is_capped_at_thirty(self):
        version = 0
        for i in range(31):
            self.save(version, question=f'q{i}')
            version += 1
        history = self.store.read(self.owner)[2]
        self.assertEqual(len(history), 30)
        self.assertEqual(history[-1]['question'], 'q30')

    def test_prune_keeps_recent_rows(self):
        self.save(0)
        self.store.prune()
        self.assertEqual(self.store.read(self.owner)[2][0]['question'], '천안 추천')


class SQLiteStoreContract(ContractMixin, unittest.TestCase):
    def make(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        return Store(Path(self._dir.name) / 'contract.sqlite3')


@unittest.skipIf(sa is None, 'SQLAlchemy not installed; runs in the team backend environment')
class SQLStoreContract(ContractMixin, unittest.TestCase):
    def make(self):
        engine = sa.create_engine('sqlite://', poolclass=sa.pool.StaticPool,
                                  connect_args={'check_same_thread': False})
        metadata = sa.MetaData()
        sa.Table('user', metadata, sa.Column('id', sa.Integer, primary_key=True))
        db = SimpleNamespace(engine=engine, metadata=metadata)
        store = SQLStore(db)
        metadata.create_all(engine)
        with engine.begin() as conn:
            conn.execute(sa.text('INSERT INTO "user" (id) VALUES (1), (2)'))
        return store


if __name__ == '__main__':
    unittest.main()
