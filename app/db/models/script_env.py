"""ScriptEnv model for environment variables.

Stores key/value pairs for scripts, with optional secret flag.
"""
from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid


class ScriptEnv(Base):
    """Environment variable for a script.

    Attributes:
        id: UUID primary key.
        script_id: Foreign key to the associated script.
        key: Environment variable name.
        value: Value (encrypted if secret).
        is_secret: Whether the value should be masked.
        created_at: Timestamp of creation.
    """
    __tablename__ = "script_env"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    script_id = Column(UUID(as_uuid=True), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(255), nullable=False)
    value = Column(String, nullable=False)
    is_secret = Column(Boolean, nullable=False, server_default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    script = relationship("Script", back_populates="envs")

    __table_args__ = (
        UniqueConstraint("script_id", "key", name="uq_script_env_script_key"),
        Index("ix_script_env_script_id", "script_id"),
    )
