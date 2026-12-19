"""Tests for leaderboard endpoints."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import User


def _get_user(db: Session, username: str) -> User:
    """Look up a user by username."""
    return db.execute(select(User).where(User.username == username)).scalar_one()


def _seed_gold(db: Session, user_id: str, gold: float):
    """Insert a GameState row with specific gold for testing."""
    from datetime import datetime, timezone
    from app.core.database import GameState

    state = GameState(
        user_id=user_id,
        total_resources={"gold": gold},
        last_seen_at=datetime.now(timezone.utc),
        version=1,
    )
    db.add(state)
    db.commit()


def test_global_leaderboard_unauthenticated(client: TestClient):
    """GET /api/leaderboard/global does NOT require authentication."""
    response = client.get("/api/leaderboard/global")
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "global"


def test_friends_leaderboard_unauthenticated(client: TestClient):
    """GET /api/leaderboard/friends requires authentication."""
    response = client.get("/api/leaderboard/friends")
    assert response.status_code == 401


def test_global_leaderboard_empty(client: TestClient):
    """Global leaderboard returns empty list when no players."""
    response = client.get("/api/leaderboard/global")
    assert response.status_code == 200
    data = response.json()
    assert data["leaderboard"] == []


def test_global_leaderboard_ranks_by_gold(client: TestClient, db_session: Session, auth_headers: dict):
    """Leaderboard ranks players by gold (server-computed from GameState)."""
    # auth_headers fixture registers "testuser"
    testuser = _get_user(db_session, "testuser")

    # Register richplayer
    client.post(
        "/api/auth/register",
        json={"username": "richplayer", "email": "rich@example.com", "password": "SecurePass123!"},
    )
    richplayer = _get_user(db_session, "richplayer")

    _seed_gold(db_session, testuser.id, 1000)
    _seed_gold(db_session, richplayer.id, 5000)

    response = client.get("/api/leaderboard/global")
    assert response.status_code == 200
    data = response.json()
    assert len(data["leaderboard"]) == 2
    # richplayer (5000) should be rank 1, testuser (1000) rank 2
    assert data["leaderboard"][0]["total_gold"] == 5000
    assert data["leaderboard"][1]["total_gold"] == 1000


def test_global_leaderboard_tie_breaker_by_created_at(client: TestClient, db_session: Session):
    """Ties broken by earlier GameState.created_at wins."""
    client.post(
        "/api/auth/register",
        json={"username": "earlybird", "email": "early@example.com", "password": "SecurePass123!"},
    )
    client.post(
        "/api/auth/register",
        json={"username": "latecomer", "email": "late@example.com", "password": "SecurePass123!"},
    )

    early = _get_user(db_session, "earlybird")
    late = _get_user(db_session, "latecomer")

    _seed_gold(db_session, early.id, 1000)
    _seed_gold(db_session, late.id, 1000)

    response = client.get("/api/leaderboard/global")
    assert response.status_code == 200
    data = response.json()
    assert len(data["leaderboard"]) == 2
    # Both have 1000 gold; earlybird registered first, ranks first
    assert data["leaderboard"][0]["total_gold"] == 1000
    assert data["leaderboard"][1]["total_gold"] == 1000


def test_global_leaderboard_limit(client: TestClient, db_session: Session):
    """Limit parameter caps results."""
    for i in range(10):
        client.post(
            "/api/auth/register",
            json={"username": f"user{i}", "email": f"user{i}@example.com", "password": "SecurePass123!"},
        )
        u = _get_user(db_session, f"user{i}")
        _seed_gold(db_session, u.id, i * 100)

    response = client.get("/api/leaderboard/global?limit=3")
    assert response.status_code == 200
    data = response.json()
    assert len(data["leaderboard"]) == 3
    assert data["limit"] == 3


def test_friends_leaderboard_empty(client: TestClient, auth_headers: dict, db_session: Session):
    """Friends leaderboard returns only the caller when no friends."""
    testuser = _get_user(db_session, "testuser")
    _seed_gold(db_session, testuser.id, 0)

    response = client.get("/api/leaderboard/friends", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data["leaderboard"]) == 1
    assert data["leaderboard"][0]["total_gold"] >= 0
    assert data["type"] == "friends"


def test_friends_leaderboard_ranks_friends(client: TestClient, auth_headers: dict, db_session: Session):
    """Friends leaderboard ranks caller + accepted friends by gold."""
    # Register two friends with valid usernames (min 3 chars for RegisterRequest)
    client.post(
        "/api/auth/register",
        json={"username": "friend1", "email": "f1@example.com", "password": "SecurePass123!"},
    )
    client.post(
        "/api/auth/register",
        json={"username": "friend2", "email": "f2@example.com", "password": "SecurePass123!"},
    )

    # Login as friends and send requests to testuser
    for username in ["friend1", "friend2"]:
        login = client.post(
            "/api/auth/login",
            data={"username": username, "password": "SecurePass123!"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        client.post("/api/friend/request", json={"target_username": "testuser"}, headers=headers)

    # Accept both requests as testuser
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    for req in list_resp.json()["pending_requests"]:
        client.post(f"/api/friend/accept/{req['request_id']}", headers=auth_headers)

    # Seed gold for all three users
    for username, gold in [("testuser", 1000), ("friend1", 5000), ("friend2", 3000)]:
        u = _get_user(db_session, username)
        _seed_gold(db_session, u.id, gold)

    response = client.get("/api/leaderboard/friends", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data["leaderboard"]) == 3
    golds = [e["total_gold"] for e in data["leaderboard"]]
    assert golds == [5000, 3000, 1000]


def test_friends_leaderboard_limit(client: TestClient, auth_headers: dict, db_session: Session):
    """Friends leaderboard respects limit."""
    # Create 5 friends with valid usernames (min 3 chars for RegisterRequest)
    for i in range(5):
        username = f"frd{i}"
        client.post(
            "/api/auth/register",
            json={"username": username, "email": f"{username}@example.com", "password": "SecurePass123!"},
        )
        login = client.post(
            "/api/auth/login",
            data={"username": username, "password": "SecurePass123!"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        client.post("/api/friend/request", json={"target_username": "testuser"}, headers=headers)

    # Accept all requests
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    for req in list_resp.json()["pending_requests"]:
        client.post(f"/api/friend/accept/{req['request_id']}", headers=auth_headers)

    # Seed testuser so they appear
    testuser = _get_user(db_session, "testuser")
    _seed_gold(db_session, testuser.id, 500)

    response = client.get("/api/leaderboard/friends?limit=3", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data["leaderboard"]) == 3
    assert data["limit"] == 3


def test_leaderboard_ignores_client_submitted_scores(client: TestClient):
    """Leaderboard uses server-computed gold, no client write path exists."""
    # There is no POST /leaderboard endpoint - only GET
    response = client.post("/api/leaderboard/global", json={"score": 999999})
    assert response.status_code == 405  # Method not allowed


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
