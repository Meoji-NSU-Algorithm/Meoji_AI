import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


class Conflict(Exception):
    pass


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS conversations (
                  owner TEXT PRIMARY KEY, version INTEGER NOT NULL, state TEXT NOT NULL, updated REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS exchanges (
                  owner TEXT NOT NULL, request_id TEXT NOT NULL, question TEXT NOT NULL, response TEXT NOT NULL,
                  created REAL NOT NULL, PRIMARY KEY(owner,request_id));
                CREATE TABLE IF NOT EXISTS limits (owner TEXT PRIMARY KEY, window INTEGER, count INTEGER);
                CREATE TABLE IF NOT EXISTS catalog (id TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS ix_exchanges_created ON exchanges(created);
                CREATE INDEX IF NOT EXISTS ix_exchanges_owner_created ON exchanges(owner,created);
                CREATE INDEX IF NOT EXISTS ix_conversations_updated ON conversations(updated);
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def read(self, owner):
        with self.connect() as db:
            cutoff = time.time() - 30 * 86400
            row = db.execute('SELECT * FROM conversations WHERE owner=?', (owner,)).fetchone()
            history = db.execute('SELECT question,response FROM exchanges WHERE owner=? AND created>=? ORDER BY created DESC LIMIT 30', (owner,cutoff)).fetchall()
        return (json.loads(row['state']) if row and row['updated'] >= cutoff else {}, row['version'] if row else 0,
                [dict(question=r['question'], response=json.loads(r['response'])) for r in reversed(history)])

    def cached(self, owner, request_id, question):
        with self.connect() as db:
            row = db.execute('SELECT question,response FROM exchanges WHERE owner=? AND request_id=? AND created>=?', (owner,request_id,time.time()-30*86400)).fetchone()
        if row and row['question'] != question:
            raise Conflict()
        return json.loads(row['response']) if row else None

    def limit(self, owner):
        window = int(time.time() // 60)
        with self.connect() as db:
            db.execute('DELETE FROM limits WHERE window < ?', (window - 2,))
            db.execute('INSERT INTO limits VALUES (?,?,1) ON CONFLICT(owner) DO UPDATE SET count=CASE WHEN window=excluded.window THEN count+1 ELSE 1 END,window=excluded.window', (owner,window))
            return db.execute('SELECT count FROM limits WHERE owner=?', (owner,)).fetchone()[0] <= 20

    def save(self, owner, version, request_id, question, state, response):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT version FROM conversations WHERE owner=?', (owner,)).fetchone()
            if (row['version'] if row else 0) != version:
                raise Conflict()
            now = time.time()
            db.execute('DELETE FROM exchanges WHERE owner=? AND created<?', (owner,now-30*86400))
            db.execute('INSERT INTO conversations VALUES (?,?,?,?) ON CONFLICT(owner) DO UPDATE SET version=excluded.version,state=excluded.state,updated=excluded.updated', (owner,version+1,json.dumps(state,ensure_ascii=False),now))
            # Coarse clocks (Windows) can repeat a timestamp; keep history order strictly increasing.
            last = db.execute('SELECT max(created) FROM exchanges WHERE owner=?', (owner,)).fetchone()[0]
            created = max(now, last + 0.001) if last is not None else now
            db.execute('INSERT INTO exchanges VALUES (?,?,?,?,?)', (owner,request_id,question,json.dumps(response,ensure_ascii=False),created))
            db.execute('DELETE FROM exchanges WHERE owner=? AND request_id NOT IN (SELECT request_id FROM exchanges WHERE owner=? ORDER BY created DESC LIMIT 30)', (owner,owner))

    def clear(self, owner):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM exchanges WHERE owner=?', (owner,))
            # Increment version so an in-flight request cannot resurrect deleted history.
            db.execute("INSERT INTO conversations VALUES (?,1,'{}',?) ON CONFLICT(owner) DO UPDATE SET version=version+1,state='{}',updated=excluded.updated", (owner,time.time()))

    def prune(self):
        with self.connect() as db:
            cutoff = time.time() - 30 * 86400
            db.execute('DELETE FROM exchanges WHERE created < ?', (cutoff,))
            # Preserve generation to reject requests that started before expiry cleanup.
            db.execute("UPDATE conversations SET state='{}',version=version+1,updated=? WHERE updated<? AND state!='{}'", (time.time(),cutoff))


class ImportedRepository:
    def __init__(self, store):
        self.store = store

    def list(self, today):
        from .catalog import normalize, logger
        with self.store.connect() as db:
            rows = db.execute('SELECT id,body FROM catalog LIMIT 10001').fetchall()
        if len(rows) > 10000:
            raise RuntimeError('CATALOG_TOO_LARGE')
        result = []
        for row in rows:
            try:
                event = normalize(json.loads(row['body']))
                if event['end_date'] >= today.isoformat():
                    result.append(event)
            except (ValueError, TypeError, KeyError):
                logger.warning('Skipping invalid imported event id=%s', row['id'])
        return result

    def preferences(self, user_id):
        return []
