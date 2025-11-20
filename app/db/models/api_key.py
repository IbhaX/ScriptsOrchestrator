"""APIKey model for programmatic authentication.

Stores hashed API keys with optional expiration and usage tracking.
"""
from sqlalchemy import Column, String, DateTime, ForeignKey, Index, CheckConstraint
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid


class APIKey(Base):
    """API key for programmatic access.

    Attributes:
        id: UUID primary key.
        user_id: Foreign key to the owning user.
        name: Human-readable name for the key.
        key_hash: Hashed value of the full key.
        prefix: Short prefix for fast lookup.
        last_used_at: Timestamp of last usage.
        expires_at: Optional expiration timestamp.
        created_at: Timestamp of creation.
    """
    __tablename__ = "api_keys"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    key_hash = Column(String, nullable=False)
    prefix = Column(String(20), nullable=False, index=True)
    last_used_at = Column(DateTime(timezone=True))
    expires_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="api_keys")

    __table_args__ = (
        Index("ix_api_keys_user_id", "user_id"),
        Index("ix_api_keys_prefix", "prefix"),
        CheckConstraint("expires_at IS NULL OR expires_at > created_at", name="ck_api_keys_expires_after_created"),
    )
