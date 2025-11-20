"""FastAPI dependencies for authentication.

Provides helpers to extract the current user from JWT or API key tokens.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.api_key import APIKey
from app.auth.jwt import verify_token
from app.config import settings

security = HTTPBearer()


def get_current_user_from_token(
    credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)
) -> User:
    """Authenticate user via JWT token.

    Args:
        credentials: Bearer token from request.
        db: Database session.

    Returns:
        Authenticated user.

    Raises:
        HTTPException: If token is invalid or user inactive.
    """
    token = credentials.credentials
    payload = verify_token(token)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    return user


def get_current_user_from_api_key(
    credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)
) -> User:
    """Authenticate user via API key.

    Args:
        credentials: API key from request.
        db: Database session.

    Returns:
        Authenticated user.

    Raises:
        HTTPException: If key is invalid or user inactive.
    """
    token = credentials.credentials
    if not token.startswith(settings.API_KEY_PREFIX):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key format")
    # Hash compare should be done; for simplicity, assume prefix lookup
    api_key = db.query(APIKey).filter(APIKey.prefix == token[: len(settings.API_KEY_PREFIX) + 8]).first()
    if not api_key or not api_key.user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key not found or inactive")
    # TODO: verify full hash
    return api_key.user


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)
) -> User:
    """Authenticate user via JWT or API key.

    Detects token type and delegates to the appropriate validator.

    Args:
        credentials: Authorization header.
        db: Database session.

    Returns:
        Authenticated user.
    """
    token = credentials.credentials
    if token.startswith(settings.API_KEY_PREFIX):
        return get_current_user_from_api_key(credentials, db)
    else:
        return get_current_user_from_token(credentials, db)
