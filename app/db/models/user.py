"""User model representing application users.

Stores authentication and role information for RBAC.
"""
from sqlalchemy import Column, String, Boolean, DateTime, Index
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
import uuid


class User(Base):
    """Application user.

    Attributes:
        id: UUID primary key.
        email: Unique email address for login.
        password_hash: Bcrypt hash of the user password.
        full_name: Optional full name.
        role: RBAC role (admin, operator, viewer).
        is_active: Whether the user is active.
        created_at: Timestamp of creation.
        updated_at: Timestamp of last update.
    """
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    email = Column(String(320), unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    full_name = Column(String(255))
    role = Column(String(20), nullable=False, server_default="viewer", index=True)
    is_active = Column(Boolean, nullable=False, server_default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_users_role", "role"),
    )
