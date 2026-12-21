"""Authentication routes: register, login, refresh, logout.

Refresh tokens are persisted as hashed rows in `sessions` (UserSession) so
logout/refresh-rotation can revoke them — a stolen refresh token stops
working at the next refresh or logout.
"""
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
    OAuth2PasswordRequestForm,
)
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import User, UserSession, get_session

router = APIRouter(tags=["auth"])

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: str
    password: str = Field(min_length=6)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: Optional[str] = None


def _hash_token(token: str) -> str:
    """Fast deterministic hash for refresh-token storage (not a password)."""
    import hashlib
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _create_token(user: User, expires_delta: timedelta, token_type: str = "access") -> str:
    payload = {
        "sub": str(user.id),
        "type": token_type,
        "exp": datetime.now(timezone.utc) + expires_delta,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def _issue_refresh_token(
    db: Session,
    user: User,
    request: Request | None = None,
) -> str:
    """Create a refresh JWT and persist its hash for revocation."""
    refresh_token = _create_token(
        user, timedelta(days=settings.refresh_token_expire_days), token_type="refresh"
    )
    session_row = UserSession(
        user_id=str(user.id),
        refresh_token_hash=_hash_token(refresh_token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
        ip_address=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent", "")[:500] if request else None,
    )
    db.add(session_row)
    db.commit()
    return refresh_token


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_session),
) -> User:
    """Extract and validate the JWT bearer token, return the User row."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = jwt.decode(
            credentials.credentials, settings.secret_key, algorithms=[settings.algorithm]
        )
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


@router.post("/register", status_code=201, summary="Register a new account")
def register(payload: RegisterRequest, db: Session = Depends(get_session), request: Request = None):
    """Create a new user account with a hashed password. Returns 201 + user+tokens."""
    existing = db.execute(
        select(User).where((User.email == payload.email) | (User.username == payload.username))
    ).scalar_one_or_none()
    if existing:
        if existing.email == payload.email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="email already registered",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="username already taken",
        )

    user = User(
        email=payload.email,
        username=payload.username,
        hashed_password=pwd_context.hash(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    access_token = _create_token(
        user, timedelta(minutes=settings.access_token_expire_minutes), token_type="access"
    )
    refresh_token = _issue_refresh_token(db, user, request)

    return {
        "id": str(user.id),
        "username": user.username,
        "email": user.email,
        "access_token": access_token,
        "token_type": "bearer",
        "refresh_token": refresh_token,
    }


@router.post("/login", response_model=TokenResponse, summary="Login with username+password")
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    db: Session = Depends(get_session),
):
    """OAuth2 password flow — accepts form data, returns JWT access token."""
    user = db.execute(
        select(User).where(User.username == form_data.username)
    ).scalar_one_or_none()

    if user is None or not pwd_context.verify(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    access_token = _create_token(
        user, timedelta(minutes=settings.access_token_expire_minutes), token_type="access"
    )
    refresh_token = _issue_refresh_token(db, user, request)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "refresh_token": refresh_token,
    }


@router.post("/refresh", response_model=TokenResponse, summary="Refresh access token")
def refresh(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_session),
):
    """Exchange a valid refresh token for a new access token.

    Rotation: the presented refresh token is revoked and a new one issued —
    reuse of a rotated token fails.
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(
            credentials.credentials, settings.secret_key, algorithms=[settings.algorithm]
        )
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Not a refresh token")

    token_hash = _hash_token(credentials.credentials)
    session_row = db.execute(
        select(UserSession).where(UserSession.refresh_token_hash == token_hash)
    ).scalar_one_or_none()

    if session_row is None:
        raise HTTPException(
            status_code=401,
            detail="Refresh token revoked or unknown",
        )
    if session_row.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Refresh token expired")

    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")

    # Rotate: revoke the presented token, issue a fresh one.
    db.delete(session_row)
    db.commit()
    new_refresh = _issue_refresh_token(db, user, request)

    return {
        "access_token": _create_token(
            user, timedelta(minutes=settings.access_token_expire_minutes)
        ),
        "token_type": "bearer",
        "refresh_token": new_refresh,
    }


@router.post("/logout", summary="Logout — revokes the presented refresh token")
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_session),
):
    """Revoke the presented refresh token server-side (if present)."""
    revoked = 0
    if credentials is not None:
        try:
            payload = jwt.decode(
                credentials.credentials,
                settings.secret_key,
                algorithms=[settings.algorithm],
            )
            if payload.get("type") == "refresh":
                token_hash = _hash_token(credentials.credentials)
                result = db.execute(
                    delete(UserSession).where(UserSession.refresh_token_hash == token_hash)
                )
                db.commit()
                revoked = result.rowcount or 0
        except JWTError:
            pass  # invalid token at logout is not an error — nothing to revoke

    return {"success": True, "message": "Logged out", "revoked_sessions": revoked}


@router.get("/me", summary="Get current authenticated user profile")
def get_me(current_user: User = Depends(get_current_user)):
    """Return the profile of the currently authenticated user."""
    return {
        "id": str(current_user.id),
        "username": current_user.username,
        "email": current_user.email,
    }

