import hmac
import re
import threading
import time
from collections import deque
from urllib.parse import urlsplit
import uuid
import sqlite3
from flask import Blueprint, jsonify, request, session, current_app
from werkzeug.exceptions import RequestEntityTooLarge
from .engine import respond, today_kst, needs_llm
from .matching import detail_index
from .store import Conflict
from .llm import compose_answer, configured_model, extract, model_status, warm_in_background



def same_site(origin, host, allowed):
    """Compare host:port only. Behind a TLS-terminating proxy request.host_url is http://,
    so comparing full URLs wrongly rejects every legitimate https:// browser POST."""
    origin = origin.rstrip('/')
    if origin in allowed:
        return True
    parts = urlsplit(origin)
    default_port = {'https': ':443', 'http': ':80'}.get(parts.scheme)
    def normal(value):
        value = value.lower()
        return value[:-len(default_port)] if default_port and value.endswith(default_port) else value
    netloc = normal(parts.netloc)
    return bool(netloc) and netloc == normal(host)


# The browser waits 15s. Keep the whole server turn, including model calls, inside this budget.
LLM_BUDGET_SECONDS = 10.0
# Coarse per-client-IP limit on top of the per-owner limit; guest cookies are free to mint.
IP_LIMIT_PER_MINUTE = 60


class IpWindow:
    """Process-local sliding window. Multi-worker deployments need a shared store."""
    def __init__(self, limit=IP_LIMIT_PER_MINUTE, window=60.0, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._hits = {}
        self._lock = threading.Lock()

    def allow(self, key):
        now = self.clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            if len(self._hits) > 10000:  # Bound memory against address churn.
                for stale in [k for k, v in self._hits.items() if not v or now - v[-1] >= self.window]:
                    del self._hits[stale]
            return True


def fingerprint_key(secret):
    """Derive a purpose-specific key so the JWT/session signing key is never reused directly."""
    return hmac.digest(secret, b'meoji-chat fingerprint key v2', 'sha256')


def _remaining(deadline, cap):
    """Seconds a model call may still use: at most `cap`, never past the request deadline."""
    return max(0.5, min(float(cap), deadline - time.monotonic()))


def envelope(data):
    return jsonify(success=True, data=data)


class _Reject(Exception):
    """Carries a ready-made error response out of a helper."""
    def __init__(self, response):
        super().__init__()
        self.response = response


def error(code, message, status):
    return jsonify(success=False, code=code, message=message), status


def create_blueprint(store, repository, identity=None, *, catalog_source=None):
    bp = Blueprint('meoji_chat', __name__, url_prefix='/api/chat')

    def owner():
        if identity is not None:
            return 'user:' + str(identity())
        if 'meoji_session' not in session:
            session['meoji_session'] = uuid.uuid4().hex
        return 'guest:' + session['meoji_session']

    ip_window = IpWindow()

    @bp.before_request
    def guard():
        # Per-request bound also covers chunked/unknown-length bodies. Do not shrink
        # the host app's global upload limit (e.g. review photographs).
        request.max_content_length = min(current_app.config.get('MAX_CONTENT_LENGTH') or 8192, 8192)
        if request.method == 'POST' and not ip_window.allow(request.remote_addr or 'unknown'):
            response, code = error('CHAT_RATE_LIMIT', '요청이 너무 많아요. 잠시 후 다시 시도해 주세요.', 429)
            response.headers['Retry-After'] = '60'
            return response, code
        if request.method in ('POST', 'DELETE'):
            origin = request.headers.get('Origin')
            allowed = current_app.config.get('CHAT_ALLOWED_ORIGINS', [])
            if origin and not same_site(origin, request.host, allowed):
                return error('CHAT_ORIGIN', '같은 사이트에서 요청해 주세요.', 403)
            if request.content_length and request.content_length > 8192:
                return error('CHAT_TOO_LARGE', '요청이 너무 큽니다.', 413)

    @bp.errorhandler(RequestEntityTooLarge)
    def too_large(exc):
        return error('CHAT_TOO_LARGE', '요청은 8KB 이하로 보내 주세요.', 413)

    def storage_error(exc):
        current_app.logger.error('chat_storage_unavailable type=%s', type(exc).__name__)
        return error('CHAT_STORE_UNAVAILABLE', '대화 저장소를 사용할 수 없습니다. 잠시 후 다시 시도해 주세요.', 503)

    bp.register_error_handler(sqlite3.DatabaseError, storage_error)
    if identity:
        from sqlalchemy.exc import SQLAlchemyError
        bp.register_error_handler(SQLAlchemyError, storage_error)

    @bp.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @bp.get('/history')
    def history():
        state, version, exchanges = store.read(owner())
        for exchange in exchanges:
            exchange['question'] = '행사 검색 요청'
        return envelope(dict(context=state.get('context', {}), version=version, exchanges=exchanges))

    @bp.delete('/history')
    def clear():
        store.clear(owner())
        return envelope(dict(cleared=True))

    @bp.get('/status')
    def status():
        owner()
        try:
            count = len(repository.list(today_kst()))
        except Exception:
            current_app.logger.warning('Chat catalog unavailable')
            return error('CHAT_CATALOG_UNAVAILABLE', '행사 DB 연결을 확인할 수 없습니다.', 503)
        ai_status = model_status()
        if ai_status == 'available':
            # The chat panel asks for status when it opens; start loading before the first question.
            warm_in_background()
        return envelope(dict(ready=count > 0, event_count=count, engine='ollama-intent' if configured_model() else 'grounded-rules', model=configured_model(), ai_status=ai_status,
                             source=catalog_source or ('meoji-db' if identity else 'imported-catalog')))

    @bp.post('')
    def chat():
        user = owner()  # Host JWT validation happens before reading private state.
        try:
            text, request_id = _parse_body(request.get_json(silent=True))
            token = _fingerprint(user, request_id, text)
        except _Reject as reject:
            return reject.response
        deadline = time.monotonic() + LLM_BUDGET_SECONDS
        try:
            state, version, _ = store.read(user)
            cached = store.cached(user, request_id, token)
            if cached:
                return envelope(cached)
            if not store.limit(user):
                response, code = error('CHAT_RATE_LIMIT', '잠시 후 다시 질문해 주세요. 분당 20회까지 가능합니다.', 429)
                response.headers['Retry-After'] = '60'
                return response, code
            try:
                events, tags = _load_events(text, state, user)
            except Exception:
                current_app.logger.warning('Chat event retrieval failed')
                return error('CHAT_CATALOG_UNAVAILABLE', '행사 DB를 조회하지 못했어요. 잠시 후 다시 시도해 주세요.', 503)
            intent, notice = _model_intent(text, state, events, deadline)
            try:
                result, state = respond(text, state, events, bookmark_tags=tags, intent=intent)
            except Exception as exc:
                current_app.logger.error('chat_engine_failed request_id=%s type=%s', request_id, type(exc).__name__)
                return error('CHAT_ENGINE_ERROR', '추천을 처리하지 못했어요. 조건을 바꾸거나 잠시 후 다시 시도해 주세요.', 500)
            if intent is not None:
                result['engine'] = 'ollama-intent'
            notice = _model_wording(text, result, notice, deadline)
            if notice:
                result['notice'] = notice
            store.save(user, version, request_id, token, state, result)
            return envelope(result)
        except Conflict:
            try:
                cached = store.cached(user, request_id, token)
            except Conflict:
                cached = None
            if cached:
                return envelope(cached)
            return error('CHAT_CONFLICT', '다른 요청이 먼저 처리됐어요. 대화를 새로 불러온 뒤 다시 보내 주세요.', 409)

    def _parse_body(body):
        """Validate the JSON body; returns (message, request_id) or raises _Reject."""
        if not isinstance(body, dict) or set(body) - {'message', 'request_id'}:
            raise _Reject(error('CHAT_INPUT', 'message와 request_id만 전송해 주세요.', 400))
        text, request_id = body.get('message'), body.get('request_id')
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 500:
            raise _Reject(error('CHAT_INPUT', '질문은 1~500자로 입력해 주세요.', 400))
        if not isinstance(request_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{16,80}', request_id):
            raise _Reject(error('CHAT_INPUT', '유효한 request_id가 필요합니다.', 400))
        return text.strip(), request_id

    def _fingerprint(user, request_id, text):
        """Retry identity that never stores the submitted message itself."""
        secret = current_app.config.get('JWT_SECRET_KEY' if identity else 'SECRET_KEY')
        if not secret:
            raise _Reject(error('CHAT_STORE_UNAVAILABLE', '대화 저장 설정을 확인해 주세요.', 503))
        if isinstance(secret, str):
            secret = secret.encode('utf-8')
        digest = hmac.digest(fingerprint_key(secret), f'meoji-chat\0{user}\0{request_id}\0{text}'.encode('utf-8'), 'sha256')
        return 'hmac:v2:' + digest.hex()

    def _load_events(text, state, user):
        """Catalog rows plus, for signed-in users who opted in, their bookmark tags."""
        events = repository.list(today_kst(), fresh=detail_index(text) is not None)
        use_bookmarks = '찜 기반' in text or state.get('context', {}).get('use_bookmarks')
        tags = repository.preferences(user.split(':', 1)[1]) if identity and use_bookmarks else []
        return events, tags

    def _model_intent(text, state, events, deadline):
        """Optional local model pass. Returns (intent or None, notice or None)."""
        try:
            if events and needs_llm(text, state, today_kst()):
                return extract(text, today_kst(), timeout=_remaining(deadline, 8)), None
        except Exception as exc:
            current_app.logger.warning('chat_intent_failed type=%s', type(exc).__name__)
            if isinstance(exc, TimeoutError):
                warm_in_background()  # Usually a cold model; let it finish loading for the next turn.
                return None, '이 답변은 AI 응답 시간이 초과되어 조건·태그 검색으로 처리했어요.'
            return None, '이 답변은 로컬 AI에 연결하지 못해 조건·태그 검색으로 처리했어요.'
        return None, None

    def _model_wording(text, result, notice, deadline):
        """Friendly answer from DB fields. The model only picks the highlight, and is skipped
        when it is unavailable or the time budget is nearly spent."""
        if not result['recommendations']:
            return notice
        detail = detail_index(text) is not None
        use_model = not notice and not detail and configured_model() is not None and _remaining(deadline, 8) >= 2
        try:
            answer = compose_answer(text, result['recommendations'], detail=detail,
                                    timeout=_remaining(deadline, 8), use_model=use_model)
            if use_model and answer:
                result['engine'] = 'ollama-answer'
        except Exception as exc:
            current_app.logger.warning('chat_wording_failed type=%s', type(exc).__name__)
            if isinstance(exc, TimeoutError):
                warm_in_background()
            notice = notice or (
                '이 답변은 AI 응답 시간이 초과되어 기본 안내로 보여 드려요.'
                if isinstance(exc, TimeoutError)
                else '이 답변은 로컬 AI 답변을 생성하지 못해 기본 안내로 보여 드려요.'
            )
            answer = compose_answer(text, result['recommendations'], detail=detail, use_model=False)
        if answer:
            result['message'] = answer
        return notice

    return bp
