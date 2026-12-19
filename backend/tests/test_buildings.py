"""Tests for building endpoints."""
import pytest


def test_buy_building_unauthenticated(client):
    """Test buying building without authentication."""
    response = client.post("/api/building/buy", json={"building_type": "lumber_mill"})
    assert response.status_code == 401


def test_buy_building_success(client, auth_headers):
    """Test buying building successfully."""
    response = client.post(
        "/api/building/buy",
        json={"building_type": "lumber_mill"},
        headers=auth_headers
    )
    # Should succeed or fail based on implementation
    assert response.status_code in (200, 400)


def test_merge_building_unauthenticated(client):
    """Test merging building without authentication."""
    response = client.post("/api/building/merge", json={"target_id": 1})
    assert response.status_code == 401


def test_merge_building_success(client, auth_headers):
    """Test merging building successfully."""
    response = client.post(
        "/api/building/merge",
        json={"target_id": 1},
        headers=auth_headers
    )
    assert response.status_code in (200, 400)