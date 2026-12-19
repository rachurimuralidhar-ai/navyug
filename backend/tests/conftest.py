"""Pytest configuration and fixtures."""
import os
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import Base, get_session
from app import create_app
from fastapi.testclient import TestClient


# Test database - use SQLite in-memory for speed
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="session")
def test_settings():
    """Test settings override."""
    return Settings(
        secret_key="test-secret-key-for-testing-only",
        algorithm="HS256",
        access_token_expire_minutes=30,
        refresh_token_expire_days=7,
        max_offline_hours=48,
        environment="test",
        database_url=TEST_DATABASE_URL,
        redis_url="redis://localhost:6379/0",
        cors_origins=["http://localhost:3000"],
        enable_leaderboard=True,
        enable_friends=True,
        enable_missions=True,
        enable_achievements=True,
    )


@pytest.fixture(scope="session")
def engine(test_settings):
    """Create test engine."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(scope="function")
def db_session(engine):
    """Create a fresh database session per test, cleaning rows between tests."""
    connection = engine.connect()
    session = sessionmaker(bind=connection)()

    yield session

    session.close()
    for table in ("users", "game_states", "sessions", "friend_requests"):
        connection.exec_driver_sql(f"DELETE FROM {table}")
    connection.commit()
    connection.close()


@pytest.fixture(scope="function")
def client(db_session, test_settings):
    """Create a test client with overridden dependencies."""
    app = create_app()

    # Override get_session dependency
    def override_get_session():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_session] = override_get_session

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def sample_user_data():
    """Sample user registration data."""
    return {
        "username": "testuser",
        "email": "test@example.com",
        "password": "SecurePass123!",
    }


@pytest.fixture
def auth_headers(client, sample_user_data):
    """Register and login a user, return auth headers."""
    # Register
    response = client.post("/api/auth/register", json=sample_user_data)
    assert response.status_code == 201

    # Login
    response = client.post(
        "/api/auth/login",
        data={"username": sample_user_data["username"], "password": sample_user_data["password"]},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}