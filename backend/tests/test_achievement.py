"""Tests for achievement endpoints."""
import pytest
from fastapi.testclient import TestClient


def test_achievement_catalog_unauthenticated(client: TestClient):
    """GET /api/achievement/catalog does NOT require authentication."""
    response = client.get("/api/achievement/catalog")
    assert response.status_code == 200
    data = response.json()
    assert "achievements" in data


def test_achievement_my_unauthenticated(client: TestClient):
    """GET /api/achievement/my requires authentication."""
    response = client.get("/api/achievement/my")
    assert response.status_code == 401


def test_achievement_claim_unauthenticated(client: TestClient):
    """POST /api/achievement/claim/{id} requires authentication."""
    response = client.post("/api/achievement/claim/1")
    assert response.status_code == 401


def test_achievement_my_authenticated(client: TestClient, auth_headers: dict):
    """GET /api/achievement/my returns empty list for new user."""
    response = client.get("/api/achievement/my", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "achievements" in data
    assert isinstance(data["achievements"], list)


def test_achievement_catalog_contains_defaults(client: TestClient, db_session):
    """Achievement catalog should have seeded entries."""
    from app.core.database import AchievementType
    from sqlalchemy import select

    achievements = db_session.execute(select(AchievementType)).scalars().all()
    assert len(achievements) > 0

    response = client.get("/api/achievement/catalog")
    assert response.status_code == 200
    data = response.json()
    assert len(data["achievements"]) == len(achievements)


def test_achievement_claim_requires_progress(client: TestClient, auth_headers: dict, db_session):
    """Claiming an achievement without meeting requirements returns 400."""
    from app.core.database import AchievementType
    from sqlalchemy import select

    # Pick an achievement with a high requirement (e.g. rich_tycoon = 10000)
    ach = db_session.execute(
        select(AchievementType).where(AchievementType.is_active == True, AchievementType.requirement_type == "gold_total", AchievementType.requirement_value > 100)
    ).scalars().first()
    if ach is None:
        pytest.skip("No high gold_total achievement seeded")

    # Claim without having enough gold
    response = client.post(f"/api/achievement/claim/{ach.id}", headers=auth_headers)
    assert response.status_code == 400
    assert "requirement" in response.json()["detail"].lower()


def test_achievement_claim_grants_reward_once(client: TestClient, auth_headers: dict, db_session):
    """Claiming a met achievement grants reward exactly once."""
    from app.core.database import AchievementType
    from sqlalchemy import select

    # Pick an easy achievement or seed one with requirement 0
    ach = db_session.execute(
        select(AchievementType).where(AchievementType.is_active == True, AchievementType.requirement_type == "gold_total", AchievementType.requirement_value == 0)
    ).scalar_one_or_none()
    if ach is None:
        # Try buildings count 0
        ach = db_session.execute(
            select(AchievementType).where(AchievementType.is_active == True, AchievementType.requirement_type == "buildings", AchievementType.requirement_value == 0)
        ).scalar_one_or_none()

    if ach is None:
        pytest.skip("No trivially-met achievement seeded")

    # Claim it
    response = client.post(f"/api/achievement/claim/{ach.id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["reward_gold"] == ach.reward_gold

    # Verify game state updated
    state_resp = client.get("/api/game_state/123", headers=auth_headers)
    assert state_resp.status_code == 200
    assert state_resp.json()["total_resources"]["gold"] >= ach.reward_gold

    # Second attempt should 400 (already claimed)
    response2 = client.post(f"/api/achievement/claim/{ach.id}", headers=auth_headers)
    assert response2.status_code == 400
    assert "already" in response2.json()["detail"].lower()


def test_achievement_claim_nonexistent(client: TestClient, auth_headers: dict):
    """Claiming a nonexistent achievement returns 404."""
    response = client.post("/api/achievement/claim/999999", headers=auth_headers)
    assert response.status_code == 404


def test_achievement_claim_inactive(client: TestClient, auth_headers: dict, db_session):
    """Claiming an inactive achievement returns 404."""
    from app.core.database import AchievementType

    inactive = AchievementType(
        name="inactive_ach",
        description="Test",
        requirement_type="gold_total",
        requirement_value=100,
        reward_gold=500,
        is_active=False,
    )
    db_session.add(inactive)
    db_session.commit()

    response = client.post(f"/api/achievement/claim/{inactive.id}", headers=auth_headers)
    assert response.status_code == 404


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
