서버 47개 통과 (독립 42개, 로컬 팀 백엔드 통합 5개). 팀 테스트는 격리 SQLite에서 실행했으며 운영 MySQL 및 실제 Ollama는 미검증.
프런트 4개 및 프로덕션 빌드 통과.
Review follow-up: 49 server tests, 4 frontend tests, build and patch apply checks passed. MySQL v04 migration was not run against a live MySQL server.
Follow-up: 51 server tests, 5 frontend tests, build and patch checks passed.
Review 2026-11-16: server 73 collected, 59 passed, 14 skipped (5 team-backend integration, 9 SQLAlchemy store contract run only with the team environment). SQLite store contract passes. Frontend vitest could not run in this review (Windows node_modules native binding); tsc --noEmit passes.

Local sync: API Origin validation matches the integration patch. All 51 server tests passed. HTTPS reverse proxies require CHAT_ALLOWED_ORIGINS.

Final check 2026-11-16 16:00: 84 server tests pass 6/6 runs with MEOJI_BE_PATH set (team-backend integration included, run in a venv with Meoji_BE/requirements.txt incl. boto3); 79 pass + 5 skipped without it. Frontend 5 tests and build pass.
Fixes: register_chat is idempotent (create_app already registers it); session key read retries on Windows sharing violation; chat history timestamps strictly increase per owner (coarse clock ties reordered history).
integration/Meoji_BE.patch regenerated from live Meoji_BE/meoji_chat and verified to reproduce every file on a clean checkout. app/__init__.py's register_chat(app) call is still applied by hand (not in the patch). MySQL migrations not run against a live server.

Friendly answers 2026-11-16: answers are multi-line and friendly (period with days left, place+address, fee, intro, reasons, other options; detail adds tags/homepage), rendered only from DB fields, and shown even without the LLM. Server 90 tests pass with MEOJI_BE_PATH (0 skipped); frontend 5 tests + build pass. Meoji_BE.patch regenerated (15 files verified on clean clone); Meoji_FE.patch CSS line updated (pre-line) and applies to current Meoji_FE.
Local MySQL: Docker container meoji-mysql on 127.0.0.1:3307; flask db upgrade ran all migrations including meoji_chat_v03/v04 on MySQL 8.0.
Standalone preview 2026-11-16: run.py now reads the team MySQL read-only (MEOJI_TEAM_DB_URI or sibling Meoji_BE/.env) instead of the public list API, which omits description/fee/tags/homepage. Fixed MySQL 0/1 is_free being dropped; added play_time (🕒). Verified on the live local DB: 65 events, all with descriptions. 91 server tests pass with MEOJI_BE_PATH; BE patch regenerated (15 files verified).
