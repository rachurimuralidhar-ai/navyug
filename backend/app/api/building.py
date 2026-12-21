"""Building endpoints: buy, merge, view."""
import uuid as uuid_mod
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.database import (
    BuildingType,
    GameState,
    User,
    ensure_catalog_rows,
    get_or_create_state,
    get_session,
)

router = APIRouter(tags=["building"])


@router.get("/catalog", summary="Get building catalog", tags=["building"])
async def get_building_catalog(
    db: Session = Depends(get_session),
):
    """Return all available building types with their properties."""
    ensure_catalog_rows(db)
    stmt = select(BuildingType)
    result = db.execute(stmt)
    buildings = result.scalars().all()

    return {
        "buildings": [
            {
                "id": bt.name,
                "name": bt.name.replace("_", " ").title(),
                "description": f"Produces {bt.base_production} gold/second",
                "base_cost": bt.base_cost,
                "base_production": bt.base_production,
                "production_multiplier": bt.production_multiplier,
                "produces_resource": bt.produces_resource,
                "cost_multiplier": bt.cost_multiplier,
                "max_level": bt.max_level,
            }
            for bt in buildings
        ]
    }


class BuyBuildingRequest(BaseModel):
    building_type: str = Field(min_length=1, max_length=50)


class MergeBuildingRequest(BaseModel):
    # Accept int|str — legacy clients send numeric ids.
    target_id: int | str
    source_id: int | str | None = None

    def resolved_target(self) -> str:
        return str(self.target_id)

    def resolved_source(self) -> str | None:
        return str(self.source_id) if self.source_id is not None else None


@router.post("/buy", summary="Buy a building", tags=["building"])
async def buy_building(
    payload: BuyBuildingRequest,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Purchase a new building of the given type. Server validates affordability."""
    ensure_catalog_rows(db)
    state = get_or_create_state(db, user.id)

    bt = db.execute(
        select(BuildingType).where(BuildingType.name == payload.building_type)
    ).scalar_one_or_none()

    if bt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Building type '{payload.building_type}' not found",
        )

    # Compute cost at current owned count (server-authoritative pricing).
    buildings = state.buildings or []
    owned_count = sum(1 for b in buildings if b.get("type") == payload.building_type)
    cost = int(bt.base_cost * (bt.cost_multiplier ** owned_count))

    resources = dict(state.total_resources or {})
    gold = float(resources.get("gold", 0))

    if gold < cost:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient gold. Need {cost}, have {gold}",
        )

    resources["gold"] = gold - cost
    state.total_resources = resources

    new_building = {
        "id": str(uuid_mod.uuid4()),
        "type": payload.building_type,
        "level": 1,
        "bought_at": datetime.now(timezone.utc).isoformat(),
    }
    state.buildings = buildings + [new_building]
    state.updated_at = datetime.now(timezone.utc)

    db.add(state)
    db.commit()
    db.refresh(state)

    return {
        "success": True,
        "building": new_building,
        "cost_deducted": cost,
        "remaining_gold": resources["gold"],
    }


@router.post("/merge", summary="Merge two buildings", tags=["building"])
async def merge_building(
    payload: MergeBuildingRequest,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Merge two buildings of same type and same level into one level+1 building."""
    state = get_or_create_state(db, user.id)

    buildings = list(state.buildings or [])
    by_id = {b.get("id"): b for b in buildings}

    target_id = payload.resolved_target()
    source_id = payload.resolved_source()

    if target_id not in by_id:
        # Unknown or stale building id — treat as an invalid merge request.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Building {target_id} not found",
        )
    if source_id is not None and source_id not in by_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Building {source_id} not found",
        )

    target = by_id[target_id]
    source = by_id[source_id] if source_id is not None else None

    if source is None:
        # Auto-pick a merge partner: same type, same level, different id.
        source = next(
            (
                b for b in buildings
                if b.get("id") != target_id
                and b.get("type") == target.get("type")
                and b.get("level") == target.get("level")
            ),
            None,
        )
        if source is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No mergeable partner building found",
            )

    if target.get("type") != source.get("type"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Buildings must be of the same type to merge",
        )

    if target.get("level") != source.get("level"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Buildings must be of the same level to merge",
        )

    max_level = 20
    if target.get("level", 1) >= max_level:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot merge: maximum building level reached",
        )

    new_level = target["level"] + 1

    merged_building = {
        "id": str(uuid_mod.uuid4()),
        "type": target["type"],
        "level": new_level,
        "merged_at": datetime.now(timezone.utc).isoformat(),
    }

    state.buildings = (
        [b for b in buildings if b.get("id") not in (target["id"], source["id"])]
        + [merged_building]
    )
    state.updated_at = datetime.now(timezone.utc)

    db.add(state)
    db.commit()
    db.refresh(state)

    return {
        "success": True,
        "merged_building": merged_building,
        "new_level": new_level,
    }
