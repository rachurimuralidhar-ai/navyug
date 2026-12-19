"""Initial schema — all core tables for Merge Empire."""

from alembic import op
import sqlalchemy as sa
import uuid as uuid_mod
from sqlalchemy.dialects import postgresql, sqlite

# revision identifiers, used by Alembic.
revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade(op):
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # ---------- users ----------
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), primary_key=True),
        sa.Column("email", sa.String(255), unique=True, nullable=False),
        sa.Column("hashed_password", sa.Text, nullable=False),
        sa.Column("username", sa.String(50), unique=True, nullable=False),
        sa.Column("avatar_url", sa.String(512), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default="now()", onupdate="now()", nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    # ---------- sessions ----------
    op.create_table(
        "sessions",
        sa.Column("id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), primary_key=True),
        sa.Column("user_id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), nullable=False),
        sa.Column("refresh_token_hash", sa.Text, nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])

    # ---------- game_states ----------
    op.create_table(
        "game_states",
        sa.Column("id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), primary_key=True),
        sa.Column("user_id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_resources", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("buildings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("inventory", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("upgrades", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("achievements", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("missions", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("friends", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default="now()", onupdate="now()", nullable=False),
    )
    op.create_index("ix_game_states_user_id", "game_states", ["user_id"])
    op.create_index("ix_game_states_last_seen_at", "game_states", ["last_seen_at"])

    # ---------- building_types ----------
    op.create_table(
        "building_types",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(50), unique=True, nullable=False),
        sa.Column("base_production", sa.Integer(), server_default="1", nullable=False),
        sa.Column("base_cost", sa.Integer(), server_default="100", nullable=False),
        sa.Column("cost_multiplier", sa.Float(), server_default="1.15", nullable=False),
        sa.Column("production_multiplier", sa.Float(), server_default="1.20", nullable=False),
        sa.Column("max_level", sa.Integer(), server_default="20", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
    )

    # ---------- upgrade_types ----------
    op.create_table(
        "upgrade_types",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(80), unique=True, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("cost", sa.Integer(), server_default="500", nullable=False),
        sa.Column("effect_type", sa.String(50), nullable=False),
        sa.Column("effect_value", sa.Float(), server_default="1.2", nullable=False),
        sa.Column("applies_to_building_types", postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
    )

    # ---------- achievement_types ----------
    op.create_table(
        "achievement_types",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(80), unique=True, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("requirement_type", sa.String(50), nullable=False),
        sa.Column("requirement_value", sa.Integer(), nullable=False),
        sa.Column("reward_gold", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reward_item_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
    )

    # ---------- mission_types ----------
    op.create_table(
        "mission_types",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(80), unique=True, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("reward_gold", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reward_item_id", sa.Integer(), nullable=True),
        sa.Column("requirement_type", sa.String(50), nullable=False),
        sa.Column("requirement_value", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
    )

    # ---------- friend_requests ----------
    op.create_table(
        "friend_requests",
        sa.Column("id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), primary_key=True),
        sa.Column("user_id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), nullable=False),
        sa.Column("target_user_id", postgresql.UUID().with_variant(uuid_mod.UUID, "sqlite"), nullable=False),
        sa.Column("status", sa.String(20), server_default="'pending'", nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_friend_requests_user_id", "friend_requests", ["user_id"])
    op.create_index("ix_friend_requests_target_user_id", "friend_requests", ["target_user_id"])


def downgrade(op):
    # Drop tables in reverse order (handle FKs if any)
    op.drop_table("friend_requests")
    op.drop_table("mission_types")
    op.drop_table("achievement_types")
    op.drop_table("upgrade_types")
    op.drop_table("building_types")
    op.drop_table("game_states")
    op.drop_index("ix_game_states_last_seen_at", "game_states")
    op.drop_index("ix_game_states_user_id", "game_states")
    op.drop_table("sessions")
    op.drop_index("ix_sessions_user_id", "sessions")
    op.drop_table("users")
    op.drop_index("ix_users_email", "users")
    op.drop_index("ix_users_username", "users")
