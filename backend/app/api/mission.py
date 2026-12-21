"""Mission endpoints: catalog, progress, complete (auth-protected)."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.auth import get_current_user
from app.core.database import (
    GameState,
    MissionType,
    User,
    get_or_create_state,
    get_session,
    ensure_catalog_rows,
)
from app.core.logging import configure_logging
from datetime import datetime, timezone

router = APIRouter(tags=["mission"])


@router.get("/catalog", summary="Get mission catalog")
async def get_catalog(db: Session = Depends(get_session)):
    """Return all available missions (daily + weekly)."""
    ensure_catalog_rows(db)
    stmt = select(MissionType).where(MissionType.is_active == True)
    result = db.execute(stmt)
    missions = result.scalars().all()

    return {
        "missions": [
            {
                "id": str(m.id),
                "name": m.name,
                "description": m.description,
                "reward_gold": m.reward_gold,
                "reward_item_id": m.reward_item_id,
                "requirement_type": m.requirement_type,
                "requirement_value": m.requirement_value,
            }
            for m in missions
        ]
    }


@router.get("/my", summary="Get my missions")
async def get_my_missions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_session),
):
    """Return user's active/completed missions and progress."""
    ensure_catalog_rows(db)
    state = get_or_create_state(db, user.id)

    # Parse missions progress from game state JSON
    missions_data = state.missions or {}
    result_list = []
    for mid, mdata in missions_data.items():
        if isinstance(mdata, dict):
            result_list.append({
                "id": mid,
                "status": mdata.get("status", "active"),
                "progress": mdata.get("progress", {"current": 0, "total": 1}),
            })
        else:
            result_list.append({"id": mid, "status": "active", "progress": {"current": 0, "total": 1}})

    return {"missions": result_list}


@router.post("/complete/{mission_id}", summary="Complete a mission")
async def complete_mission(
    mission_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_session),
):
    """Mark a mission as completed and grant its reward once.

    Server-authoritative: the caller must be authenticated, the mission
    must exist and be active, and the reward is granted only once per
    mission per user (no repeat claims).
    """
    ensure_catalog_rows(db)
    mission = db.execute(
        select(MissionType).where(MissionType.id == mission_id)
    ).scalar_one_or_none()

    if mission is None or not mission.is_active:
        raise HTTPException(status_code=404, detail="Mission not found")

    state = get_or_create_state(db, user.id)

    # Idempotent / once-only: a mission can only be completed once.
    if state.missions and str(mission_id) in state.missions:
        raise HTTPException(
            status_code=400,
            detail="Mission already completed",
        )

    # Record completion
    if state.missions is None:
        state.missions = {}
    # Must assign a NEW dict to trigger SQLAlchemy's mutable JSON change detection
    new_missions = dict(state.missions)
    new_missions[str(mission_id)] = {
        "status": "completed",
        "progress": {"current": 1, "total": 1},
    }
    state.missions = new_missions
    # Flag for SQLAlchemy change detection
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(state, "missions")

    # Grant reward — server adds gold to state.total_resources.
    resources = dict(state.total_resources or {})
    gold = float(resources.get("gold", 0)) + float(mission.reward_gold)
    resources["gold"] = gold
    state.total_resources = resources
    state.updated_at = datetime.now(timezone.utc)

    db.add(state)
    db.commit()
    db.refresh(state)

    return {
        "success": True,
        "reward_gold": mission.reward_gold,
        "new_total_gold": gold,
        "reward_granted": {"gold": mission.reward_gold},
    }


class CompleteMissionBody(BaseModel):
    mission_id: int


@router.post("/complete", summary="Complete a mission (id in body, used by web client)")
async def complete_mission_body(
    payload: CompleteMissionBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_session),
):
    """Alternative complete using request body instead of path param (web client)."""
    result = await complete_mission(
        payload.mission_id, user, db
    )
    return result
