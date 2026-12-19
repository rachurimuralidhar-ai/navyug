# API Reference — Merge Empire

All API endpoints are documented here as the project evolves. Base URL: `https://api.merge-empire.example.com` (or `http://localhost:8000` for local).

**Authentication**: For endpoints marked 🔒, send `Authorization: Bearer <access_token>`. Access tokens expire (15 min default).

**Common error format**:
```json
{
  "detail": "error description",
  "error": "error_code",
  "correlation_id": "abc-123"
}
```

---

## Health & Monitoring

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health` | No | Service health check. Returns `{"status": "ok", ...}` |
| GET | `/api/docs` | No | Swagger UI |
| GET | `/api/redoc` | No | ReDoc |

## Auth 🔒

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/register` | No | Register with email, password (min 6), username. Returns access token + user |
| POST | `/auth/login` | No | Login with email+password. Returns access token + user |
| POST | `/auth/refresh` | No | Refresh access token using refresh token cookie |
| POST | `/auth/logout` | 🔒 | Invalidate session |

## Game State 🔒

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/game/state/{user_id}` | Own user id | Get authoritative game state (resources, buildings, upgrades, inventory, missions, achievements) |
| POST | `/game/state/{user_id}/save` | Own user id | Sync save: server recomputes from `last_seen_at`; versioned save data. Client never submits authoritative balances — only intent/deltas. |
| GET | `/game/state/{user_id}` | 🔒 | Requires auth token; returns own state. |

## Buildings 🔒

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/building/buy` | 🔒 | Buy a building of `building_type_name`. Server validates affordability via cost curve. Body/query: `building_type_name` |
| POST | `/building/merge` | 🔒 | Merge `building_a_id` + `building_b_id`. Server validates same type, same level, both owned; result is level+1. Idempotent by pair of IDs. |

## Upgrades 🔒

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/upgrade/buy` | 🔒 | Buy upgrade `upgrade_id`. Server validates not owned, affordable. |
| GET | `/upgrade/catalog` | No | List available upgrades |

## Achievements 🔒

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/achievement/catalog` | No | List all achievements |
| GET | `/achievement/my` | 🔒 | My achievements + progress |
| POST | `/achievement/claim/{achievement_id}` | 🔒 | Claim reward for an achieved achievement (server-verified) |

## Missions 🔒

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/mission/catalog` | No | List all missions (daily + weekly) |
| GET | `/mission/my` | 🔒 | My missions with progress |
| POST | `/mission/complete/{mission_id}` | 🔒 | Mark mission complete, grant reward (server-side verification) |

## Friends 🔒

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/friend/list` | 🔒 | Friend list + pending requests |
| POST | `/friend/request` | 🔒 | Send friend request by username |
| POST | `/friend/accept/{friend_id}` | 🔒 | Accept friend request |

## Leaderboard

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/leaderboard/global` | No | Global leaderboard (top N by total gold) |
| GET | `/leaderboard/friends/{user_id}` | Own user id | Friends' positions |

## WebSocket

| Path | Description |
|------|-------------|
| `wss://api.../ws?token=<jwt>` | Connect. Server broadcasts presence, friend activity, leaderboard deltas. Client sends `{type: 'ping'}`. Reconnect with exponential backoff. |

---

## Detailed Gameplay Rules (summary)

- Buildings: two (or more) same type + same level → merge into one building of level+1.
- Costs: `base_cost * cost_multiplier^(N-1)` where N = number of owned buildings of that type.
- Production: per second = base_production * production_multiplier^(level-1).
- Offline production: capped at `MAX_OFFLINE_HOURS` (default 48h), computed from `last_seen_at`.
- Leaderboard score: server-computed from authoritative state (total gold/resources earned + lifetime production time).
- Client never submits balances, scores, or produced amounts.

---

## Security Notes

- SQL injection prevented via parameterised queries (SQLAlchemy ORM).
- All inputs validated via Pydantic models / explicit checks.
- Rate limiting on auth routes.
- Passwords hashed (Argon2); JWT signed with `SECRET_KEY`.
- HTTPS enforced in production.