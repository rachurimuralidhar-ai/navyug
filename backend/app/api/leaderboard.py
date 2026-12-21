"""Leaderboard endpoints: global and friends.

Score = server-computed total gold from authoritative game state. Client
supplied scores are impossible — there is no write path to the leaderboard.
Ties broken by GameState.created_at (earlier wins, per gameplay-rules.md).
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.database import FriendRequest, GameState, User, get_session

router = APIRouter(tags=["leaderboard"])


def _gold_of(state: GameState) -> float:
    res = state.total_resources if isinstance(state.total_resources, dict) else {}
    try:
        return float(res.get("gold", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _latest_states_per_user(db: Session) -> list[GameState]:
    """Return the latest GameState for each user (by created_at)."""
    # Subquery to get max created_at per user
    subq = (
        select(GameState.user_id, func.max(GameState.created_at).label("max_created"))
        .group_by(GameState.user_id)
        .subquery()
    )
    # Join back to get full rows
    states = db.execute(
        select(GameState)
        .join(
            subq,
            (GameState.user_id == subq.c.user_id) & (GameState.created_at == subq.c.max_created),
        )
        .order_by(GameState.created_at.asc())
    ).scalars()
    return list(states)


@router.get("/global", summary="Global leaderboard (top by gold)", tags=["leaderboard"])
async def global_leaderboard(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_session),
):
    """Top players by server-computed gold. No client-submitted scores exist."""
    from app.core.database import User

    states = _latest_states_per_user(db)

    # Build a map of user_id -> username
    user_ids = list(set(str(s.user_id) for s in states))
    usernames = {}
    for uid in user_ids:
        user = db.execute(select(User).where(User.id == uid)).scalar_one_or_none()
        if user:
            usernames[uid] = user.username

    entries = [
        {"user_id": str(s.user_id), "total_gold": _gold_of(s), "created_at": s.created_at}
        for s in states
    ]
    # Sort by gold desc, ties by earliest created_at.
    entries.sort(key=lambda e: (-e["total_gold"], e["created_at"]))

    leaderboard = []
    for i, e in enumerate(entries[:limit]):
        leaderboard.append({
            "rank": i + 1,
            "user_id": e["user_id"],
            "username": usernames.get(e["user_id"], "Unknown"),
            "gold": e["total_gold"],
            "total_gold": e["total_gold"]
        })

    return {"leaderboard": leaderboard, "type": "global", "limit": limit}


@router.get("/friends", summary="Friends leaderboard", tags=["leaderboard"])
async def friends_leaderboard(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Rank the caller + their accepted friends by gold."""
    # Accepted friend ids via friend_requests table.
    from sqlalchemy import or_, and_

    rows = db.execute(
        select(FriendRequest).where(
            and_(
                or_(
                    FriendRequest.requester_id == user.id,
                    FriendRequest.target_id == user.id,
                ),
                FriendRequest.status == "accepted",
            )
        )
    ).scalars()
    friend_ids = [
        r.target_id if r.requester_id == user.id else r.requester_id for r in rows
    ]

    participant_ids = [str(user.id)] + friend_ids
    # Build user_id -> username map
    usernames = {str(user.id): user.username}
    for fid in friend_ids:
        fu = db.execute(select(User).where(User.id == fid)).scalar_one_or_none()
        if fu:
            usernames[str(fid)] = fu.username

    # Get latest state per participant
    states = db.execute(
        select(GameState)
        .where(GameState.user_id.in_(participant_ids))
        .order_by(GameState.created_at.asc())
    ).scalars()

    # Deduplicate by user_id, keeping the latest (since ordered by created_at asc)
    seen = {}
    for s in states:
        seen[str(s.user_id)] = s
    states = list(seen.values())

    entries = [
        {"user_id": str(s.user_id), "total_gold": _gold_of(s), "created_at": s.created_at}
        for s in states
    ]
    # The caller always appears, even before their first sync (0 gold).
    if not any(e["user_id"] == str(user.id) for e in entries):
        entries.append(
            {"user_id": str(user.id), "total_gold": 0.0, "created_at": user.created_at}
        )
    entries.sort(key=lambda e: (-e["total_gold"], e["created_at"]))

    leaderboard = [
        {
            "rank": i + 1,
            "user_id": e["user_id"],
            "username": usernames.get(e["user_id"], "Unknown"),
            "gold": e["total_gold"],
            "total_gold": e["total_gold"]
        }
        for i, e in enumerate(entries[:limit])
    ]
    return {"leaderboard": leaderboard, "type": "friends", "limit": limit}
