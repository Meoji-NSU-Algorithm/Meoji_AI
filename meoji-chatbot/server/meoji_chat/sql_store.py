"""Team mode: chat tables live in the same DB and cascade on user withdrawal.

Tables join the host SQLAlchemy metadata; deploy with the team's Alembic migration.
No table is created or altered when registering the module.
"""
import json
import time
from contextlib import contextmanager
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from .store import Conflict


class SQLStore:
    def __init__(self, db):
        self.db = db
        metadata = db.metadata

        def table(name, *columns):
            return metadata.tables[name] if name in metadata.tables else sa.Table(name, metadata, *columns)

        def user_column():
            return sa.Column('user_id', sa.Integer, sa.ForeignKey('user.id', ondelete='CASCADE'), primary_key=True)

        self.conversations = table('chat_conversations', user_column(),
            sa.Column('version', sa.Integer, nullable=False), sa.Column('state', sa.Text, nullable=False),
            sa.Column('updated', sa.Double, nullable=False, index=True))
        self.exchanges = table('chat_exchanges', user_column(),
            sa.Column('request_id', sa.String(80), primary_key=True), sa.Column('question', sa.Text, nullable=False),
            sa.Column('response', sa.Text().with_variant(MEDIUMTEXT(), 'mysql', 'mariadb'), nullable=False), sa.Column('created', sa.Double, nullable=False, index=True))
        self.limits = table('chat_limits', user_column(), sa.Column('window', sa.Integer), sa.Column('count', sa.Integer))
        if not any(index.name == 'ix_chat_exchanges_user_created' for index in self.exchanges.indexes):
            sa.Index('ix_chat_exchanges_user_created', self.exchanges.c.user_id, self.exchanges.c.created)

    def uid(self, owner):
        return int(owner.removeprefix('user:'))

    @contextmanager
    def transaction(self, owner):
        # All mutations for one account serialize on the existing parent user row.
        # DELETE user takes the same DB lock; FK CASCADE then removes all chat data.
        with self.db.engine.begin() as conn:
            user = self.db.metadata.tables['user']
            found = conn.execute(sa.select(user.c.id).where(user.c.id == self.uid(owner)).with_for_update()).first()
            if found is None:
                raise Conflict()
            yield conn

    def read(self, owner):
        c, e, uid = self.conversations, self.exchanges, self.uid(owner)
        cutoff = time.time() - 30*86400
        with self.db.engine.connect() as conn:
            row = conn.execute(sa.select(c).where(c.c.user_id == uid)).mappings().first()
            rows = conn.execute(sa.select(e).where(e.c.user_id == uid, e.c.created >= cutoff).order_by(e.c.created.desc(), e.c.request_id.desc()).limit(30)).mappings().all()
        state = json.loads(row['state']) if row and row['updated'] >= cutoff else {}
        return state, row['version'] if row else 0, [dict(question=r['question'], response=json.loads(r['response'])) for r in reversed(rows)]

    def cached(self, owner, request_id, question):
        e = self.exchanges
        with self.db.engine.connect() as conn:
            row = conn.execute(sa.select(e).where(e.c.user_id == self.uid(owner), e.c.request_id == request_id,
                                                 e.c.created >= time.time()-30*86400)).mappings().first()
        if row and row['question'] != question:
            raise Conflict()
        return json.loads(row['response']) if row else None

    def limit(self, owner):
        t, uid, window = self.limits, self.uid(owner), int(time.time()//60)
        with self.transaction(owner) as conn:
            row = conn.execute(sa.select(t).where(t.c.user_id == uid)).mappings().first()
            count = row['count']+1 if row and row['window'] == window else 1
            if row:
                conn.execute(t.update().where(t.c.user_id == uid).values(window=window, count=count))
            else:
                conn.execute(t.insert().values(user_id=uid, window=window, count=count))
        return count <= 20

    def save(self, owner, version, request_id, question, state, response):
        c, e, uid, now = self.conversations, self.exchanges, self.uid(owner), time.time()
        with self.transaction(owner) as conn:
            row = conn.execute(sa.select(c.c.version).where(c.c.user_id == uid)).first()
            if (row[0] if row else 0) != version:
                raise Conflict()
            values = dict(version=version+1, state=json.dumps(state, ensure_ascii=False), updated=now)
            if row:
                conn.execute(c.update().where(c.c.user_id == uid).values(**values))
            else:
                conn.execute(c.insert().values(user_id=uid, **values))
            conn.execute(e.delete().where(e.c.user_id == uid, e.c.created < now-30*86400))
            # Coarse clocks (Windows) can repeat a timestamp; keep history order strictly increasing.
            last = conn.execute(sa.select(sa.func.max(e.c.created)).where(e.c.user_id == uid)).scalar()
            created = max(now, last + 0.001) if last is not None else now
            conn.execute(e.insert().values(user_id=uid, request_id=request_id, question=question,
                                          response=json.dumps(response, ensure_ascii=False), created=created))
            keep = conn.execute(sa.select(e.c.request_id).where(e.c.user_id == uid).order_by(e.c.created.desc(), e.c.request_id.desc()).limit(30)).scalars().all()
            conn.execute(e.delete().where(e.c.user_id == uid, e.c.request_id.not_in(keep)))

    def clear(self, owner):
        c, uid = self.conversations, self.uid(owner)
        with self.transaction(owner) as conn:
            row = conn.execute(sa.select(c.c.version).where(c.c.user_id == uid)).first()
            values = dict(version=(row[0] if row else 0)+1, state='{}', updated=time.time())
            if row:
                conn.execute(c.update().where(c.c.user_id == uid).values(**values))
            else:
                conn.execute(c.insert().values(user_id=uid, **values))
            conn.execute(self.exchanges.delete().where(self.exchanges.c.user_id == uid))

    def prune(self):
        c, e, cutoff = self.conversations, self.exchanges, time.time()-30*86400
        with self.db.engine.begin() as conn:
            # Match save's conversation -> exchange lock order.
            conn.execute(c.update().where(c.c.updated < cutoff, c.c.state != '{}').values(state='{}', version=c.c.version+1))
            conn.execute(e.delete().where(e.c.created < cutoff))
            conn.execute(self.limits.delete().where(self.limits.c.window < int(time.time()//60)-2))
