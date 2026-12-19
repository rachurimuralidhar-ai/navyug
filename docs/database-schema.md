# Database Schema — Merge Empire

## Core Tables (PostgreSQL)

### `users`
| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | User identifier |
| `email` | VARCHAR(255) | Unique email (used for login) |
| `hashed_password` | TEXT | Argon2/bcrypt hash |
| `username` | VARCHAR(50) | Unique display name |
| `avatar_url` | TEXT | Optional avatar image URL |
| `created_at` | TIMESTAMP | Account creation time |
| `updated_at` | TIMESTAMP | Last profile update |
| `is_active` | BOOLEAN | Account status |

### `sessions`
| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Session identifier |
| `user_id` | UUID (FK → users.id) | Owner |
| `refresh_token` | TEXT | Stored hashed (optional) |
| `expires_at` | TIMESTAMP | Session expiration |
| `created_at` | TIMESTAMP | Session start |
| `ip_address` | INET | IP at login |
| `user_agent` | TEXT | Browser/device info |

### `game_states`
| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Game state identifier |
| `user_id` | UUID (FK → users.id) | Owner |
| `last_seen_at` | TIMESTAMP | When client last synced |
| `version` | INTEGER | Save version (for migration) |
| `total_resources` | JSONB | e.g. `{"gold": 1000, "wood": 500, "gems": 25}` |
| `buildings` | JSONB | Array of building objects (see below) |
| `inventory` | JSONB | Item counts |
| `upgrades` | JSONB | Upgrade flags |
| `achievements` | JSONB | Achievement IDs |
| `missions` | JSONB | Active/Completed mission IDs |
| `friends` | JSONB | Friend IDs |
| `created_at` | TIMESTAMP | When game state created |
| `updated_at` | TIMESTAMP | When state last updated |

#### `game_states` JSONB structure:
- `buildings`: array of objects with `{ id: UUID, type: VARCHAR, level: INTEGER, owned: BOOLEAN, bought_at: TIMESTAMP }`
- `inventory`: object mapping `item_id: INTEGER` → `count: INTEGER`
- `upgrades`: object mapping `upgrade_id: INTEGER` → `owned: BOOLEAN`
- `achievements`: array of integers (achievement IDs)
- `missions`: object `{ mission_id: { status: 'active'|'completed', progress: { current: INTEGER, total: INTEGER } } }`
- `friends`: array of UUIDs

### `buildings`
| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Building identifier |
| `type` | VARCHAR | Unique building type name (e.g. 'miner', 'factory', 'bank') |
| `base_production` | INTEGER | Gold per second at level 1 |
| `base_cost` | INTEGER | Base purchase cost |
| `cost_multiplier` | FLOAT | Cost scaling factor (1.15 = 15% increase per level) |
| `production_multiplier` | FLOAT | Production scaling factor (1.20 = 20% increase per level) |
| `max_level` | INTEGER | Maximum building level |
| `created_at` | TIMESTAMP | When building template was created |

### `upgrades`
| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Upgrade identifier |
| `name` | VARCHAR | Unique name (e.g. 'Double Tap', 'Auto Merge') |
| `description` | TEXT | Human-readable description |
| `cost` | INTEGER | One-time purchase cost (in gold) |
| `effect_type` | VARCHAR | e.g. 'production_multiplier', 'instant_gold', 'merge_speed' |
| `effect_value` | FLOAT | Magnitude of effect |
| `applies_to_building_types` | TEXT[] | Which building types this affects |
| `created_at` | TIMESTAMP | When upgrade was added |

### `achievements`
| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Achievement identifier |
| `name` | VARCHAR | Unique name |
| `description` | TEXT | Description |
| `requirement_type` | VARCHAR | e.g. 'total_gold', 'total_time', 'buildings_owned', 'level_reached' |
| `requirement_value` | INTEGER | Threshold value |
| `reward_gold` | INTEGER | Gold reward on completion |
| `reward_item_id` | INTEGER | Item ID reward |
| `is_active` | BOOLEAN | Whether available |
| `created_at` | TIMESTAMP | When created |

### `missions`
| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Mission identifier |
| `name` | VARCHAR | Unique mission name |
| `description` | TEXT | Description |
| `reward_gold` | INTEGER | Gold reward |
| `reward_item_id` | INTEGER | Item reward |
| `requirement_type` | VARCHAR | e.g. 'merge_count', 'buildings_bought', 'time_played' |
| `requirement_value` | INTEGER | Threshold |
| `is_active` | BOOLEAN | Whether available |
| `created_at` | TIMESTAMP | When created |
| `expires_at` | TIMESTAMP | Optional expiry |

### `friends`
| Column | Type | Description |
|--------|------|-------------|
| `user_id` | UUID (FK → users.id) | Owner |
| `friend_id` | UUID (FK → users.id) | Friend |
| `status` | VARCHAR | 'pending', 'accepted', 'rejected' |
| `requested_at` | TIMESTAMP | When request sent |
| `accepted_at` | TIMESTAMP | When accepted |

## Indexes & Constraints

- `users.email` UNIQUE
- `users.username` UNIQUE
- `sessions.user_id` FK → users.id
- `game_states.user_id` FK → users.id
- `game_states.last_seen_at` → indexed for offline calc
- `buildings.type` → index for queries
- `upgrades.applies_to_building_types` → GIN index for array queries
- `achievements.requirement_type` → index for progress tracking
- `missions.requirement_type` → index for progress tracking

## Versioned Save Data

- All save data stored in `game_states` JSONB with `version` field.
- When loading older version, migration scripts in `alembic/` convert to current version.
- Migration is atomic: load → apply migrations → save new version.

## API Data Transfer (Pydantic Schemas)

All responses and requests use Pydantic models in `backend/app/schemas/`. Examples:

- `SaveRequest`: { version: int, game_state: GameStateSchema }
- `SaveResponse`: { success: bool, new_version: int, delta: GameDeltaSchema }
- `UpgradeRequest`: { upgrade_id: UUID }
- `MergeRequest`: { building_a_id: UUID, building_b_id: UUID }
- `OfflineIncomeRequest`: { last_seen_at: TIMESTAMP }

## Security Considerations

- All database access via SQLAlchemy (parameterised queries) → SQL injection prevention.
- Pydantic models validate input/output → type safety.
- JWT authentication with short-lived access tokens.
- Rate limiting at API gateway level (FastAPI + middleware).
- HTTPS enforced (Caddy/Nginx reverse proxy).
- Secrets in environment variables, never in code or config files.

## Backup & Recovery

- Daily PostgreSQL base backup + WAL archiving.
- Point-in-time recovery enabled.
- Application state (game_state) is fully reconstructable from DB + assets.