import os
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException
from .api import create_blueprint, error
from .store import Store, ImportedRepository
from .catalog import CachedRepository
from .secret import load_secret
from .preview_catalog import PublicEventRepository, TeamDBRepository, fetch_public_events, team_db_uri


def create_app(config=None):
    root = Path(__file__).resolve().parents[2]
    app = Flask(__name__, static_folder=None)
    data = root / '.local'
    data.mkdir(exist_ok=True)
    secret = (config or {}).get('SECRET_KEY') or os.environ.get('CHAT_SECRET_KEY')
    if not secret:
        secret = load_secret(data / 'session.key')
    app.config.update(SECRET_KEY=secret, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      SESSION_COOKIE_SECURE=os.environ.get('CHAT_HTTPS') == '1', MAX_CONTENT_LENGTH=8192,
                      CHAT_STORE_PATH=os.environ.get('CHAT_STORE_PATH', str(data/'chat.sqlite3')),
                      CHAT_ALLOWED_ORIGINS=['http://127.0.0.1:5173', 'http://localhost:5173'])
    if config:
        app.config.update(config)
    store = Store(app.config['CHAT_STORE_PATH'])
    app.extensions['chat_store'] = store
    team_catalog = app.config.get('CHAT_USE_TEAM_CATALOG', False)
    source = None
    if team_catalog:
        # Prefer read-only DB access: the public list API omits descriptions, fees and tags.
        uri = app.config.get('CHAT_TEAM_DB_URI') or team_db_uri(root)
        repository, source = (TeamDBRepository(uri), 'meoji-db-readonly') if uri else (PublicEventRepository(), 'meoji-public-api')
    else:
        repository = ImportedRepository(store)
    app.register_blueprint(create_blueprint(store, CachedRepository(repository), catalog_source=source))

    if team_catalog:
        @app.get('/api/events/monthly-top')
        def monthly_top():
            size = request.args.get('size', default=12, type=int)
            try:
                return jsonify(success=True, data=fetch_public_events(
                    'monthly-top', size=max(1, min(size, 20)),
                ))
            except Exception:
                return error('CHAT_CATALOG_UNAVAILABLE', '인기 행사를 불러올 수 없습니다.', 503)

    @app.errorhandler(HTTPException)
    def http_error(e):
        return error('HTTP_'+str(e.code), '요청을 처리할 수 없습니다.', e.code)

    @app.get('/')
    def index():
        return send_from_directory(root/'dist', 'index.html')

    @app.get('/assets/<path:name>')
    def assets(name):
        return send_from_directory(root/'dist'/'assets', name)

    return app
