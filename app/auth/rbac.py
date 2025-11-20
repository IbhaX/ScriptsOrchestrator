"""Role-based access control (RBAC) utilities.

Defines roles, permission sets, and FastAPI dependencies for authorization.
"""
from enum import Enum
from typing import Callable, List
from fastapi import HTTPException, status, Depends
from app.db.session import get_db
from app.db.models.user import User
from sqlalchemy.orm import Session


class Role(str, Enum):
    """RBAC roles."""
    admin = "admin"
    operator = "operator"
    viewer = "viewer"


ROLE_PERMISSIONS = {
    Role.admin: ["*"],
    Role.operator: ["scripts.*", "runs.*", "logs.*"],
    Role.viewer: ["scripts:read", "runs:read", "logs:read"],
}


def require_role(required_role: Role) -> Callable[[User], User]:
    """FastAPI dependency to require a specific role or higher.

    Args:
        required_role: Minimum role required.

    Returns:
        Dependency function that validates role.
    """
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in {Role.admin.value, required_role.value}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return role_checker


def require_permission(permission: str) -> Callable[[User], User]:
    """FastAPI dependency to require a specific permission.

    Args:
        permission: Permission string (e.g., 'scripts:create').

    Returns:
        Dependency function that validates permission.
    """
    def permission_checker(current_user: User = Depends(get_current_user)) -> User:
        user_role = Role(current_user.role)
        allowed = ROLE_PERMISSIONS.get(user_role, [])
        if "*" not in allowed and permission not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return permission_checker


# Placeholder; actual get_current_user imported later to avoid circular import
def get_current_user(db: Session = Depends(get_db)) -> User:
    """Placeholder to satisfy linter; actual implementation in deps.py."""
    pass
