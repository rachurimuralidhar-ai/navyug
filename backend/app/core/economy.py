"""Pure economy math — the single source of truth for production, costs, merges.

No DB, no FastAPI here. Routers and tests both call these functions so the
server and its verification share one implementation (master rule: server is
authoritative, client never submits balances or production numbers).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone


# ============================================================
# Production
# ============================================================

def building_production_per_second(
    base_production: float,
    production_multiplier: float,
    level: int,
    upgrade_multiplier: float = 1.0,
) -> float:
    """Level N produces base_production * production_multiplier^(N-1), scaled by upgrades."""
    if level < 1:
        return 0.0
    return float(base_production) * (float(production_multiplier) ** (level - 1)) * upgrade_multiplier


def total_production_per_second(
    buildings: list[dict],
    catalog: dict[str, dict],
    upgrade_multiplier: float = 1.0,
) -> dict[str, float]:
    """Sum per-second production per resource across all owned buildings.

    catalog: {type_name: {base_production, production_multiplier, produces_resource}}
    """
    rates: dict[str, float] = {}
    for b in buildings or []:
        btype = catalog.get(b.get("type"))
        if btype is None:
            continue  # unknown type — skip (server never trusts client types)
        level = int(b.get("level", 1))
        rate = building_production_per_second(
            btype.get("base_production", 0),
            btype.get("production_multiplier", 1.0),
            level,
            upgrade_multiplier,
        )
        resource = btype.get("produces_resource", "gold")
        rates[resource] = rates.get(resource, 0.0) + rate
    return rates


# ============================================================
# Offline accrual
# ============================================================

def offline_accrual(
    rates: dict[str, float],
    last_seen_at: datetime,
    now: datetime | None = None,
    max_offline_hours: int = 48,
) -> tuple[dict[str, float], float]:
    """Compute offline income from last_seen_at → now, capped at max_offline_hours.

    Returns (gained, capped_elapsed_seconds). `now` is injectable for tests.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    # Normalize both sides to aware UTC; naive datetimes are treated as UTC.
    if last_seen_at.tzinfo is None:
        last_seen_at = last_seen_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    elapsed = (now - last_seen_at).total_seconds()
    if elapsed <= 0:
        return {}, 0.0

    capped = min(elapsed, max_offline_hours * 3600.0)
    gained = {res: rate * capped for res, rate in rates.items() if rate > 0}
    return gained, capped


# ============================================================
# Costs
# ============================================================

def building_cost(
    base_cost: float,
    cost_multiplier: float,
    owned_count: int,
    cost_reduction: float = 1.0,
) -> int:
    """Level-1 purchase cost for the (owned_count + 1)-th building of a type."""
    if owned_count < 0:
        owned_count = 0
    raw = float(base_cost) * (float(cost_multiplier) ** owned_count)
    return max(0, int(math.floor(raw * cost_reduction)))


# ============================================================
# Merge rules
# ============================================================

def can_merge(a: dict, b: dict, max_level: int = 20) -> tuple[bool, str]:
    """Validate a merge pair. Returns (ok, reason).

    Same type + same level + not self + below cap — per gameplay-rules.md.
    """
    if a is None or b is None:
        return False, "Both buildings must exist"
    if a.get("id") == b.get("id"):
        return False, "Cannot merge a building with itself"
    if a.get("type") != b.get("type"):
        return False, "Buildings must be of the same type to merge"
    if a.get("level") != b.get("level"):
        return False, "Buildings must be of the same level to merge"
    if int(a.get("level", 1)) >= max_level:
        return False, "Cannot merge: maximum building level reached"
    return True, ""


def apply_merge(buildings: list[dict], target_id: str, source_id: str, max_level: int = 20) -> tuple[list[dict], dict | None]:
    """Return (new_buildings_list, merged_building) — unchanged input on invalid merge.

    Idempotency: merging the same pair twice fails the second time because the
    source building no longer exists after the first merge.
    """
    by_id = {b.get("id"): b for b in buildings or []}
    a = by_id.get(target_id)
    b = by_id.get(source_id)
    ok, _reason = can_merge(a, b, max_level)
    if not ok:
        return buildings, None

    merged = {
        "id": f"b_{a['type']}_{a['level'] + 1}_{target_id[:8]}",
        "type": a["type"],
        "level": a["level"] + 1,
        "merged_from": [target_id, source_id],
        "merged_at": datetime.now(timezone.utc).isoformat(),
    }
    new_list = [
        dict(b_) for b_ in buildings if b_.get("id") not in (target_id, source_id)
    ] + [merged]
    return new_list, merged


# ============================================================
# Upgrade effects
# ============================================================

def upgrade_multiplier_for(
    owned_upgrade_ids: list[str] | dict,
    upgrades_catalog: dict[int | str, dict],
) -> float:
    """Multiply owned upgrades' effect values (production-type only).

    upgrades_catalog: {id: {effect_type, effect_value}}
    """
    owned = list(owned_upgrade_ids.keys()) if isinstance(owned_upgrade_ids, dict) else list(owned_upgrade_ids or [])
    mult = 1.0
    for uid in owned:
        ut = upgrades_catalog.get(uid) or upgrades_catalog.get(str(uid)) or upgrades_catalog.get(int(uid) if str(uid).isdigit() else uid)  # tolerate key-type drift
        if ut is None:
            continue
        if ut.get("effect_type") == "production_multiplier":
            mult *= float(ut.get("effect_value", 1.0))
    return mult
