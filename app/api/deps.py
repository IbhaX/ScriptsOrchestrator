"""FastAPI dependencies and utilities for the API layer.

Provides helpers for pagination and user extraction.
"""
from fastapi import Depends, Query
from sqlalchemy.orm import Session
from typing import Optional, Dict
from app.db.session import get_db
from app.auth.deps import get_current_user
from app.db.models.user import User


def get_current_user_role(role: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """Dependency to retrieve the current user (alias for get_current_user)."""
    return role


def pagination_params(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
) -> Dict[str, int]:
    """Common pagination query parameters.

    Args:
        page: Page number (1-indexed).
        page_size: Items per page.

    Returns:
        Dict with page and page_size.
    """
    return {"page": page, "page_size": page_size}
