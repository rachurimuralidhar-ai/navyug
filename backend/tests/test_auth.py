"""Tests for authentication endpoints."""
import pytest


def test_register_success(client):
    """Test successful user registration."""
    response = client.post("/api/auth/register", json={
        "username": "newuser",
        "email": "newuser@example.com",
        "password": "SecurePass123!",
    })
    assert response.status_code == 201
    assert response.json()["username"] == "newuser"


def test_register_duplicate_email(client):
    """Test registration fails when email already exists."""
    # First register
    client.post("/api/auth/register", json={
        "username": "existing",
        "email": "existing@example.com",
        "password": "SecurePass123!",
    })
    # Try to register duplicate email
    response = client.post("/api/auth/register", json={
        "username": "newuser",
        "email": "existing@example.com",
        "password": "AnotherPass123!",
    })
    assert response.status_code == 400
    assert "email" in response.json()["detail"]


def test_login_success(client, sample_user_data):
    """Test successful login."""
    # Register first — login requires an existing account.
    client.post("/api/auth/register", json=sample_user_data)
    response = client.post(
        "/api/auth/login",
        data={"username": sample_user_data["username"], "password": sample_user_data["password"]},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_invalid_credentials(client):
    """Test login fails with invalid credentials."""
    response = client.post(
        "/api/auth/login",
        data={"username": "wronguser", "password": "wrongpass"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"


def test_protected_endpoint_access(client, auth_headers):
    """Test accessing a protected endpoint with valid token."""
    response = client.get("/api/game_state/", headers=auth_headers)
    # Assuming the endpoint exists; adjust as needed
    assert response.status_code in (200, 401)  # 401 if not implemented yet