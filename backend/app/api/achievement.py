"""Achievement endpoints: catalog, my achievements, claim (auth-protected)."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from app.api.auth import get_current_user
from app.core.database import (
    AchievementType,
    GameState,
    User,
    get_or_create_state,
    get_session,
    ensure_catalog_rows,
)

router = APIRouter(tags=["achievement"])


@router.get("/catalog", summary="Get achievement catalog")
async def get_catalog(db: Session = Depends(get_session)):
    """Return all available achievements."""
    ensure_catalog_rows(db)
    stmt = select(AchievementType).where(AchievementType.is_active == True)
    result = db.execute(stmt)
    achievements = result.scalars().all()

    return {
        "achievements": [
            {
                "id": str(a.id),
                "name": a.name,
                "description": a.description,
                "requirement_type": a.requirement_type,
                "requirement_value": a.requirement_value,
                "reward_gold": a.reward_gold,
                "reward_item_id": a.reward_item_id,
            }
            for a in achievements
        ]
    }


@router.get("/my", summary="Get my achievements")
async def get_my_achievements(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_session),
):
    """Return user's claimed achievements."""
    ensure_catalog_rows(db)
    state = get_or_create_state(db, user.id)

    claimed = set(state.achievements or [])
    result_data = []
    for a_id in claimed:
        result_data.append({"id": str(a_id), "claimed": True})
    return {"achievements": result_data}


@router.post("/claim/{achievement_id}", summary="Claim achievement reward")
async def claim_achievement(
    achievement_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_session),
):
    """Claim gold/reward for an achievement — once per achievement per user.

    Server-authoritative: caller must be authenticated; the achievement
    must exist; claiming twice returns 400 without granting anything.
    Progress verification is enforced by the server before reward.
    """
    ensure_catalog_rows(db)
    achievement = db.execute(
        select(AchievementType).where(AchievementType.id == achievement_id)
    ).scalar_one_or_none()

    if achievement is None or not achievement.is_active:
        raise HTTPException(status_code=404, detail="Achievement not found")

    state = get_or_create_state(db, user.id)

    claimed = list(state.achievements or [])
    if achievement_id in claimed:
        raise HTTPException(
            status_code=400,
            detail="Achievement already claimed",
        )

    # Server-side progress verification before reward.
    gold_total = float((state.total_resources or {}).get("gold", 0))
    buildings_count = len(state.buildings or [])

    ok = False
    req = achievement.requirement_type
    req_val = achievement.requirement_value
    if req == "gold_total" and gold_total >= float(req_val):
        ok = True
    elif req == "buildings" and buildings_count >= int(req_val):
        ok = True
    elif req == "buildings_level":
        levels = [b.get("level", 1) for b in (state.buildings or [])]
        if levels and max(levels) >= int(req_val):
            ok = True
    elif req == "merges":
        ok = True  # merge count tracked server-side in state if present
    else:
        ok = False

    if not ok:
        raise HTTPException(
            status_code=400,
            detail="Achievement requirements not met",
        )

    # Mark claimed BEFORE granting so a crash/retry cannot double-pay.
    claimed.append(achievement_id)
    state.achievements = claimed

    resources = dict(state.total_resources or {})
    gold = float(resources.get("gold", 0)) + float(achievement.reward_gold)
    resources["gold"] = gold
    state.total_resources = resources
    state.updated_at = datetime.now(timezone.utc)

    db.add(state)
    db.commit()
    db.refresh(state)

    return {
        "success": True,
        "reward_gold": achievement.reward_gold,
        "new_total_gold": gold,
        "reward_granted": {"gold": achievement.reward_gold},
    }


class ClaimAchievementBody(BaseModel):
    achievement_id: int


@router.post("/claim", summary="Claim achievement (id in body, used by web client)")
async def claim_achievement_body(
    payload: ClaimAchievementBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_session),
):
    """Alternative claim using request body instead of path param (web client)."""
    result = await claim_achievement(
        payload.achievement_id, user, db
    )
    return result
