"""Run the chatbot alone against local MySQL, without Kakao credentials."""
import atexit
import os
from pathlib import Path
import secrets
import sys
from uuid import uuid4
from threading import Event, Thread

TEAM_ROOT = Path(os.environ.get(
    "MEOJI_BE_PATH", str(Path(__file__).resolve().parents[2] / "Meoji_BE")
)).resolve()
if not (TEAM_ROOT / "app/core/config.py").is_file():
    raise SystemExit("Set MEOJI_BE_PATH to the local Meoji_BE checkout.")
sys.path.insert(0, str(TEAM_ROOT))

from dotenv import load_dotenv

load_dotenv(TEAM_ROOT / ".env")
os.environ.setdefault("MEOJI_OLLAMA_KEEP_ALIVE", "-1")
from flask import Flask, jsonify, request
import sqlalchemy as sa
from sqlalchemy.engine import make_url
from app.core.config import Config
from app.core.extensions import db
from app.domains.users.models import User
from meoji_chat.api import create_blueprint
from meoji_chat.catalog import CachedRepository, MeojiRepository
from meoji_chat.engine import today_kst
from meoji_chat.sql_store import SQLStore
from meoji_chat.llm import warm_model


def create_dev_app():
    app = Flask("meoji_chat_local_development")
    app.config.from_object(Config)
    uri = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if uri.get_backend_name() != "mysql" or uri.host not in ("localhost", "127.0.0.1", "::1"):
        raise RuntimeError("This development runner requires a loopback MySQL database.")
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        JWT_SECRET_KEY=secrets.token_hex(32),
        MAX_CONTENT_LENGTH=8192,
        CHAT_ALLOWED_ORIGINS=["http://127.0.0.1:5174", "http://localhost:5174"],
    )
    db.init_app(app)
    store = SQLStore(db)
    repository = CachedRepository(MeojiRepository())
    with app.app_context():
        inspector = sa.inspect(db.engine)
        for name in ("user", "chat_conversations", "chat_exchanges", "chat_limits"):
            if not inspector.has_table(name):
                raise RuntimeError("Missing MySQL table " + name + ". Run the team migrations first.")
        previous_user_id = os.environ.get("MEOJI_DEV_USER_ID")
        if previous_user_id:
            user = db.session.get(User, int(previous_user_id))
            if not user or user.nickname != "chat-development" or not user.email.endswith("@local-chat.invalid"):
                raise RuntimeError("MEOJI_DEV_USER_ID must identify this runner's temporary account.")
        else:
            user = User(
                kakao_id=-int(uuid4().int % (10**15)),
                email=uuid4().hex + "@local-chat.invalid",
                nickname="chat-development",
            )
            db.session.add(user)
            db.session.commit()
        user_id = user.id

    def cleanup():
        with app.app_context():
            db.session.rollback()
            with db.engine.begin() as connection:
                # Explicit cleanup also works if a local DB has no FK cascades.
                for table in (store.exchanges, store.conversations, store.limits):
                    connection.execute(sa.delete(table).where(table.c.user_id == user_id))
                connection.execute(sa.delete(User).where(User.id == user_id))
            db.engine.dispose()

    atexit.register(cleanup)

    @app.before_request
    def local_only():
        if request.remote_addr not in ("127.0.0.1", "::1"):
            return jsonify(success=False, message="Local development only"), 403
        if request.host not in ("127.0.0.1:5002", "localhost:5002",
                                "127.0.0.1:5174", "localhost:5174"):
            return jsonify(success=False, message="Unexpected development host"), 403

    # The single temporary account belongs exclusively to this local runner.
    app.register_blueprint(create_blueprint(
        store, repository, identity=lambda: str(user_id), catalog_source="meoji-db-development",
    ))

    @app.get("/api/events/monthly-top")
    def posters():
        events = repository.list(today_kst())
        return jsonify(success=True, data={"events": events[:12]})

    return app


if __name__ == "__main__":
    print("Chat development API: http://127.0.0.1:5002", flush=True)
    print("MySQL events and conversations; one temporary developer session.", flush=True)
    app = create_dev_app()
    print("Loading the local model (up to 60 seconds)...", flush=True)
    try:
        print("Local model ready:", warm_model(), flush=True)
    except Exception as exc:
        print("Model warm-up failed:", type(exc).__name__, flush=True)
    stopped = Event()

    def maintain_model():
        while not stopped.wait(60):
            try:
                warm_model()
            except Exception as exc:
                print("Model recovery pending:", type(exc).__name__, flush=True)

    atexit.register(stopped.set)
    Thread(target=maintain_model, name="local-model-recovery", daemon=True).start()
    try:
        app.run(host="127.0.0.1", port=5002, debug=False, use_reloader=False)
    finally:
        stopped.set()
