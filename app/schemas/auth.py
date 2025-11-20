"""Authentication-related schemas.

Defines request/response models for login, user registration, and user management.
"""
from pydantic import BaseModel, EmailStr
from typing import Optional


class LoginRequest(BaseModel):
    """Request payload for user login.

    Attributes:
        email: User email address.
        password: Plain-text password.
    """
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    """Response payload after successful login.

    Attributes:
        access_token: JWT access token.
        token_type: Token type (fixed to 'bearer').
    """
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    """Request payload for creating a new user.

    Attributes:
        email: User email address.
        password: Plain-text password.
        full_name: Optional full name.
        role: Role assigned to the user (defaults to viewer).
    """
    email: EmailStr
    password: str
    full_name: Optional[str] = None
    role: Optional[str] = "viewer"


class UserUpdate(BaseModel):
    """Request payload for updating an existing user.

    Attributes:
        full_name: Optional new full name.
        role: Optional new role.
        is_active: Optional active status.
    """
    full_name: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None


class UserRead(BaseModel):
    """Response payload for user data.

    Attributes:
        id: User UUID.
        email: User email.
        full_name: Full name if set.
        role: Assigned role.
        is_active: Active status.
        created_at: Timestamp of creation.
        updated_at: Timestamp of last update.
    """
    id: str
    email: str
    full_name: Optional[str] = None
    role: str
    is_active: bool
    created_at: str
    updated_at: Optional[str] = None
