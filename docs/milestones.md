# Development Milestones — Merge Empire

Each milestone is small, testable, and must pass its tests before the next begins (master rule 10).

## M0 — Project bootstrap ✅
- Repo layout, docs (architecture, schema, gameplay, milestones, API).
- `.gitignore`, `.env.example`, README.
- Test: docs exist; git repo initialised.

## M1 — Backend skeleton
- FastAPI app factory, config from env, structured logging, error handlers, `/health`.
- SQLAlchemy 2 models + Alembic initial migration.
- Test: `pytest backend/tests/test_health.py` → 200; migrations apply to empty DB.

## M2 — Accounts & profiles
- Register/login (bcrypt), JWT access+refresh, sessions table, `GET /me`, profile update.
- Rate limiting on auth routes (Redis if configured, in-memory fallback).
- Test: register/login/refresh/me happy paths + duplicate email + wrong password + rate-limit + unauthorised access.

## M3 — Game engine (server-authoritative)
- Catalog seeded: buildings, upgrades, achievements, missions.
- `game_states` CRUD; authoritative economy: costs, production, merge validation, offline income (capped), versioned save.
- Endpoints: state get/save, buy, upgrade, merge, claim-offline.
- Test: economy math (cost curve, production, offline cap), merge rules (same type+level, ownership, self-merge rejection, level cap), insufficient funds rejection, client balance never trusted.

## M4 — Progression systems
- Achievements detection & claim; missions (daily/weekly) with UTC reset; progress computed server-side.
- Test: achievement triggers, mission reset boundaries, reward granting idempotency.

## M5 — Social & multiplayer
- Friend requests (pending/accepted), friend list, WebSocket presence (online status, heartbeat, reconnect), leaderboard (server-computed score).
- Test: friend lifecycle, presence join/leave/reconnect, leaderboard ordering & anti-cheat (client-supplied score rejected).

## M6 — Frontend shell
- index.html + CSS (responsive, no horizontal scroll), loading/error/success states, auth screens.
- API client with 401→refresh→retry, backoff, WS manager.
- Test: manual checklist + build smoke (files served, no console errors).

## M7 — Game client
- Phaser board: grid, buildings, drag/tap/keyboard input, merge FX.
- Pure game-logic modules (economy/merge/state) shared with UI; HUD, shop, upgrades, inventory panels.
- Test: logic unit tests in pytest-shaped harness (Node), manual QA checklist.

## M8 — Meta features UI
- Missions, achievements, friends, leaderboard, settings (fullscreen, audio), offline-income modal.
- Test: every panel wired to real endpoint; no dead buttons (master rule 7).

## M9 — Hardening
- Security review + performance review (separate passes), fixes applied.
- Load test script, reconnect soak test, memory soak guidance.
- Backups, rollback procedure, staging vs production compose files.

## M10 — Release readiness
- Final docs pass (API reference complete), README quickstart verified end-to-end, tag v0.1.0.

## Trade-offs & Dependencies (master rule 11)
- **Sync SQLAlchemy + `def` endpoints** (threadpool) over async: simpler, easier to test correctly; game traffic is modest. Revisit if load testing shows contention.
- **SQLite fallback for tests** when Postgres unavailable locally; production targets PostgreSQL via docker-compose. Models use portable types (`Uuid`, `JSON` with JSONB variant) so both run.
- **Redis optional**: rate limiting + presence use in-memory fallback when `REDIS_URL` is unset; production enables Redis.
- **Phaser vendored locally** (no CDN dependency at runtime) — needs one-time download; documented in README if offline.
- **JWT over server-side sessions for API** (stateless, horizontal scale) with DB-backed revocation list for refresh tokens.
