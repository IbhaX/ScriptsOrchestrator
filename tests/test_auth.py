"""Unit tests for authentication utilities.

Validates JWT creation/verification and dependency-based user extraction.
"""
import pytest
from fastapi import HTTPException
from app.auth.jwt import create_access_token, verify_token
from app.auth.deps import get_current_user_from_token, get_current_user_from_api_key
from app.db.models.user import User
from app.db.models.api_key import APIKey
from app.config import settings


def test_create_and_verify_token():
    """Test that a JWT can be created and successfully verified."""
    data = {"sub": "user-uuid", "role": "admin"}
    token = create_access_token(data)
    payload = verify_token(token)
    assert payload["sub"] == "user-uuid"
    assert payload["role"] == "admin"


def test_verify_invalid_token():
    """Test that an invalid token returns None."""
    assert verify_token("invalid") is None


def test_get_current_user_from_token_success(session, admin_user):
    """Test successful user extraction from a valid JWT."""
    token = create_access_token(data={"sub": str(admin_user.id), "role": admin_user.role})
    credentials = type("Creds", (), {"credentials": token})()
    user = get_current_user_from_token(credentials, session)
    assert user.id == admin_user.id


def test_get_current_user_from_token_invalid(session):
    """Test that an invalid JWT raises HTTPException."""
    credentials = type("Creds", (), {"credentials": "bad"})()
    with pytest.raises(HTTPException) as exc:
        get_current_user_from_token(credentials, session)
    assert exc.value.status_code == 401


def test_get_current_user_from_api_key_success(session, admin_user):
    """Test successful user extraction from a valid API key."""
    # Create API key (hashing omitted for test)
    key = APIKey(
        user_id=admin_user.id,
        name="test-key",
        key_hash="dummy_hash",
        prefix=settings.API_KEY_PREFIX + "abcd1234",
    )
    session.add(key)
    session.commit()
    token = settings.API_KEY_PREFIX + "abcd1234"
    credentials = type("Creds", (), {"credentials": token})()
    user = get_current_user_from_api_key(credentials, session)
    assert user.id == admin_user.id


def test_get_current_user_from_api_key_invalid_format(session):
    """Test that an incorrectly formatted API key raises HTTPException."""
    token = "invalidformat"
    credentials = type("Creds", (), {"credentials": token})()
    with pytest.raises(HTTPException) as exc:
        get_current_user_from_api_key(credentials, session)
    assert exc.value.status_code == 401
