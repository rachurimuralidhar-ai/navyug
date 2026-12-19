"""SQLAlchemy 2.0 compatible database layer — portable across SQLite/PostgreSQL."""
import uuid as uuid_mod
import datetime
from datetime import timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    JSON,
    Index,
    event,
    create_engine,
    select,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    sessionmaker,
    Session,
)

# ============================================================
# Base class — supports both async and sync sessionmakers
# ============================================================

class Base(DeclarativeBase):
    """Declarative base for SQLAlchemy 2.x."""

    pass


# ============================================================
# Model definitions
# ============================================================

def _utcnow():
    """Timezone-aware UTC now — portable default for timestamp columns."""
    return datetime.datetime.now(timezone.utc)


class User(Base):
    """User account — password hash, profile data."""
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid_mod.uuid4())
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True, default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    __table_args__ = (
        Index("ix_users_email", "email", unique=True),
        Index("ix_users_username", "username", unique=True),
    )


# ============================================================
# Engine + Session factories
# ============================================================

def init_engine(database_url: str, echo: bool = False):
    """Create a SQLAlchemy engine, configured for production."""
    # For SQLite, limit pool args that don't apply
    if database_url.startswith("sqlite"):
        engine = create_engine(
            database_url,
            echo=echo,
            future=True,
            pool_pre_ping=True,
            pool_size=5,
            pool_recycle=3600,
        )
    else:
        engine = create_engine(
            database_url,
            echo=echo,
            future=True,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
            pool_recycle=3600,
        )
    return engine


def init_sessionmaker(engine):
    """Create a sessionmaker bound to the given engine."""
    return sessionmaker(engine, class_=Session, expire_on_commit=False)


from app.core.config import settings

# Global engine and sessionmaker
engine = init_engine(settings.database_url)
SessionLocal = init_sessionmaker(engine)

def get_session():
    """Dependency for getting a database session."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()

# Alias for compatibility if needed
get_db = get_session

class UserSession(Base):
    """Refresh token session row — used if refresh tokens are stored in DB."""
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid_mod.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), nullable=False
    )  # FK → users.id
    refresh_token_hash: Mapped[str] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)

    __table_args__ = (
        Index("ix_sessions_user_id", "user_id"),
    )


class GameState(Base):
    """Versioned player save state — authoritative source of truth."""
    __tablename__ = "game_states"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid_mod.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), nullable=False
    )  # FK → users.id
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    last_seen_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    total_resources: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    buildings: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    inventory: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    upgrades: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    achievements: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    missions: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    friends: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    __table_args__ = (
        Index("ix_game_states_user_id", "user_id"),
        Index("ix_game_states_last_seen_at", "last_seen_at"),
    )


class BuildingType(Base):
    """Building catalog — templates, base costs, production rates."""
    __tablename__ = "building_types"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    produces_resource: Mapped[str] = mapped_column(String(30), nullable=False, default="gold")
    base_production: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    base_cost: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    cost_multiplier: Mapped[float] = mapped_column(
        default=1.15, nullable=False
    )  # each level costs base * mult^(N-1)
    production_multiplier: Mapped[float] = mapped_column(
        default=1.20, nullable=False
    )  # each level produces base * mult^(N-1)
    max_level: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class UpgradeType(Base):
    """Upgrade catalog — one-time purchases."""
    __tablename__ = "upgrade_types"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    cost: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    effect_type: Mapped[str] = mapped_column(String(50), nullable=False)
    effect_value: Mapped[float] = mapped_column(default=1.2, nullable=False)
    applies_to_building_types: Mapped[str | None] = mapped_column(
        default=None, nullable=True
    )  # e.g. ["miner", "factory"]


class AchievementType(Base):
    """Achievement catalog."""
    __tablename__ = "achievement_types"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    requirement_type: Mapped[str] = mapped_column(String(50), nullable=False)
    requirement_value: Mapped[int] = mapped_column(Integer, nullable=False)
    reward_gold: Mapped[int] = mapped_column(default=0, nullable=False)
    reward_item_id: Mapped[int] = mapped_column(default=None, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)


class MissionType(Base):
    """Mission catalog — daily/weekly."""
    __tablename__ = "mission_types"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    reward_gold: Mapped[int] = mapped_column(default=0, nullable=False)
    reward_item_id: Mapped[int] = mapped_column(default=None, nullable=True)
    requirement_type: Mapped[str] = mapped_column(String(50), nullable=False)
    requirement_value: Mapped[int] = mapped_column(default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)


class FriendRequest(Base):
    """Pending/accepted friend request edge (requester → target)."""
    __tablename__ = "friend_requests"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid_mod.uuid4())
    )
    requester_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_friend_requests_requester_id", "requester_id"),
        Index("ix_friend_requests_target_id", "target_id"),
    )


# ============================================================
# Engine + Session factories
# ============================================================

def init_engine(database_url: str, echo: bool = False):
    """Create a SQLAlchemy engine, configured for production."""
    # For SQLite, limit pool args that don't apply
    if database_url.startswith("sqlite"):
        engine = create_engine(
            database_url,
            echo=echo,
            future=True,
            pool_pre_ping=True,
            pool_size=5,
            pool_recycle=3600,
        )
    else:
        engine = create_engine(
            database_url,
            echo=echo,
            future=True,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
            pool_recycle=3600,
        )
    return engine


def init_sessionmaker(engine):
    """Create a sessionmaker bound to the given engine."""
    return sessionmaker(engine, class_=Session, expire_on_commit=False)


# ============================================================
# Migrations & bootstrap
# ============================================================

def bootstrap_tables(engine, base):
    """Create all tables defined in `base` — for initial setup / tests."""
    base.metadata.create_all(engine)


STARTER_RESOURCES = {"gold": 100, "wood": 0, "stone": 0, "iron": 0, "gems": 0}


def get_or_create_state(db: Session, user_id: str) -> "GameState":
    """Fetch the player's GameState, bootstrapping a fresh one on first access.

    A brand-new state starts with starter resources so the player can buy
    their first building without any prior bootstrap call.
    """
    state = db.execute(
        select(GameState).where(GameState.user_id == user_id)
    ).scalar_one_or_none()

    if state is None:
        state = GameState(
            user_id=user_id,
            version=1,
            last_seen_at=_utcnow(),
            total_resources=dict(STARTER_RESOURCES),
            buildings=[],
            inventory={},
            upgrades={},
            achievements=[],
            missions={},
            friends=[],
        )
        db.add(state)
        db.commit()
        db.refresh(state)

    return state


def ensure_catalog_rows(db: Session) -> None:
    """Seed building/upgrade/mission/achievement catalogs once. Safe to call on every request."""
    if db.execute(select(BuildingType).limit(1)).scalar_one_or_none() is None:
        db.add_all([
            BuildingType(
                name="gold_mine",
                produces_resource="gold",
                base_production=1,
                base_cost=50,
                cost_multiplier=1.15,
                production_multiplier=1.20,
                max_level=20,
            ),
            BuildingType(
                name="lumber_mill",
                produces_resource="gold",
                base_production=2,
                base_cost=100,
                cost_multiplier=1.15,
                production_multiplier=1.20,
                max_level=20,
            ),
            BuildingType(
                name="stone_quarry",
                produces_resource="gold",
                base_production=5,
                base_cost=250,
                cost_multiplier=1.15,
                production_multiplier=1.20,
                max_level=20,
            ),
            BuildingType(
                name="factory",
                produces_resource="gold",
                base_production=15,
                base_cost=1000,
                cost_multiplier=1.15,
                production_multiplier=1.20,
                max_level=20,
            ),
            BuildingType(
                name="bank",
                produces_resource="gold",
                base_production=50,
                base_cost=5000,
                cost_multiplier=1.15,
                production_multiplier=1.20,
                max_level=20,
            ),
        ])
    if db.execute(select(UpgradeType).limit(1)).scalar_one_or_none() is None:
        db.add(UpgradeType(
            name="sharper_axes",
            description="+20% production from all buildings",
            cost=50,
            effect_type="production_multiplier",
            effect_value=1.2,
        ))
    if db.execute(select(MissionType).limit(1)).scalar_one_or_none() is None:
        db.add_all([
            MissionType(
                name="daily_gold",
                description="Earn 500 gold",
                requirement_type="gold_total",
                requirement_value=500,
                reward_gold=100,
                is_active=True,
            ),
            MissionType(
                name="weekly_gold",
                description="Earn 5000 gold",
                requirement_type="gold_total",
                requirement_value=5000,
                reward_gold=1000,
                is_active=True,
            ),
        ])
    if db.execute(select(AchievementType).limit(1)).scalar_one_or_none() is None:
        db.add_all([
            AchievementType(
                name="rich_tycoon",
                description="Earn 10,000 gold",
                requirement_type="gold_total",
                requirement_value=10000,
                reward_gold=500,
                is_active=True,
            ),
            AchievementType(
                name="first_gold",
                description="Earn your first 100 gold",
                requirement_type="gold_total",
                requirement_value=100,
                reward_gold=50,
                is_active=True,
            ),
            AchievementType(
                name="builder",
                description="Build 10 buildings",
                requirement_type="buildings",
                requirement_value=10,
                reward_gold=200,
                is_active=True,
            ),
            AchievementType(
                name="starter",
                description="Welcome reward",
                requirement_type="gold_total",
                requirement_value=0,
                reward_gold=50,
                is_active=True,
            ),
        ])
    db.commit()


def load_catalog_dicts(db: Session) -> tuple[dict[str, dict], dict[str, dict]]:
    """Load building + upgrade catalogs as plain dicts for economy functions."""
    buildings = {
        bt.name: {
            "base_production": bt.base_production,
            "production_multiplier": bt.production_multiplier,
            "produces_resource": bt.produces_resource,
        }
        for bt in db.execute(select(BuildingType)).scalars()
    }
    upgrades = {
        ut.id: {
            "effect_type": ut.effect_type,
            "effect_value": ut.effect_value,
        }
        for ut in db.execute(select(UpgradeType)).scalars()
    }
    return buildings, upgrades

