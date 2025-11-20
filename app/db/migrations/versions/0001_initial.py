"""Initial Alembic migration creating all tables.

Revision ID: 0001
Revises: 
Create Date: 2025-11-20 15:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all tables and indexes for the initial schema."""
    # Enable pgcrypto for UUID generation
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # users
    op.create_table("users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="viewer"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email")
    )
    op.create_index("ix_users_role", "users", ["role"], unique=False)

    # api_keys
    op.create_table("api_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("key_hash", sa.String(), nullable=False),
        sa.Column("prefix", sa.String(length=20), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("expires_at IS NULL OR expires_at > created_at", name="ck_api_keys_expires_after_created"),
        sa.UniqueConstraint("prefix", "key_hash")
    )
    op.create_index("ix_api_keys_prefix", "api_keys", ["prefix"], unique=False)
    op.create_index("ix_api_keys_user_id", "api_keys", ["user_id"], unique=False)

    # scripts
    op.create_table("scripts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("repo_url", sa.String(), nullable=False),
        sa.Column("branch", sa.String(length=255), nullable=False, server_default="main"),
        sa.Column("entrypoint", sa.String(length=512), nullable=False),
        sa.Column("cron_schedule", sa.String(length=255), nullable=True),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default=1800),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("timeout_seconds > 0 AND timeout_seconds <= 86400", name="ck_scripts_timeout_range"),
        sa.UniqueConstraint("name")
    )
    op.create_index("ix_scripts_cron_schedule", "scripts", ["cron_schedule"], unique=False)
    op.create_index("ix_scripts_enabled", "scripts", ["enabled"], unique=False)

    # script_env
    op.create_table("script_env",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("script_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("is_secret", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("script_id", "key")
    )
    op.create_index("ix_script_env_script_id", "script_env", ["script_id"], unique=False)

    # script_tags
    op.create_table("script_tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("script_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tag", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("script_id", "tag")
    )
    op.create_index("ix_script_tags_script_id_tag", "script_tags", ["script_id", "tag"], unique=False)
    op.create_index("ix_script_tags_tag", "script_tags", ["tag"], unique=False)

    # script_runs
    op.create_table("script_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("script_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("trigger_type", sa.String(length=16), nullable=False),
        sa.Column("triggered_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True, server_default=sa.text("EXTRACT(EPOCH FROM (finished_at - started_at))")),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("container_id", sa.String(length=128), nullable=True),
        sa.Column("failure_cause", sa.String(length=50), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=0),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default=0),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("cron_schedule_snapshot", sa.String(length=255), nullable=True),
        sa.Column("repo_url_snapshot", sa.String(), nullable=True),
        sa.Column("branch_snapshot", sa.String(length=255), nullable=True),
        sa.Column("entrypoint_snapshot", sa.String(length=512), nullable=True),
        sa.Column("container_image_snapshot", sa.String(length=255), nullable=True),
        sa.Column("env_snapshot", sa.String(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["triggered_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("failure_cause IS NULL OR failure_cause IN ('repo_error','docker_error','timeout','script_error','canceled','unknown')", name="ck_script_runs_failure_cause"),
        sa.CheckConstraint("max_retries >= 0", name="ck_script_runs_max_retries_nonneg"),
        sa.CheckConstraint("retry_count >= 0", name="ck_script_runs_retry_count_nonneg"),
        sa.CheckConstraint("status IN ('queued','running','succeeded','failed','canceled','timeout')", name="ck_script_runs_status"),
        sa.CheckConstraint("trigger_type IN ('manual','cron')", name="ck_script_runs_trigger_type")
    )
    op.create_index("ix_script_runs_created_at", "script_runs", ["created_at"], unique=False)
    op.create_index("ix_script_runs_script_id_created_at", "script_runs", ["script_id", "created_at"], unique=False)
    op.create_index("ix_script_runs_status", "script_runs", ["status"], unique=False)
    op.create_index("ix_script_runs_trigger_type", "script_runs", ["trigger_type"], unique=False)

    # audit_log
    op.create_table("audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_api_key_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("metadata", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["actor_api_key_id"], ["api_keys.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_audit_log_action", "audit_log", ["action"], unique=False)
    op.create_index("ix_audit_log_actor_user_id_created_at", "audit_log", ["actor_user_id", "created_at"], unique=False)
    op.create_index("ix_audit_log_resource_type_id", "audit_log", ["resource_type", "resource_id"], unique=False)


def downgrade() -> None:
    """Drop all tables and extensions created in the upgrade."""
    op.drop_table("audit_log")
    op.drop_table("script_runs")
    op.drop_table("script_tags")
    op.drop_table("script_env")
    op.drop_table("scripts")
    op.drop_table("api_keys")
    op.drop_table("users")
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
