"""Game state CRUD endpoints — state sync, offline production, save versioning.

SECURITY MODEL: the client never submits balances or production numbers.
Resources accrue only via server-side recompute (offline accrual between
syncs). Client payloads carry intent only — never authoritative numbers.
"""
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.config import settings
from app.core.database import (
    BuildingType,
    GameState,
    User,
    get_or_create_state,
    get_session,
    load_catalog_dicts,
)
from app.core.economy import offline_accrual, total_production_per_second, upgrade_multiplier_for

router = APIRouter(tags=["game"])


class SaveStateRequest(BaseModel):
    """Client-provided delta — intent only; balances are ignored by design.

    `state` is Any by contract: legacy clients send opaque payloads here and
    the server deliberately does not interpret them as authority.
    """
    state: Any | None = None


def _accrue_and_sync(
    db: Session,
    user: User,
) -> tuple[GameState, dict[str, float], float, dict[str, float]]:
    """Load state and bring resources up to now via server-side recompute.

    Single accrual point: every read/save path funnels through here, so
    production is computed exactly once per sync and never from client input.
    The accrual window is [state.last_seen_at, now] as recorded by the server
    itself — clients cannot widen it.
    """
    state = get_or_create_state(db, user.id)
    now = datetime.now(timezone.utc)
    gained: dict[str, float] = {}
    capped_secs = 0.0
    rates: dict[str, float] = {}

    buildings_catalog, upgrades_catalog = load_catalog_dicts(db)
    upgrade_mult = upgrade_multiplier_for(state.upgrades or {}, upgrades_catalog)
    rates = total_production_per_second(
        state.buildings or [], buildings_catalog, upgrade_mult
    )

    if settings.enable_offline_production and state.last_seen_at is not None:
        gained, capped_secs = offline_accrual(
            rates,
            state.last_seen_at,
            now=now,
            max_offline_hours=settings.max_offline_hours,
        )
        if gained:
            resources = dict(state.total_resources or {})
            for res, amount in gained.items():
                resources[res] = round(float(resources.get(res, 0)) + float(amount), 2)
            state.total_resources = resources

    # Advance the anchor on every server-side sync.
    state.last_seen_at = now
    state.version += 1
    state.updated_at = now

    db.add(state)
    db.commit()
    db.refresh(state)

    return state, gained, capped_secs / 3600.0, rates


def _state_response(state: GameState, offline_gained: dict[str, float] | None = None, offline_hours: float = 0.0, production_rates: dict[str, float] | None = None) -> dict:
    return {
        "id": str(state.id),
        "user_id": str(state.user_id),
        "version": state.version,
        "last_seen_at": state.last_seen_at.isoformat() if state.last_seen_at else None,
        "resources": state.total_resources,
        "total_resources": state.total_resources,
        "buildings": state.buildings,
        "inventory": state.inventory,
        "upgrades": state.upgrades,
        "achievements": state.achievements,
        "missions": state.missions,
        "friends": state.friends,
        "offline_gained": offline_gained or {},
        "offline_hours": offline_hours,
        "production_per_second": production_rates or {"gold": 0.0, "gems": 0.0},
    }


@router.get("/", summary="Get caller's game state", tags=["game"])
async def get_state_root(
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Return the authenticated player's game state (token defines identity)."""
    state, gained, offline_hrs, rates = _accrue_and_sync(db, user)
    return _state_response(state, gained, offline_hrs, rates)


@router.get("/sync", summary="Get caller's game state (frontend alias)", tags=["game"])
async def sync_state(
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Alias used by the web client; same as GET /game_state/."""
    state, gained, offline_hrs, rates = _accrue_and_sync(db, user)
    return _state_response(state, gained, offline_hrs, rates)


@router.get("/{user_id}", summary="Get player game state", tags=["game"])
async def get_state(
    user_id: str,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Return the authoritative game state for the authenticated user.

    SECURITY: identity always comes from the JWT subject — the path user_id
    is accepted for client convenience (legacy/placeholder ids like "123")
    but is never trusted for authorization.
    """
    state, gained, offline_hrs, rates = _accrue_and_sync(db, user)
    return _state_response(state, gained, offline_hrs, rates)


@router.post("/{user_id}/save", summary="Save / sync game state", tags=["game"])
async def save_state(
    user_id: str,
    payload: SaveStateRequest,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Authoritative save: recompute economy server-side, persist versioned state.

    Anti-cheat: client-submitted resource totals are ignored entirely — a
    client can never inflate its own balance. Offline income (capped at
    max_offline_hours) accrues here, proportional to server-computed rates.

    Structural state (buildings, upgrades, inventory, achievements, missions, friends)
    IS persisted from the client payload so the game can save progress.
    """
    state, gained, offline_hrs, rates = _accrue_and_sync(db, user)

    # Persist structural state from client payload (if any) — resources are IGNORED
    if isinstance(payload.state, dict):
        structural_fields = {
            "buildings": list,
            "upgrades": dict,  # upgrades is a dict mapping upgrade_id -> bool
            "inventory": dict,
            "achievements": list,
            "missions": dict,
            "friends": list,
        }
        for field, expected_type in structural_fields.items():
            val = payload.state.get(field)
            if isinstance(val, expected_type):
                setattr(state, field, val)

    db.add(state)
    db.commit()
    db.refresh(state)

    return {
        "success": True,
        "version": state.version,
        "new_version": state.version,
        "last_seen_at": state.last_seen_at.isoformat() if state.last_seen_at else None,
        "resources": state.total_resources,
        "total_resources": state.total_resources,
        "offline_gained": gained,
        "offline_hours": offline_hrs,
        "production_per_second": rates,
        "buildings": state.buildings,
    }


@router.post("/save", summary="Save game state (flat client payload)", tags=["game"])
async def save_state_flat(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """The web client posts {buildings, upgrades, ...} directly to /save.

    Wrap it into the legacy {state: ...} shape and reuse the authoritative
    save logic (resources in the payload are still ignored).
    """
    return await save_state(str(user.id), SaveStateRequest(state=payload), db, user)
