# Merge Empire — Project Documentation

**Version:** 1.0 (Milestone 2 Complete)  
**Last Updated:** 2026-12-19  
**Status:** Backend complete, ready for Milestone 5 (Phaser 3 Frontend Integration)

---

## Table of Contents
1. [Architecture Overview](#1-architecture-overview)
2. [Technology Stack](#2-technology-stack)
3. [Database Schema](#3-database-schema)
4. [Economy Engine](#4-economy-engine)
5. [API Reference](#5-api-reference)
6. [Security Model](#6-security-model)
7. [Test Results](#7-test-results)
8. [Development Laws](#8-development-laws)

---

## 1. Architecture Overview

### Core Principles
- **Server-Authoritative**: All gameplay validation happens on the server
- **Anti-Cheat by Design**: Client resource totals ignored; server recomputes everything
- **Versioned Saves**: Every save increments version; enables rollback/audit
- **Offline Production**: Capped at 48 hours, computed on sync using server time only
- **Stateless Auth**: JWT access + refresh tokens with Argon2 password hashing

### Component Diagram
```
┌─────────────────┐     HTTPS/JSON      ┌─────────────────┐
│  Phaser 3       │ ◄─────────────────► │  FastAPI        │
│  Frontend       │                     │  Backend        │
│  (Milestone 5)  │                     │                 │
└─────────────────┘                     └────────┬────────┘
                                                  │
                    ┌─────────────────────────────┼─────────────────────────────┐
                    ▼                             ▼                             ▼
            ┌───────────────┐             ┌───────────────┐             ┌───────────────┐
            │  PostgreSQL   │             │  Redis        │             │  In-Memory    │
            │  (Production) │             │  (Cache/      │             │  SQLite       │
            │               │             │   Sessions)   │             │  (Tests)      │
            └───────────────┘             └───────────────┘             └───────────────┘
```

---

## 2. Technology Stack

### Backend (Python 3.11+)
| Component | Library | Version |
|---|---|---|
| Web Framework | FastAPI | 0.109+ |
| ORM | SQLAlchemy | 2.0+ |
| Database | PostgreSQL / SQLite | 15+ / 3.45+ |
| Auth | python-jose (JWT), passlib (Argon2) | 3.3+ / 1.7+ |
| Validation | Pydantic / Pydantic-Settings | 2.5+ / 2.1+ |
| Testing | pytest, httpx | 7.4+ / 0.26+ |
| Migrations | Alembic | 1.13+ |

### Frontend (Planned - Milestone 5)
| Component | Library | Version |
|---|---|---|
| Game Engine | Phaser 3 | 3.70+ |
| Build Tool | Vite | 5.0+ |
| Language | TypeScript | 5.3+ |
| State Management | Zustand / Signals | Latest |

---

## 3. Database Schema

### Core Tables

#### `users`
| Column | Type | Constraints |
|---|---|---|
| `id` | String(36) | PK, UUID v4 |
| `username` | String(50) | Unique, Not Null |
| `email` | String(100) | Unique, Not Null |
| `password_hash` | String(255) | Not Null |
| `created_at` | DateTime | Default: UTC now |

#### `user_sessions` (Refresh Tokens)
| Column | Type | Constraints |
|---|---|---|
| `id` | String(36) | PK, UUID v4 |
| `user_id` | String(36) | FK → users.id |
| `refresh_token_hash` | String(255) | Not Null |
| `expires_at` | DateTime | Not Null |
| `created_at` | DateTime | Default: UTC now |
| `revoked_at` | DateTime | Nullable |

#### `game_state` (Primary Game Data)
| Column | Type | Constraints |
|---|---|---|
| `id` | Integer | PK, Auto |
| `user_id` | String(36) | FK → users.id, Unique |
| `version` | Integer | Default: 1 |
| `total_resources` | JSON | Default: {"gold": 0, "gems": 0} |
| `production_per_second` | JSON | Default: {"gold": 0, "gems": 0} |
| `buildings` | JSON | Default: [] |
| `upgrades` | JSON | Default: {} (dict: upgrade_id → bool) |
| `inventory` | JSON | Default: {} |
| `achievements` | JSON | Default: [] |
| `missions` | JSON | Default: {} |
| `friends` | JSON | Default: [] (list of user_ids) |
| `last_seen_at` | DateTime | Default: UTC now |
| `created_at` | DateTime | Default: UTC now |
| `updated_at` | DateTime | On update: UTC now |

#### `friend_requests`
| Column | Type | Constraints |
|---|---|---|
| `id` | Integer | PK, Auto |
| `from_user_id` | String(36) | FK → users.id |
| `to_user_id` | String(36) | FK → users.id |
| `status` | String(20) | pending/accepted/rejected |
| `created_at` | DateTime | Default: UTC now |

#### Catalog Tables (Seeded on Startup)

##### `building_types`
| Column | Type |
|---|---|
| `id` | String(50) PK |
| `name` | String(100) |
| `description` | Text |
| `base_cost` | Integer |
| `cost_multiplier` | Float |
| `base_production` | Float |
| `production_multiplier` | Float |
| `resource_type` | String(20) |
| `max_level` | Integer (default 20) |

##### `upgrade_types`
| Column | Type |
|---|---|
| `id` | Integer PK |
| `upgrade_id` | String(50) Unique |
| `name` | String(100) |
| `description` | Text |
| `target_building_type` | String(50) FK |
| `effect_type` | String(50) |
| `effect_value` | Float |
| `base_cost` | Integer |
| `cost_multiplier` | Float |
| `max_level` | Integer |

##### `achievement_types`
| Column | Type |
|---|---|
| `id` | String(50) PK |
| `name` | String(100) |
| `description` | Text |
| `trigger_type` | String(50) |
| `trigger_value` | JSON |
| `reward_type` | String(50) |
| `reward_value` | JSON |

##### `mission_types`
| Column | Type |
|---|---|
| `id` | String(50) PK |
| `name` | String(100) |
| `description` | Text |
| `mission_type` | String(50) (daily/weekly/once) |
| `target_type` | String(50) |
| `target_value` | Integer |
| `reward_type` | String(50) |
| `reward_value` | JSON |

---

## 4. Economy Engine

### Core Module: `app/core/economy.py`

Pure math functions — no DB, no FastAPI, no side effects. Fully testable.

### Formulas

#### Building Production
```python
def building_production_per_second(base_production: float, production_multiplier: float, level: int) -> float:
    return base_production * (production_multiplier ** (level - 1))
```

#### Building Cost
```python
def building_cost(base_cost: int, cost_multiplier: float, owned_count: int) -> int:
    return int(base_cost * (cost_multiplier ** owned_count))  # floor
```

#### Total Production
```python
def total_production_per_second(buildings: list[dict], catalog: dict, upgrade_multiplier: float = 1.0) -> dict:
    # Sums production across all buildings, applies upgrade multiplier
```

#### Offline Accrual (Capped at 48h)
```python
def offline_accrual(current_production: dict, last_seen_at: datetime, 
                     now: datetime = None, max_offline_hours: int = 48) -> tuple[dict, float]:
    # Returns (gained_resources, elapsed_hours)
    # Uses server time only; client last_seen_at ignored for calculation
```

#### Merge Validation
```python
def can_merge(building_a: dict, building_b: dict, max_level: int = 20) -> tuple[bool, str]:
    # Same type, same level, both < max_level
```

#### Merge Application
```python
def apply_merge(buildings: list[dict], target_id: str, source_id: str, 
                max_level: int = 20) -> tuple[list[dict], dict | None]:
    # Consumes both, creates new level+1 building with new UUID
    # Preserves target's position
```

#### Upgrade Cost
```python
def upgrade_cost(base_cost: int, cost_multiplier: float, owned_count: int) -> int:
    return int(base_cost * (cost_multiplier ** owned_count))
```

#### Upgrade Multiplier
```python
def calculate_upgrade_multiplier(owned_upgrades: list[int], upgrade_catalog: dict) -> float:
    # Multiplies all owned upgrade effect_values
```

---

## 5. API Reference

### Authentication
| Endpoint | Method | Body | Response |
|---|---|---|---|
| `/api/auth/register` | POST | `{username, email, password}` | `{access_token, refresh_token, token_type}` |
| `/api/auth/login` | POST | `username, password` (form) | `{access_token, refresh_token, token_type}` |
| `/api/auth/refresh` | POST | `{refresh_token}` | `{access_token, token_type}` |
| `/api/auth/me` | GET | — | `{id, username, email}` |

### Game State
| Endpoint | Method | Auth | Body | Response |
|---|---|---|---|---|
| `/api/game_state/sync` | GET | JWT | — | Full GameState + offline accrual |
| `/api/game_state/save` | POST | JWT | `{buildings, upgrades, inventory, achievements, missions, friends}` | `{success, version, last_seen_at}` |

**Save Payload (Client → Server):**
```json
{
  "buildings": [{"id": "uuid", "type": "gold_mine", "level": 1, "x": 100, "y": 200}],
  "upgrades": {"1": true, "2": false},
  "inventory": {"wood": 50, "stone": 10},
  "achievements": ["first_mine", "level_5"],
  "missions": {"daily_gold": {"progress": 100, "completed": true}},
  "friends": ["user-uuid-1", "user-uuid-2"]
}
```

**Sync Response (Server → Client):**
```json
{
  "user_id": "uuid",
  "version": 42,
  "total_resources": {"gold": 15000, "gems": 50},
  "production_per_second": {"gold": 12.5, "gems": 0.2},
  "buildings": [...],
  "upgrades": {"1": true},
  "inventory": {...},
  "achievements": [...],
  "missions": {...},
  "friends": [...],
  "last_seen_at": "2026-12-19T12:00:00Z",
  "offline_gained": {"gold": 5000, "gems": 10},
  "offline_hours": 2.5
}
```

### Buildings
| Endpoint | Method | Auth | Body | Response |
|---|---|---|---|---|
| `/api/building/buy` | POST | JWT | `{building_type: "gold_mine"}` | `{building: {...}, gold_spent: 50, new_gold_total: 50}` |
| `/api/building/merge` | POST | JWT | `{target_id: "uuid", source_id: "uuid"}` | `{merged: {...}, buildings: [...]}` |

### Upgrades
| Endpoint | Method | Auth | Body | Response |
|---|---|---|---|---|
| `/api/upgrade/buy` | POST | JWT | `{upgrade_id: 1}` | `{upgrade_id: 1, gold_spent: 100, new_gold_total: 0}` |

### Missions
| Endpoint | Method | Auth | Body | Response |
|---|---|---|---|---|
| `/api/mission/catalog` | GET | JWT | — | List of all missions |
| `/api/mission/my` | GET | JWT | — | My mission progress |
| `/api/mission/complete` | POST | JWT | `{mission_id: "daily_gold"}` | `{reward_granted: {"gold": 500}}` |

### Achievements
| Endpoint | Method | Auth | Body | Response |
|---|---|---|---|---|
| `/api/achievement/catalog` | GET | JWT | — | List of all achievements |
| `/api/achievement/my` | GET | JWT | — | My achievements |
| `/api/achievement/claim` | POST | JWT | `{achievement_id: "first_mine"}` | `{reward_granted: {"gold": 100}}` |

### Friends
| Endpoint | Method | Auth | Body/Params |
|---|---|---|---|
| `/api/friends/request` | POST | JWT | `{username: "target"}` |
| `/api/friends/accept` | POST | JWT | `{request_id: 123}` |
| `/api/friends/reject` | POST | JWT | `{request_id: 123}` |
| `/api/friends/remove` | POST | JWT | `{friend_id: "uuid"}` |
| `/api/friends/list` | GET | JWT | — |
| `/api/friends/pending` | GET | JWT | — |

### Leaderboard
| Endpoint | Method | Auth | Response |
|---|---|---|---|
| `/api/leaderboard/global` | GET | JWT | Top 100 by server-computed gold |
| `/api/leaderboard/friends` | GET | JWT | Friends' rankings |

---

## 6. Security Model

### Authentication Flow
```
1. Register/Login → Access Token (15 min) + Refresh Token (30 days)
2. Access Token in Authorization: Bearer header
3. Refresh Token rotation on /api/auth/refresh
4. Revoked refresh tokens stored in user_sessions
```

### Anti-Cheat Measures
| Vector | Protection |
|---|---|
| Resource manipulation | Client `total_resources` ignored; server recomputes from buildings + offline |
| Time manipulation | Offline accrual uses `datetime.now(timezone.utc)` server-side only; 48h cap |
| Double claim | `last_seen_at` updated to `now` after each accrual |
| Unverified rewards | Mission/achievement completion verified server-side against triggers |
| Unauthorized actions | All endpoints require valid JWT; user_id derived from token, not payload |

### Password Security
- Argon2id via `passlib` (memory-hard, resistant to GPU cracking)
- Minimum 8 characters enforced at registration

### CORS / Headers
- `CORSMiddleware` configured for specific origins
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`

---

## 7. Test Results

### Test Structure
```
tests/
├── conftest.py              # Fixtures: db_session, client, auth_headers, test_user
├── test_auth.py             # Auth: register, login, refresh, me
├── test_game_state.py       # Sync, save, versioning, offline
├── test_building.py         # Buy, merge, validation
├── test_upgrades.py         # Buy, duplicate prevention
├── test_mission.py          # Catalog, progress, completion (verified)
├── test_achievement.py      # Catalog, claim (verified)
├── test_friends.py          # Request, accept, reject, list
├── test_leaderboard.py      # Global, friends, anti-cheat
├── test_economy.py          # Baseline: 25 formula/engine tests
└── test_economy_advanced.py # Milestone 2: 55 comprehensive tests
```

### Milestone 2 Test Categories (test_economy_advanced.py)

| Category | Tests | Key Validations |
|---|---:|---|
| **Offline Production** | 9 | 48h cap, multi-resource, no double-claim, restart recovery, clock skew, disconnect/reconnect |
| **Economy Balance** | 8 | Cost progressions, production scaling, upgrade costs, merge analysis, level caps |
| **Merge Engine** | 10 | Levels 1-19, duplicate prevention, both consumed, full board, property preservation, invalid IDs, idempotency |
| **Building/Upgrade Engine** | 7 | Affordability, invalid types, independent cost scaling, ownership validation, production effects, recalculation, cost deduction |
| **Persistence/Recovery** | 6 | Structural fields saved, resources ignored, version increments, last_seen_at advances, concurrent saves, crash consistency |
| **Boundary Conditions** | 6 | Max buildings (1000), high-level production, cost overflow, large elapsed time, max level merge blocked, 19→20 |
| **Concurrent Transactions** | 3 | Buy race, merge race, upgrade race (sequential simulation) |
| **Economic Progression** | 6 | 10min, 1hr, 24hr, 7day, 30day simulations, inflation prevention |

### Full Test Suite Results
```
=======================================
136 passed, 2 warnings in 27.69s
=======================================
- test_economy.py: 25 passed
- test_economy_advanced.py: 55 passed  
- test_auth.py: 5 passed
- test_game_state.py: 4 passed
- test_building.py: 8 passed
- test_upgrades.py: 3 passed
- test_mission.py: 7 passed
- test_achievement.py: 6 passed
- test_friends.py: 12 passed
- test_leaderboard.py: 9 passed
```

---

## 8. Development Laws (From Master Instructions)

1. **Server Authority** — All validation server-side
2. **Explicit Milestones** — No work without user approval
3. **Test-First** — Tests written before/during implementation
4. **Security by Default** — Anti-cheat built into architecture
5. **Pure Functions** — Economy math isolated, no side effects
6. **Versioned Saves** — Every sync increments version
7. **Offline Cap** — 48 hours maximum accrual
8. **Structural Persistence** — Buildings/upgrades/inventory saved; resources computed
9. **No Magic Numbers** — All formulas in `economy.py` with catalog config
10. **Concurrency Aware** — Race condition tests for all mutations
11. **Documentation Current** — Updated with every milestone
12. **Regression Prevention** — Full suite runs after every change

---

## Next Steps: Milestone 5 — Phaser 3 Frontend Integration

### Planned Frontend Architecture
```
src/
├── main.ts                 # Game bootstrap
├── scenes/
│   ├── BootScene.ts        # Asset loading
│   ├── MainGameScene.ts    # Primary gameplay
│   └── UIScene.ts          # HUD, menus
├── systems/
│   ├── EconomySystem.ts    # Client-side production display
│   ├── BuildingSystem.ts   # Placement, merge visualization
│   └── SaveSystem.ts       # Periodic sync to backend
├── network/
│   └── ApiClient.ts        # Typed API calls with JWT handling
└── types/
    └── game.ts             # Shared TypeScript interfaces
```

### Integration Points
1. **Initial Load** → `GET /api/game_state/sync` → hydrate Phaser state
2. **Periodic Save** → `POST /api/game_state/save` every 30s + on focus loss
3. **Buy Building** → `POST /api/building/buy` → animate placement
4. **Merge** → `POST /api/building/merge` → merge animation
5. **Buy Upgrade** → `POST /api/upgrade/buy` → visual feedback
6. **Offline Screen** → Show `offline_gained` from sync response

---

## Appendix: Running the Project

### Backend
```bash
cd backend
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
cp .env.example .env   # Configure DATABASE_URL, JWT_SECRET, etc.
alembic upgrade head
uvicorn app.main:app --reload
```

### Tests
```bash
cd backend
python -m pytest tests/ -v           # Full suite
python -m pytest tests/test_economy_advanced.py -v -s  # With simulation output
```

### Database
```bash
# Development (SQLite)
DATABASE_URL=sqlite:///./dev.db

# Production (PostgreSQL)
DATABASE_URL=postgresql://user:pass@localhost/merge_empire
```

---

*End of Documentation — Merge Empire Milestone 2 Complete*