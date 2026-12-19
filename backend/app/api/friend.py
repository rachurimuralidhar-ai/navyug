"""Friends endpoints: request, list, accept, remove.

Friend lifecycle is stored in the `friend_requests` table (pending → accepted)
plus the accepted list mirrored into each player's GameState.friends JSON for
fast reads.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.database import (
    FriendRequest,
    get_or_create_state,
    get_session,
    User,
)

router = APIRouter(tags=["friend"])


class FriendRequestPayload(BaseModel):
    target_username: str = Field(min_length=3, max_length=50)


def _friend_ids(db: Session, user: User) -> list[str]:
    """Accepted friend user-ids for the caller."""
    rows = db.execute(
        select(FriendRequest).where(
            ((FriendRequest.requester_id == user.id) | (FriendRequest.target_id == user.id))
            & (FriendRequest.status == "accepted")
        )
    ).scalars()
    return [
        r.target_id if r.requester_id == user.id else r.requester_id for r in rows
    ]


@router.get("/list", summary="Get friend list + pending requests", tags=["friend"])
async def get_friend_list(
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Return accepted friends and pending incoming requests."""
    incoming = db.execute(
        select(FriendRequest).where(
            (FriendRequest.target_id == user.id) & (FriendRequest.status == "pending")
        )
    ).scalars()

    pending = []
    for r in incoming:
        requester = db.get(User, r.requester_id)
        pending.append(
            {
                "request_id": str(r.id),
                "user_id": str(r.requester_id),
                "username": requester.username if requester else "unknown",
            }
        )

    friends = []
    for fid in _friend_ids(db, user):
        f = db.get(User, fid)
        friends.append({"user_id": fid, "username": f.username if f else "unknown"})

    return {"friends": friends, "pending_requests": pending}


@router.post("/request", summary="Send friend request by username", tags=["friend"])
async def send_friend_request(
    payload: FriendRequestPayload,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Send a friend request to another user by username."""
    target = db.execute(
        select(User).where(User.username == payload.target_username)
    ).scalar_one_or_none()

    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="Cannot send request to yourself")

    already_pending = db.execute(
        select(FriendRequest).where(
            (
                ((FriendRequest.requester_id == user.id) & (FriendRequest.target_id == target.id))
                | ((FriendRequest.requester_id == target.id) & (FriendRequest.target_id == user.id))
            )
            & (FriendRequest.status == "pending")
        )
    ).scalar_one_or_none()
    if already_pending is not None:
        raise HTTPException(status_code=400, detail="Request already pending")

    already_friends = target.id in _friend_ids(db, user)
    if already_friends:
        raise HTTPException(status_code=400, detail="Already friends")

    req = FriendRequest(requester_id=str(user.id), target_id=str(target.id), status="pending")
    db.add(req)
    db.commit()

    return {"success": True, "message": f"Friend request sent to {target.username}"}


@router.post("/accept/{request_id}", summary="Accept a friend request", tags=["friend"])
async def accept_friend_request(
    request_id: str,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Accept a pending incoming friend request (both sides become friends)."""
    req = db.execute(
        select(FriendRequest).where(
            (FriendRequest.id == request_id) & (FriendRequest.target_id == user.id)
        )
    ).scalar_one_or_none()

    if req is None:
        raise HTTPException(status_code=404, detail="Friend request not found")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail="Request already resolved")

    req.status = "accepted"
    req.resolved_at = datetime.now(timezone.utc)
    db.add(req)

    # Mirror into both players' GameState.friends for fast reads.
    for uid in (str(user.id), str(req.requester_id)):
        state = get_or_create_state(db, uid)
        friends = list(state.friends or [])
        other = req.requester_id if uid == str(user.id) else str(user.id)
        if other not in friends:
            friends.append(other)
            state.friends = friends
            db.add(state)

    db.commit()
    return {"success": True, "message": "Friend request accepted"}


@router.delete("/{request_id}", summary="Reject/remove a friend connection", tags=["friend"])
async def remove_friend(
    request_id: str,
    db: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Reject a pending request or remove an existing friendship."""
    req = db.execute(
        select(FriendRequest).where(
            (FriendRequest.id == request_id)
            & ((FriendRequest.target_id == user.id) | (FriendRequest.requester_id == user.id))
        )
    ).scalar_one_or_none()

    if req is None:
        raise HTTPException(status_code=404, detail="Friend request not found")

    db.delete(req)
    db.commit()
    return {"success": True, "message": "Friend connection removed"}
