"""AuditLog model for tracking mutations.

Records all changes to resources for compliance and debugging.
"""
from sqlalchemy import Column, String, DateTime, ForeignKey, Index
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid


class AuditLog(Base):
    """Audit entry for a mutation event.

    Attributes:
        id: UUID primary key.
        actor_user_id: User ID who performed the action.
        actor_api_key_id: API key ID used for the action.
        action: Action name (e.g., script.create).
        resource_type: Type of resource affected.
        resource_id: UUID of the affected resource.
        metadata: JSON payload with details.
        created_at: Timestamp of the event.
    """
    __tablename__ = "audit_log"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    actor_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    actor_api_key_id = Column(UUID(as_uuid=True), ForeignKey("api_keys.id", ondelete="SET NULL"))
    action = Column(String(64), nullable=False, index=True)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(UUID(as_uuid=True))
    metadata = Column(String)  # JSON
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    actor_user = relationship("User", foreign_keys=[actor_user_id])
    actor_api_key = relationship("APIKey", foreign_keys=[actor_api_key_id])

    __table_args__ = (
        Index("ix_audit_log_resource_type_id", "resource_type", "resource_id"),
        Index("ix_audit_log_actor_user_id_created_at", "actor_user_id", "created_at"),
        Index("ix_audit_log_action", "action"),
    )
