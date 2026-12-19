"""Tests for mission endpoints."""
import pytest
from fastapi.testclient import TestClient


def test_mission_catalog_unauthenticated(client: TestClient):
    """GET /api/mission/catalog does NOT require authentication."""
    response = client.get("/api/mission/catalog")
    assert response.status_code == 200
    data = response.json()
    assert "missions" in data


def test_mission_my_unauthenticated(client: TestClient):
    """GET /api/mission/my requires authentication."""
    response = client.get("/api/mission/my")
    assert response.status_code == 401


def test_mission_complete_unauthenticated(client: TestClient):
    """POST /api/mission/complete/{id} requires authentication."""
    response = client.post("/api/mission/complete/1")
    assert response.status_code == 401


def test_mission_my_authenticated(client: TestClient, auth_headers: dict):
    """GET /api/mission/my returns user's missions (empty initially)."""
    response = client.get("/api/mission/my", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "missions" in data
    assert isinstance(data["missions"], list)


def test_mission_catalog_contains_defaults(client: TestClient, db_session):
    """Mission catalog should have seeded daily/weekly missions."""
    from app.core.database import MissionType
    from sqlalchemy import select

    # Check DB has missions seeded
    missions = db_session.execute(select(MissionType)).scalars().all()
    assert len(missions) > 0

    # API returns them
    response = client.get("/api/mission/catalog")
    assert response.status_code == 200
    data = response.json()
    assert len(data["missions"]) == len(missions)


def test_mission_complete_grants_reward_once(client: TestClient, auth_headers: dict, db_session):
    """Completing a mission grants gold reward exactly once."""
    from app.core.database import MissionType
    from sqlalchemy import select

    # Pick an active mission
    mission = db_session.execute(select(MissionType).where(MissionType.is_active == True)).scalars().first()
    mission_id = mission.id

    # Complete it
    response = client.post(f"/api/mission/complete/{mission_id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["reward_gold"] == mission.reward_gold

    # Verify game state updated with gold
    state_resp = client.get("/api/game_state/123", headers=auth_headers)
    assert state_resp.status_code == 200
    assert state_resp.json()["total_resources"]["gold"] >= mission.reward_gold

    # Second attempt should 400 (already completed)
    response2 = client.post(f"/api/mission/complete/{mission_id}", headers=auth_headers)
    assert response2.status_code == 400
    assert "already" in response2.json()["detail"].lower()


def test_mission_complete_nonexistent(client: TestClient, auth_headers: dict):
    """Completing a nonexistent mission returns 404."""
    response = client.post("/api/mission/complete/999999", headers=auth_headers)
    assert response.status_code == 404


def test_mission_complete_inactive(client: TestClient, auth_headers: dict, db_session):
    """Completing an inactive mission returns 404."""
    from app.core.database import MissionType

    # Create inactive mission
    inactive = MissionType(
        name="inactive_mission",
        description="Test",
        requirement_type="gold_total",
        requirement_value=100,
        reward_gold=500,
        is_active=False,
    )
    db_session.add(inactive)
    db_session.commit()

    response = client.post(f"/api/mission/complete/{inactive.id}", headers=auth_headers)
    assert response.status_code == 404


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
