"""Script model defining executable scripts.

Stores script metadata, repository info, cron schedule, and execution settings.
"""
from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, Index, CheckConstraint, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid


class Script(Base):
    """Executable script definition.

    Attributes:
        id: UUID primary key.
        name: Human-readable unique name.
        description: Optional description.
        repo_url: Git repository URL.
        branch: Git branch to checkout.
        entrypoint: Python entrypoint path within repo.
        cron_schedule: Optional cron expression for scheduling.
        timeout_seconds: Maximum runtime in seconds.
        enabled: Whether the script is active.
        created_by: User ID of creator.
        updated_by: User ID of last updater.
        created_at: Timestamp of creation.
        updated_at: Timestamp of last update.
    """
    __tablename__ = "scripts"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    name = Column(String(255), nullable=False)
    description = Column(String)
    repo_url = Column(String, nullable=False)
    branch = Column(String(255), nullable=False, server_default="main")
    entrypoint = Column(String(512), nullable=False)
    cron_schedule = Column(String(255))
    timeout_seconds = Column(Integer, nullable=False, server_default=1800)
    enabled = Column(Boolean, nullable=False, server_default=True, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    creator = relationship("User", foreign_keys=[created_by], back_populates="scripts_created")
    updater = relationship("User", foreign_keys=[updated_by])
    envs = relationship("ScriptEnv", cascade="all, delete-orphan", back_populates="script")
    tags = relationship("ScriptTag", cascade="all, delete-orphan", back_populates="script")
    runs = relationship("ScriptRun", cascade="all, delete-orphan", back_populates="script")

    __table_args__ = (
        UniqueConstraint("name", name="uq_scripts_name"),
        Index("ix_scripts_enabled", "enabled"),
        Index("ix_scripts_cron_schedule", "cron_schedule"),
        CheckConstraint("timeout_seconds > 0 AND timeout_seconds <= 86400", name="ck_scripts_timeout_range"),
    )
