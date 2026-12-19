# Architecture — Merge Empire

## Overview

Merge Empire is a browser-based Idle Tycoon + Merge + Multiplayer game built as a **separated frontend/backend** monorepo.

```
merge-empire/
├── backend/               # FastAPI + PostgreSQL + Redis + WebSockets
│   ├── app/
│   │   ├── api/           # REST endpoints + WS handlers (auth, game, saves, leaderboards, achievements, missions, friends)
│   │   ├── core/          # config, database, security, logging
│   │   ├── models/        # SQLAlchemy ORM models (User, GameState, Building, Upgrade, Inventory, Achievement, Mission, Friendship, Session)
│   │   ├── crud/          # DB access layer (parameterised queries via ORM)
│   │   └── schemas/       # Pydantic request/response schemas (versioned save data)
│   ├── alembic/           # DB migrations
│   ├── tests/             # pytest + httpx + SQLAlchemy test DB
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── Dockerfile
│   └── .env.example
├── frontend/              # Phaser 3 game + HTML/CSS/JS UI
│   ├── index.html
│   ├── css/               # responsive stylesheets
│   ├── js/
│   │   ├── game/          # game logic: board, buildings, merge, economy, save (client-side cache)
│   │   ├── ui/            # UI logic: panels, leaderboard, auth, missions, friends, audio, settings
│   │   └── api/           # API client (fetch + WS, retries, backoff)
│   └── assets/            # images, audio, fonts (lazy-loaded, compressed)
├── docs/                  # architecture, schema, gameplay, milestones, api-docs, reviews
├── docker-compose.yml     # staging/production service definitions
├── README.md
└── .gitignore
```

## Core Design Principles (from master instruction)

| Rule | How it's implemented |
|------|---------------------|
| Separate frontend & backend | `backend/` (FastAPI) and `frontend/` (Phaser) are independent; communicate over HTTPS REST + WebSocket |
| Game logic separate from UI logic | `frontend/js/game/*` contains pure game rules (merge, economy, offline calc); `frontend/js/ui/*` only handles rendering/input |
| Reusable components & modules | Game systems are small classes (`Board`, `Building`, `Economy`); UI is componentised panels |
| Server-side validation | Pydantic schemas + CRUD-layer validation; client-submitted balances/scores never trusted |
| Database migrations | Alembic, versioned, one migration per change |
| Secrets in environment variables | `core/config.py` reads from `.env` via `pydantic-settings`; `.env` in `.gitignore`; `.env.example` committed |
| Never trust client balances/scores | All income/produce/merge events recomputed server-side from timestamps, never accepted from client |
| Versioned save data | Save payload carries `save_version`; migration logic on load |
| Structured error handling | Global exception handlers, standard JSON error shape, logging correlation IDs |

## Network Model

- **REST (HTTPS)**: auth, saves, leaderboards, achievements, missions, friends, profile. Stateless, retryable, cached where safe.
- **WebSocket**: real-time multiplayer presence, friend activity, live leaderboard deltas. Reconnect with exponential backoff; state reconciles on reconnect.
- **Offline production**: server stores `last_seen_at`; on reconnect, computes idle production from elapsed time (capped, anti-cheat bounded).

## Data Flow

```
Client input (tap/merge/upgrade)
  → UI layer validates immediate interaction
  → Game layer computes local optimistic result
  → API client sends action to backend (REST or WS)
  → Backend authenticates (JWT), validates action server-side
  → CRUD recomputes economy from last_seen_at + action
  → DB writes new state; response returns authoritative delta
  → Client applies authoritative delta (overrides optimistic if mismatch)
  → WS broadcasts presence/leaderboard changes to friends
```

## Authentication & Sessions

- Password registration/login with bcrypt/argon2 hashing, rate-limited.
- JWT access token (short-lived) + refresh token (httpOnly cookie recommended).
- Every state-changing endpoint requires `Authorization: Bearer <token>`.
- WebSocket auth via query param token validated on connect.

## Anti-Cheat Model

- Client never sends absolute balances, scores, or "produced" amounts.
- Client sends *intent* (e.g. "merge building A into B", "claim offline income").
- Server recomputes everything from source of truth: `last_seen_at`, building levels, upgrade flags, mission progress.
- Idle production capped at `MAX_OFFLINE_HOURS` (default 48h) to prevent exaggerated offline claims.
- Leaderboard scores server-computed only.

## Secrets

Never commit real secrets. `.env.example` documents required keys with placeholder values:

```
DATABASE_URL=postgresql+psycopg2://merge:merge@localhost:5432/merge_empire
REDIS_URL=redis://localhost:6379/0
SECRET_KEY=CHANGE_ME_MIN_32_CHARS
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
MAX_OFFLINE_HOURS=48
ENVIRONMENT=development
```

Real values live in `.env` (gitignored) and CI/CD secrets in production.

## Phaser Game Architecture

- `game.js` — Phaser Game config, scene boot/preload/create/update, delta-time step.
- `board.js` — Grid of tile slots; building placement, drag/drop, merge snap-to-grid.
- `building.js` — Building entity: level, type, production rate, cost, visual state.
- `merge.js` — Merge rules: two same-level buildings → one level+1 building.
- `economy.js` — Resource/income computation, offline calc, costs.
- `save.js` — Client-side save/load cache (IndexedDB/localStorage fallback) with versioning.

## UI Architecture

- `ui.js` — Root UI manager, screen stack, modal/loading/error/success states.
- `panel.js` — Reusable panel component (buildings, upgrades, inventory, settings).
- `leaderboard.js`, `mission.js`, `friend.js`, `auth.js` — feature panels.
- `audio.js` — Audio manager with toggle, Web Audio API fallback.
- `settings.js` — fullscreen, audio, graphics quality, controls.

## Testing Strategy

- Backend: `pytest` + `httpx` + test PostgreSQL; migrations run on test DB; every endpoint tested for 200/400/401/403/422/500.
- Frontend: manual QA checklist per milestone; browser dev-tools memory profiling over long sessions.
- Security & performance review performed before launch (see docs/security-review.md, docs/performance-review.md).
