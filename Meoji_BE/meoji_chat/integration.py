"""Register into the existing Meoji Flask app after extensions are initialized."""
import os
from .api import create_blueprint
from .catalog import MeojiRepository, CachedRepository
from .sql_store import SQLStore


def register_chat(app):
    # Idempotent: create_app() may already call this, and tests/scripts may call it again.
    if 'meoji_chat' in app.blueprints:
        return
    from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
    from app.core.extensions import db
    from app.domains.users.service import get_user

    def identity():
        verify_jwt_in_request()
        user_id = get_jwt_identity()
        get_user(int(user_id))  # Reject still-signed tokens belonging to withdrawn users.
        return user_id

    app.config.setdefault('CHAT_ALLOWED_ORIGINS', [x.strip().rstrip('/') for x in os.environ.get('CHAT_ALLOWED_ORIGINS','').split(',') if x.strip()])
    store = SQLStore(db)
    app.extensions['chat_store'] = store
    app.register_blueprint(create_blueprint(store, CachedRepository(MeojiRepository()), identity))

    @app.cli.command('chat-prune')
    def prune_chat():
        """Delete expired chat text; schedule daily even without traffic."""
        store.prune()
        print('Expired chat data removed.')
