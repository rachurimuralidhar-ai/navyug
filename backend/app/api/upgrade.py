"""Upgrade endpoints: purchase, apply, view."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.database import (
    GameState,
    UpgradeType,
    User,
    ensure_catalog_rows,
    get_or_create_state,
    get_session,
)

router = APIRouter(tags=["upgrade"])


class BuyUpgradeRequest(BaseModel):
    upgrade_id: int = Field(ge=1)
    user_id: str | None = None  # ignored — identity comes from the token


@router.get("/catalog", summary="Get upgrade catalog", tags=["upgrade"])
async def get_upgrade_catalog(
    db: Session = Depends(get_session),
):
    """Return all available upgrades with their properties."""
    ensure_catalog_rows(db)
    stmt = select(UpgradeType)
    result = db.execute(stmt)
    upgrades = result.scalars().all()

    return {
        "upgrades": [
            {
                "id": str(ut.id),
                "name": ut.name,
                "description": ut.description or "",
                "cost": ut.cost,
                "effect_type": ut.effect_type,
                "effect_value": ut.effect_value,
                "applies_to_building_types": ut.applies_to_building_types,
            }
            for ut in upgrades
        ]
    }


@router.post("/buy", summary="Buy an upgrade", tags=["upgrade"])
async def buy_upgrade(
    payload: BuyUpgradeRequest,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Purchase a one-time upgrade. Server validates affordability and ownership."""
    ensure_catalog_rows(db)
    state = get_or_create_state(db, user.id)

    ut = db.execute(
        select(UpgradeType).where(UpgradeType.id == payload.upgrade_id)
    ).scalar_one_or_none()

    if ut is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upgrade type {payload.upgrade_id} not found",
        )

    existing_upgrades = dict(state.upgrades or {})
    if str(payload.upgrade_id) in existing_upgrades:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Upgrade {payload.upgrade_id} already owned",
        )

    resources = dict(state.total_resources or {})
    gold = float(resources.get("gold", 0))

    if gold < ut.cost:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient gold. Need {ut.cost}, have {gold}",
        )

    resources["gold"] = gold - ut.cost
    state.total_resources = resources

    existing_upgrades[str(payload.upgrade_id)] = True
    state.upgrades = existing_upgrades
    state.updated_at = datetime.now(timezone.utc)

    db.add(state)
    db.commit()
    db.refresh(state)

    return {
        "success": True,
        "upgrade_id": payload.upgrade_id,
        "upgrade_name": ut.name,
        "cost_deducted": ut.cost,
        "remaining_gold": resources["gold"],
        "effect_applied": ut.effect_type,
        "effect_value": ut.effect_value,
    }
