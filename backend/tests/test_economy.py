"""Tests for the server-authoritative economy engine (M3 core).

These test app.core.economy directly (pure math) plus end-to-end anti-cheat
properties through the API.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.core.economy import (
    apply_merge,
    building_cost,
    building_production_per_second,
    can_merge,
    offline_accrual,
    total_production_per_second,
    upgrade_multiplier_for,
)


# ============================================================
# Production math
# ============================================================

CATALOG = {
    "gold_mine": {
        "base_production": 1,
        "production_multiplier": 1.2,
        "produces_resource": "gold",
    },
    "lumber_camp": {
        "base_production": 2,
        "production_multiplier": 1.5,
        "produces_resource": "wood",
    },
}


def test_production_level_1_is_base():
    assert building_production_per_second(1, 1.2, 1) == 1.0


def test_production_scales_by_level():
    # level 3: 1 * 1.2^2 = 1.44
    assert building_production_per_second(1, 1.2, 3) == pytest.approx(1.44)


def test_production_zero_below_level_1():
    assert building_production_per_second(1, 1.2, 0) == 0.0


def test_total_production_groups_by_resource():
    buildings = [
        {"type": "gold_mine", "level": 1},
        {"type": "gold_mine", "level": 2},
        {"type": "lumber_camp", "level": 1},
    ]
    rates = total_production_per_second(buildings, CATALOG)
    assert rates["gold"] == pytest.approx(1.0 + 1.2)
    assert rates["wood"] == pytest.approx(2.0)


def test_total_production_skips_unknown_types():
    buildings = [{"type": "nonexistent", "level": 5}, {"type": "gold_mine", "level": 1}]
    rates = total_production_per_second(buildings, CATALOG)
    assert rates == {"gold": pytest.approx(1.0)}


def test_upgrade_multiplier_stacks_multiplicatively():
    catalog = {1: {"effect_type": "production_multiplier", "effect_value": 1.2}}
    # two copies of the same upgrade shouldn't be possible, but math stacks
    assert upgrade_multiplier_for({"1": True, "2": True}, {**catalog, 2: catalog[1]}) == pytest.approx(1.44)


def test_upgrade_multiplier_ignores_non_production_effects():
    catalog = {7: {"effect_type": "cost_reduction", "effect_value": 0.9}}
    assert upgrade_multiplier_for({"7": True}, catalog) == 1.0


# ============================================================
# Offline accrual
# ============================================================

def test_offline_accrual_proportional():
    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    last_seen = now - timedelta(hours=2)
    gained, elapsed = offline_accrual({"gold": 10.0}, last_seen, now=now)
    assert gained["gold"] == pytest.approx(10.0 * 7200)
    assert elapsed == pytest.approx(7200.0)


def test_offline_accrual_capped_at_max_hours():
    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    last_seen = now - timedelta(hours=100)
    gained, elapsed = offline_accrual({"gold": 10.0}, last_seen, now=now, max_offline_hours=48)
    # capped at 48h = 172800s
    assert gained["gold"] == pytest.approx(10.0 * 172800)
    assert elapsed == pytest.approx(172800.0)


def test_offline_accrual_zero_if_seen_now():
    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    gained, elapsed = offline_accrual({"gold": 10.0}, now, now=now)
    assert gained == {}
    assert elapsed == 0.0


def test_offline_accrual_future_last_seen_clamped():
    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    last_seen = now + timedelta(hours=5)  # clock-skewed client
    gained, elapsed = offline_accrual({"gold": 10.0}, last_seen, now=now)
    assert gained == {}
    assert elapsed == 0.0


def test_offline_accrual_naive_datetimes_treated_as_utc():
    now = datetime(2026, 12, 19, 12, 0, 0)  # naive
    last_seen = now - timedelta(hours=1)
    gained, elapsed = offline_accrual({"gold": 1.0}, last_seen, now=now)
    assert gained["gold"] == pytest.approx(3600.0)


# ============================================================
# Costs
# ============================================================

def test_building_cost_first_purchase_is_base():
    assert building_cost(50, 1.15, 0) == 50


def test_building_cost_grows_by_multiplier():
    # 3rd building: 50 * 1.15^2 = 66.125 → floor 66
    assert building_cost(50, 1.15, 2) == 66


def test_building_cost_applies_reduction():
    assert building_cost(100, 1.0, 0, cost_reduction=0.9) == 90


# ============================================================
# Merge rules
# ============================================================

def _b(id_, type_, level):
    return {"id": id_, "type": type_, "level": level}


def test_can_merge_same_type_level():
    ok, _ = can_merge(_b("a", "mine", 2), _b("b", "mine", 2))
    assert ok


def test_cannot_merge_self():
    ok, reason = can_merge(_b("a", "mine", 2), _b("a", "mine", 2))
    assert not ok
    assert "itself" in reason


def test_cannot_merge_different_types():
    ok, reason = can_merge(_b("a", "mine", 2), _b("b", "farm", 2))
    assert not ok
    assert "same type" in reason


def test_cannot_merge_different_levels():
    ok, reason = can_merge(_b("a", "mine", 2), _b("b", "mine", 3))
    assert not ok
    assert "same level" in reason


def test_cannot_merge_at_max_level():
    ok, reason = can_merge(_b("a", "mine", 20), _b("b", "mine", 20), max_level=20)
    assert not ok
    assert "maximum" in reason


def test_apply_merge_removes_two_adds_one_higher():
    buildings = [_b("a", "mine", 1), _b("b", "mine", 1), _b("c", "farm", 1)]
    new_list, merged = apply_merge(buildings, "a", "b")
    ids = [b["id"] for b in new_list]
    assert "a" not in ids and "b" not in ids
    assert merged is not None
    assert merged["level"] == 2
    assert merged["type"] == "mine"
    assert len(new_list) == 2  # c + merged


def test_apply_merge_invalid_returns_unchanged():
    buildings = [_b("a", "mine", 1), _b("b", "farm", 1)]
    new_list, merged = apply_merge(buildings, "a", "b")
    assert merged is None
    assert new_list == buildings


def test_apply_merge_idempotent_on_same_pair():
    # After merging a+b, the pair no longer exists — repeating must fail.
    buildings = [_b("a", "mine", 1), _b("b", "mine", 1)]
    new_list, merged = apply_merge(buildings, "a", "b")
    assert merged is not None
    new_list2, merged2 = apply_merge(new_list, "a", "b")
    assert merged2 is None
    assert new_list2 == new_list


# ============================================================
# End-to-end anti-cheat (through the API)
# ============================================================

def test_api_client_cannot_inflate_balance(client, auth_headers):
    """THE core anti-cheat property: posting a huge total_resources is ignored."""
    r = client.post(
        "/api/game_state/123/save",
        json={"state": {"total_resources": {"gold": 999999999}}},
        headers=auth_headers,
    )
    assert r.status_code == 200
    gold = r.json()["resources"].get("gold", 0)
    assert gold < 1000, f"server accepted client-submitted balance: {gold}"


def test_api_offline_production_accrues(client, auth_headers, db_session):
    """Buying a building then syncing later must yield server-computed income."""
    from app.core.database import GameState
    from datetime import datetime, timezone as tz

    # Buy a gold mine (starter gold = 100, mine costs 50)
    r = client.post("/api/building/buy", json={"building_type": "gold_mine"}, headers=auth_headers)
    assert r.status_code == 200, r.text

    # Simulate the player being away: rewind last_seen_at 1 hour.
    state = db_session.query(GameState).first()
    state.last_seen_at = datetime.now(tz.utc) - timedelta(hours=1)
    db_session.commit()

    # Sync — server should accrue ~1h of production (rate 1/s at level 1 → 3600)
    r = client.post("/api/game_state/123/save", json={}, headers=auth_headers)
    assert r.status_code == 200
    gained = r.json()["offline_gained"]
    assert gained.get("gold", 0) == pytest.approx(3600.0, rel=0.05)
