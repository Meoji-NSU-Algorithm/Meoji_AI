'''Read public event cards from the local team backend.'''
import json
import os
from urllib.parse import urlencode
from urllib.request import urlopen

from .catalog import normalize, logger


def fetch_public_events(endpoint='', **params):
    suffix = '/' + endpoint if endpoint else ''
    base = os.environ.get('MEOJI_TEAM_API', 'http://127.0.0.1:5000/api/events')
    url = base + suffix + '?' + urlencode(params)
    with urlopen(url, timeout=5) as response:
        payload = json.load(response)
    if payload.get('success') is not True or not isinstance(payload.get('data'), dict):
        raise ValueError('Invalid public event API response')
    return payload['data']


def team_db_uri():
    """Team DB URI for read-only previews. Only an explicit MEOJI_TEAM_DB_URI is used; this never
    reads another project's .env, so database credentials are not picked up implicitly."""
    return os.environ.get('MEOJI_TEAM_DB_URI') or None


class TeamDBRepository:
    """Read-only view of the team's event tables, so previews get the same fields as team mode
    (description, address, fee text, tags, homepage) that the public list API leaves out."""
    EVENTS = '''SELECT e.id, e.title, e.start_date, e.end_date, e.venue_name, e.address, e.description,
                       e.price, e.is_free, e.fee_text, e.homepage_url, e.play_time, e.updated_at,
                       c.name AS category, s.name AS sido
                FROM events e LEFT JOIN categories c ON c.id = e.category_id
                LEFT JOIN sidos s ON s.code = e.sido_code
                WHERE e.end_date >= :today ORDER BY e.id LIMIT 10001'''
    TAGS = '''SELECT et.event_id, t.name FROM event_tags et JOIN tags t ON t.id = et.tag_id
              JOIN events e ON e.id = et.event_id WHERE e.end_date >= :today'''

    def __init__(self, uri):
        import sqlalchemy
        from sqlalchemy import event
        self._text = sqlalchemy.text
        self.engine = sqlalchemy.create_engine(uri, pool_pre_ping=True, pool_recycle=3600)
        if self.engine.dialect.name in ('mysql', 'mariadb'):
            # Enforce read-only at the session level, so a mistake here cannot write to the team DB.
            @event.listens_for(self.engine, 'connect')
            def _read_only_session(dbapi_connection, _record):
                cursor = dbapi_connection.cursor()
                try:
                    cursor.execute('SET SESSION TRANSACTION READ ONLY')
                finally:
                    cursor.close()

    def list(self, today):
        with self.engine.connect() as conn:
            rows = conn.execute(self._text(self.EVENTS), {'today': today}).mappings().all()
            if len(rows) > 10000:
                raise RuntimeError('CATALOG_TOO_LARGE')
            tags = {}
            for event_id, name in conn.execute(self._text(self.TAGS), {'today': today}):
                tags.setdefault(event_id, []).append(name)
            conn.rollback()  # Read-only: never leave a transaction that could write.
        result = []
        for row in rows:
            raw = dict(row, tags=sorted(tags.get(row['id'], [])))
            if raw['is_free'] is not None:
                raw['is_free'] = bool(raw['is_free'])  # MySQL TINYINT(1) arrives as 0/1 without the ORM.
            try:
                result.append(normalize(raw))
            except (ValueError, TypeError):
                logger.warning('Skipping invalid Meoji event id=%s', row['id'])
        return result

    def preferences(self, user_id):
        return []


class PublicEventRepository:
    def list(self, today):
        events = {}
        for page in range(1, 101):
            data = fetch_public_events(page=page, size=100)
            rows = data['events']
            for raw in rows:
                try:
                    event = normalize(raw)
                except (TypeError, ValueError):
                    logger.warning('Skipping invalid public event')
                    continue
                if event['end_date'] >= today.isoformat():
                    events[event['id']] = event
            if not rows or page * 100 >= data['total_count']:
                return list(events.values())
        raise ValueError('Public event catalog exceeds preview limit')

    def preferences(self, user_id):
        return []
