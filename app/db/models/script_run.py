"""ScriptRun model representing individual script executions.

Stores execution metadata, status, timing, and failure details.
"""
from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, Index, CheckConstraint, text
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid
from enum import Enum


class FailureCause(str, Enum):
    """Enum for script execution failure causes."""
    script_error = "script_error"
    timeout = "timeout"
    docker_error = "docker_error"
    repo_error = "repo_error"
    resource_limit = "resource_limit"
    security_violation = "security_violation"
    unknown = "unknown"


class ScriptRun(Base):
    """Execution record for a script.

    Attributes:
        id: UUID primary key.
        script_id: Foreign key to the associated script.
        trigger_type: manual or cron.
        triggered_by: User ID if manual trigger.
        status: Current execution status.
        created_at: Timestamp of creation.
        started_at: Timestamp when execution began.
        finished_at: Timestamp when execution ended.
        duration_seconds: Computed duration in seconds.
        exit_code: Process exit code.
        container_id: Docker container identifier.
        failure_cause: Categorized failure reason.
        retry_count: Number of retries attempted.
        max_retries: Maximum allowed retries.
        timeout_seconds: Timeout applied to this run.
        cron_schedule_snapshot: Cron expression at time of run.
        repo_url_snapshot: Repository URL used.
        branch_snapshot: Branch used.
        entrypoint_snapshot: Entrypoint used.
        container_image_snapshot: Image used.
        env_snapshot: JSON string of environment (non-secret values only).
        notes: Optional freeform notes.
    """
    __tablename__ = "script_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    script_id = Column(UUID(as_uuid=True), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True)
    trigger_type = Column(String(16), nullable=False, index=True)
    triggered_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    status = Column(String(20), nullable=False, index=True, server_default="queued")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    started_at = Column(DateTime(timezone=True))
    finished_at = Column(DateTime(timezone=True))
    duration_seconds = Column(Integer, server_default=text("EXTRACT(EPOCH FROM (finished_at - started_at))"), nullable=True)
    exit_code = Column(Integer)
    container_id = Column(String(128))
    failure_cause = Column(String(50))
    retry_count = Column(Integer, nullable=False, server_default=0)
    max_retries = Column(Integer, nullable=False, server_default=0)
    timeout_seconds = Column(Integer, nullable=False)
    cron_schedule_snapshot = Column(String(255))
    repo_url_snapshot = Column(String)
    branch_snapshot = Column(String(255))
    entrypoint_snapshot = Column(String(512))
    container_image_snapshot = Column(String(255))
    env_snapshot = Column(String)  # JSON string
    notes = Column(String)

    script = relationship("Script", back_populates="runs")
    trigger_user = relationship("User", foreign_keys=[triggered_by])

    __table_args__ = (
        Index("ix_script_runs_script_id_created_at", "script_id", "created_at"),
        Index("ix_script_runs_status", "status"),
        Index("ix_script_runs_trigger_type", "trigger_type"),
        Index("ix_script_runs_created_at", "created_at"),
        CheckConstraint("trigger_type IN ('manual','cron')", name="ck_script_runs_trigger_type"),
        CheckConstraint("status IN ('queued','running','succeeded','failed','canceled','timeout')", name="ck_script_runs_status"),
        CheckConstraint("retry_count >= 0", name="ck_script_runs_retry_count_nonneg"),
        CheckConstraint("max_retries >= 0", name="ck_script_runs_max_retries_nonneg"),
        CheckConstraint("failure_cause IS NULL OR failure_cause IN ('repo_error','docker_error','timeout','script_error','canceled','unknown','resource_limit','security_violation')", name="ck_script_runs_failure_cause"),
    )
