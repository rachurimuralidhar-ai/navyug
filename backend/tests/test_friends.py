"""Tests for friend system endpoints."""
import pytest
from fastapi.testclient import TestClient


def test_friend_list_unauthenticated(client: TestClient):
    """GET /api/friend/list requires authentication."""
    response = client.get("/api/friend/list")
    assert response.status_code == 401


def test_send_request_unauthenticated(client: TestClient):
    """POST /api/friend/request requires authentication."""
    response = client.post("/api/friend/request", json={"target_username": "other"})
    assert response.status_code == 401


def test_accept_request_unauthenticated(client: TestClient):
    """POST /api/friend/accept/{id} requires authentication."""
    response = client.post("/api/friend/accept/some-id")
    assert response.status_code == 401


def test_remove_friend_unauthenticated(client: TestClient):
    """DELETE /api/friend/{id} requires authentication."""
    response = client.delete("/api/friend/some-id")
    assert response.status_code == 401


def test_send_friend_request_success(client: TestClient, auth_headers: dict):
    """Send a friend request to another user."""
    # Create a second user
    other_data = {
        "username": "otheruser",
        "email": "other@example.com",
        "password": "SecurePass123!",
    }
    response = client.post("/api/auth/register", json=other_data)
    assert response.status_code == 201

    # Send friend request
    response = client.post(
        "/api/friend/request",
        json={"target_username": "otheruser"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "sent to otheruser" in data["message"]


def test_send_friend_request_nonexistent_user(client: TestClient, auth_headers: dict):
    """Sending request to nonexistent user returns 404."""
    response = client.post(
        "/api/friend/request",
        json={"target_username": "nonexistent"},
        headers=auth_headers,
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "User not found"


def test_send_friend_request_to_self(client: TestClient, auth_headers: dict):
    """Cannot send friend request to yourself."""
    response = client.post(
        "/api/friend/request",
        json={"target_username": "testuser"},
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot send request to yourself"


def test_send_duplicate_friend_request(client: TestClient, auth_headers: dict):
    """Cannot send duplicate pending requests."""
    # Create another user
    other_data = {
        "username": "otheruser2",
        "email": "other2@example.com",
        "password": "SecurePass123!",
    }
    client.post("/api/auth/register", json=other_data)

    # Send first request
    client.post("/api/friend/request", json={"target_username": "otheruser2"}, headers=auth_headers)
    # Send second request - should fail
    response = client.post(
        "/api/friend/request", json={"target_username": "otheruser2"}, headers=auth_headers
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Request already pending"


def test_friend_list_shows_pending(client: TestClient, auth_headers: dict):
    """Friend list shows pending incoming requests."""
    # Create another user and login as them
    other_data = {
        "username": "pending_sender",
        "email": "pending@example.com",
        "password": "SecurePass123!",
    }
    client.post("/api/auth/register", json=other_data)
    other_login = client.post(
        "/api/auth/login",
        data={"username": "pending_sender", "password": "SecurePass123!"},
    )
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}

    # Other user sends request to testuser
    client.post("/api/friend/request", json={"target_username": "testuser"}, headers=other_headers)

    # Testuser checks friend list
    response = client.get("/api/friend/list", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data["pending_requests"]) == 1
    assert data["pending_requests"][0]["username"] == "pending_sender"
    assert "request_id" in data["pending_requests"][0]


def test_accept_friend_request(client: TestClient, auth_headers: dict):
    """Accept a pending friend request."""
    # Create another user and send request
    other_data = {
        "username": "accepter",
        "email": "accepter@example.com",
        "password": "SecurePass123!",
    }
    client.post("/api/auth/register", json=other_data)
    other_login = client.post(
        "/api/auth/login",
        data={"username": "accepter", "password": "SecurePass123!"},
    )
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}

    # Accepter sends request to testuser
    send_resp = client.post("/api/friend/request", json={"target_username": "testuser"}, headers=other_headers)
    request_id = send_resp.json()["message"].split()[-1]  # This won't work - need to get request_id properly

    # Actually, need to get the request_id from the friend list
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    request_id = list_resp.json()["pending_requests"][0]["request_id"]

    # Accept the request
    response = client.post(f"/api/friend/accept/{request_id}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["success"] is True

    # Both users should now see each other as friends
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    assert len(list_resp.json()["friends"]) == 1
    assert list_resp.json()["friends"][0]["username"] == "accepter"
    assert len(list_resp.json()["pending_requests"]) == 0

    # Other user's list should also show the friendship
    list_resp2 = client.get("/api/friend/list", headers=other_headers)
    assert len(list_resp2.json()["friends"]) == 1
    assert list_resp2.json()["friends"][0]["username"] == "testuser"


def test_remove_friend(client: TestClient, auth_headers: dict):
    """Remove an existing friend connection."""
    # Create another user, send + accept request
    other_data = {
        "username": "toremove",
        "email": "toremove@example.com",
        "password": "SecurePass123!",
    }
    client.post("/api/auth/register", json=other_data)
    other_login = client.post(
        "/api/auth/login",
        data={"username": "toremove", "password": "SecurePass123!"},
    )
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}

    # Send request from other to testuser
    client.post("/api/friend/request", json={"target_username": "testuser"}, headers=other_headers)
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    request_id = list_resp.json()["pending_requests"][0]["request_id"]

    # Accept
    client.post(f"/api/friend/accept/{request_id}", headers=auth_headers)

    # Verify friendship exists
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    assert len(list_resp.json()["friends"]) == 1

    # Remove friendship (using the friend request ID which is now accepted)
    # The remove endpoint accepts request_id, but after acceptance it's the same record
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    # We need the request_id - it's the same record, now with status=accepted
    # But the delete endpoint uses the friend_requests table ID
    # Let's find it by checking the friend list again
    friend_id = list_resp.json()["friends"][0]["user_id"]

    # Actually the delete endpoint takes the friend_requests.id
    # We need to query it - but for test purposes, let's just use the pending request ID we had
    # Since after acceptance it's the same row
    response = client.delete(f"/api/friend/{request_id}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["success"] is True

    # Friendship should be gone
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    assert len(list_resp.json()["friends"]) == 0

    # Other user's list should also be empty
    list_resp2 = client.get("/api/friend/list", headers=other_headers)
    assert len(list_resp2.json()["friends"]) == 0


def test_reject_pending_request(client: TestClient, auth_headers: dict):
    """Reject a pending incoming request."""
    # Create another user and send request
    other_data = {
        "username": "rejecter",
        "email": "rejecter@example.com",
        "password": "SecurePass123!",
    }
    client.post("/api/auth/register", json=other_data)
    other_login = client.post(
        "/api/auth/login",
        data={"username": "rejecter", "password": "SecurePass123!"},
    )
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}

    client.post("/api/friend/request", json={"target_username": "testuser"}, headers=other_headers)
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    request_id = list_resp.json()["pending_requests"][0]["request_id"]

    # Reject
    response = client.delete(f"/api/friend/{request_id}", headers=auth_headers)
    assert response.status_code == 200

    # No pending request, no friends
    list_resp = client.get("/api/friend/list", headers=auth_headers)
    assert len(list_resp.json()["pending_requests"]) == 0
    assert len(list_resp.json()["friends"]) == 0


def test_friend_request_validation(client: TestClient, auth_headers: dict):
    """Friend request payload validation."""
    # Empty username
    response = client.post("/api/friend/request", json={"target_username": ""}, headers=auth_headers)
    assert response.status_code == 422

    # Too long username
    response = client.post(
        "/api/friend/request", json={"target_username": "a" * 51}, headers=auth_headers
    )
    assert response.status_code == 422


if __name__ == "__main__":
    pytest.main([__file__, "-v"])