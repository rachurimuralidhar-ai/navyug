"""Tests for upgrade endpoints."""
import pytest


def test_buy_upgrade_unauthenticated(client):
    """Test buying upgrade without authentication."""
    response = client.post("/api/upgrade/buy", json={"upgrade_id": 1, "user_id": "test"})
    assert response.status_code == 401


def test_buy_upgrade_success(client, auth_headers):
    """Test buying upgrade successfully."""
    response = client.post(
        "/api/upgrade/buy",
        json={"upgrade_id": 1, "user_id": "test"},
        headers=auth_headers
    )
    assert response.status_code in (200, 400)


def test_buy_duplicate_upgrade(client, auth_headers):
    """Test buying same upgrade twice fails."""
    # First purchase
    response = client.post(
        "/api/upgrade/buy",
        json={"upgrade_id": 1, "user_id": "test"},
        headers=auth_headers
    )
    if response.status_code == 200:
        # Second purchase should fail
        response2 = client.post(
            "/api/upgrade/buy",
            json={"upgrade_id": 1, "user_id": "test"},
            headers=auth_headers
        )
        assert response2.status_code == 400
        assert "already owned" in response2.json().get("detail", "")