"""ScriptTag model for categorizing scripts.

Stores simple string tags associated with scripts.
"""
from sqlalchemy import Column, String, DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid


class ScriptTag(Base):
    """Tag associated with a script.

    Attributes:
        id: UUID primary key.
        script_id: Foreign key to the associated script.
        tag: Tag string.
    """
    __tablename__ = "script_tags"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    script_id = Column(UUID(as_uuid=True), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True)
    tag = Column(String(64), nullable=False)

    script = relationship("Script", back_populates="tags")

    __table_args__ = (
        UniqueConstraint("script_id", "tag", name="uq_script_tags_script_tag"),
        Index("ix_script_tags_tag", "tag"),
        Index("ix_script_tags_script_id_tag", "script_id", "tag"),
    )
