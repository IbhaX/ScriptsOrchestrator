"""Pydantic schemas for request/response models.

Provides common base classes and generic pagination wrapper.
"""
from pydantic import BaseModel, ConfigDict
from typing import Generic, TypeVar, List, Optional
from datetime import datetime

T = TypeVar("T")


class BaseSchema(BaseModel):
    """Base schema with from_attributes mode enabled."""
    model_config = ConfigDict(from_attributes=True)


class TimestampedSchema(BaseSchema):
    """Base schema including created_at and updated_at timestamps."""
    created_at: datetime
    updated_at: Optional[datetime] = None


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response wrapper.

    Attributes:
        items: List of items of type T.
        total: Total number of items.
        page: Current page number.
        page_size: Number of items per page.
    """
    items: List[T]
    total: int
    page: int
    page_size: int
