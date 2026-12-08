from datetime import date
from urllib.parse import urlsplit
import re
import logging
import time
from threading import RLock
from copy import deepcopy

logger = logging.getLogger(__name__)


class CachedRepository:
    """Short process-local cache for public catalog only, never user preferences."""
    def __init__(self, repository, ttl=30):
        self.repository = repository
        self.ttl = ttl
        self._lock = RLock()
        self._day = None
        self._expires = 0
        self._events = []

    def list(self, today, fresh=False):
        with self._lock:
            if fresh or self._day != today or time.monotonic() >= self._expires:
                events = self.repository.list(today)
                self._events = events
                self._day = today
                self._expires = time.monotonic() + self.ttl
            return deepcopy(self._events)

    def preferences(self, user_id):
        return self.repository.preferences(user_id)


def recent_tags(events, limit=30):
    result = []
    for event in events:
        for tag in sorted(event.tags, key=lambda t: t.name):
            if tag.name not in result:
                result.append(tag.name)
                if len(result) == limit:
                    return result
    return result


def clean(value, limit=4000):
    return re.sub(r"<[^>]+>", " ", str(value or "")).strip()[:limit]


def normalize(raw):
    """Normalize actual Meoji rows; unknown price/location remain unknown."""
    if not isinstance(raw, dict):
        raise ValueError("행사는 객체여야 합니다.")
    identifier = str(raw.get("id", ""))
    if not identifier or len(identifier) > 80:
        raise ValueError("행사 id가 필요합니다.")
    title = clean(raw.get("title"), 200)
    if not title:
        raise ValueError("행사 제목이 필요합니다.")
    start = date.fromisoformat(str(raw.get("start_date", "")))
    end = date.fromisoformat(str(raw.get("end_date", "")))
    if start > end:
        raise ValueError("행사 기간이 잘못되었습니다.")
    price = raw.get("price")
    if type(price) is not int or price < 0:
        price = None
    free = raw.get("is_free")
    free = free if type(free) is bool else None
    indoor = raw.get("indoor")
    indoor = indoor if type(indoor) is bool else None
    url = str(raw.get("homepage_url") or "")
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            url = ""
    except ValueError:
        url = ""
    tags = raw.get("tags") or []
    if not isinstance(tags, list):
        raise ValueError('tags must be an array')
    return dict(id=identifier, title=title, start_date=start.isoformat(), end_date=end.isoformat(),
                category=clean(raw.get("category"), 30), area=clean(raw.get("area") or raw.get("sido"), 100),
                venue=clean(raw.get("venue") or raw.get("venue_name"), 300), address=clean(raw.get("address"), 500),
                description=clean(raw.get("description")), price=price, is_free=free, indoor=indoor,
                fee_text=clean(raw.get("fee_text"), 500), homepage_url=url,
                play_time=clean(raw.get("play_time"), 200),
                tags=[clean(x, 50) for x in tags[:50] if isinstance(x, str)],
                source=clean(raw.get("source") or "Meoji 행사 DB", 100),
                updated_at=clean(raw.get("updated_at"), 40))


class MeojiRepository:
    """Read existing ORM rows inside the host Flask app; never mutate event DB."""
    def list(self, today):
        from app.core.extensions import db
        from app.domains.events.models import Event
        from sqlalchemy.orm import selectinload
        stmt = db.select(Event).where(Event.end_date >= today).options(
            selectinload(Event.category), selectinload(Event.sido), selectinload(Event.tags)
        ).order_by(Event.id).limit(10001)
        rows = db.session.execute(stmt).scalars().all()
        if len(rows) > 10000:
            raise RuntimeError("CATALOG_TOO_LARGE")
        result = []
        for e in rows:
            try:
                result.append(normalize(dict(
            id=e.id, title=e.title, start_date=e.start_date, end_date=e.end_date,
            category=e.category.name if e.category else "", sido=e.sido.name if e.sido else "",
            venue_name=e.venue_name, address=e.address, description=e.description,
            price=e.price, is_free=e.is_free, fee_text=e.fee_text,
            homepage_url=e.homepage_url, tags=[t.name for t in e.tags], updated_at=e.updated_at,
            play_time=getattr(e, 'play_time', None),
                )))
            except (ValueError, TypeError, AttributeError):
                logger.warning('Skipping invalid Meoji event id=%s', e.id)
        return result

    def preferences(self, user_id):
        from app.core.extensions import db
        from app.domains.bookmarks.models import Bookmark
        from app.domains.events.models import Event
        from sqlalchemy.orm import selectinload
        stmt = db.select(Event).join(Bookmark, Bookmark.event_id == Event.id).where(
            Bookmark.user_id == int(user_id)
        ).options(selectinload(Event.tags)).order_by(Bookmark.created_at.desc(), Bookmark.id.desc()).limit(50)
        return recent_tags(db.session.execute(stmt).scalars())
