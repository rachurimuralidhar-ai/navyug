# Gameplay Rules — Merge Empire

## Core Concept

Merge Empire combines:
1. **Idle Tycoon** — Buildings produce resources over time (offline-aware).
2. **Merge** — Two identical buildings merge into a higher-level one.
3. **Multiplayer** — Friends share progress; leaderboard ranks by server-computed score.

## Resources

- **Gold**: primary currency; used to buy buildings, upgrades, and in some merge recipes.
- **Wood**, **Stone**, **Iron**: secondary resources for advanced buildings/upgrades.
- **Gems**: premium currency; used for premium upgrades and achievements.

## Buildings

Buildings have types (Miner, Factory, Bank, Warehouse, etc.) with:

- `base_production` — resource production at level 1 (per second while the building exists).
- `base_cost` — initial purchase cost.
- `cost_multiplier` — each level N costs `base_cost * cost_multiplier^(N-1)`.
- `production_multiplier` — each level N produces `base_production * production_multiplier^(N-1)`.
- `max_level` — building cannot exceed this level.

### Merge Rule

Two (or more) buildings of the **same type** and the **same current level** merge into **one building of that type with level = current level + 1**.

- Merges require at least 2 buildings; a single building does not merge with itself.
- Merged result replaces the two with the higher level.
- Merged level increments only by 1 (e.g. two level-1 Miners → one level-2 Miner).
- Merge can be triggered automatically (auto-merge when two of same type+level exist) or manually via UI.
- Merge count is tracked (total merges performed) for missions and achievements.

### Upgrades

Upgrades are one-time purchases that modify building behavior. Categories:

- Production multipliers (e.g., +20% production).
- Cost reduction (e.g., building cost × 0.9).
- Merge speed / auto-merge toggles.
- Quality-of-life (e.g., instant offline income claim, offline cap increase).

Upgrades affect all owned buildings of the specified type(s) and stack multiplicatively.

### Inventory

Items are produced by achievements, missions, or special buildings (e.g., "Rare Gem", "Boost Token"). Consumable items (boosts) modify income temporarily. Items are tracked in the player's inventory.

## Offline Production

- When a player returns, the server computes production from `last_seen_at` to `now`.
- Cap: `MAX_OFFLINE_HOURS` (default 48h). Production accrues proportionally; capped elapsed time is used.
- Offline income is granted to the player's resource totals and marked as `offline_granted: true`.
- Anti-cheat: no client-submitted production; server computes.
- If the player was seen recently (heartbeat), no offline income.

## Missions (Daily & Weekly)

Two mission cycles:

- **Daily** — resets every calendar day (00:00 UTC). Typically 3 missions: e.g., "Merge 5 pairs", "Buy 3 buildings", "Earn 500 gold".
- **Weekly** — resets Monday 00:00 UTC. Typically 5 missions: e.g., "Reach total level 10", "Own 10 buildings of one type".

Progress is computed server-side from authoritative game state. Completed missions grant gold/items. Each cycle offers a rotating set; progress persists until cycle reset.

## Achievements

Achievements are one-time, server-verified conditions:

- `total_gold` ≥ N
- `total_time` ≥ N (cumulative play time)
- `buildings_owned` ≥ N (total buildings ever owned)
- `level_reached` ≥ N (max building level reached)

Reward: gold + optional item. Claimed automatically on detection (or by visiting Achievements panel).

## Friends & Multiplayer

- Send friend request by username or user ID.
- Friend status: pending → accepted/rejected.
- Friends see each other's online status and leaderboard positions.
- Multiplayer (planned): cooperative/shared buildings, chat, co-op missions. Presence via WebSocket with heartbeat; stale connections are dropped after timeout.

## Leaderboard

Ranking key (server-computed, never client-supplied):

1. Total lifetime earnings (gold + items), then total production time, then building count.

Rank updates after every sync. Ties broken by `created_at` (earlier wins).

## Anti-Cheat Rules (Security)

- Client never submits balances, scores, produced amounts, or claim counts.
- All numbers (gold, resources, production) are recomputed server-side.
- Offline production is time-derived, capped, and validated.
- Actions are validated server-side (e.g., cannot merge buildings you don't own; cannot buy unaffordable).
- Leaderboard scores are computed from authoritative state.
- Idempotency: repeated merge actions with the same intent are deduplicated (merge by pair of building IDs).

## Input Validation Rules (server-side)

- Building IDs must exist and belong to the requesting player.
- Merge: both IDs must belong to player, must be same type and same level; result level = max + 1; no self-merge.
- Buy: type must be a known building; cost must be affordable (gold + required resources).
- Upgrade: upgrade must exist, must not be already owned, must be affordable.
- All numeric inputs are integers with bounds (reject NaN, negative, out-of-range).

## UI / Input Support

- Mouse: click to select, drag to move, click two buildings to merge.
- Touch: tap to select; long-press or button to merge; swipe to navigate panels.
- Keyboard: 1-9 select building slots; M merge selected pair; U upgrade selected; F fullscreen; A audio toggle; Esc close modal.

## Responsive

- Desktop: Phaser canvas + side panels.
- Mobile: Phaser canvas scales; side panels become bottom sheets; touch controls shown.
- No horizontal scrolling (body overflow-x hidden; responsive media queries).