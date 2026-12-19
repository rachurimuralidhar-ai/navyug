"""Tests for game state endpoints."""
import pytest


def test_get_state_unauthenticated(client):
    """Test accessing game state without authentication."""
    response = client.get("/api/game_state/123")
    assert response.status_code == 401


def test_get_state_success(client, auth_headers):
    """Test retrieving game state with valid authentication."""
    response = client.get("/api/game_state/123", headers=auth_headers)
    assert response.status_code == 200
    assert "user_id" in response.json()
    assert "resources" in response.json()
    assert "buildings" in response.json()


def test_save_state_unauthenticated(client):
    """Test saving game state without authentication."""
    response = client.post(
        "/api/game_state/123/save",
        json={"state": "test"},
        headers={"Authorization": "Bearer invalid-token"}
    )
    assert response.status_code == 401


def test_save_state_success(client, auth_headers):
    """Test saving game state with valid authentication."""
    response = client.post(
        "/api/game_state/123/save",
        json={"state": "updated_state"},
        headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["version"] > 0
    assert "resources" in response.json()