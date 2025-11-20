"""Unit tests for authentication API endpoints.

Validates login, registration, user management, and RBAC enforcement.
"""
import pytest
from fastapi.testclient import TestClient


def test_login_success(client, admin_user):
    """Test successful login returns JWT token."""
    # Mock password check for test
    with pytest.MonkeyPatch().context() as m:
        m.setattr("app.api.routes_auth.verify_password", lambda p, h: True)
        resp = client.post(
            "/auth/login",
            json={"email": admin_user.email, "password": "any"},
        )
        assert resp.status_code == 200
        assert "access_token" in resp.json()
        assert resp.json()["token_type"] == "bearer"


def test_login_invalid_credentials(client):
    """Test that invalid credentials return 401."""
    with pytest.MonkeyPatch().context() as m:
        m.setattr("app.api.routes_auth.verify_password", lambda p, h: False)
        resp = client.post(
            "/auth/login",
            json={"email=": "bad@example.com", "password": "bad"},
        )
        assert resp.status_code == 401


def test_register_new_user(client):
    """Test user registration creates a viewer role by default."""
    resp = client.post(
        "/auth/register",
        json={"email": "new@example.com", "password": "pw", "full_name": "New"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "new@example.com"
    assert data["role"] == "viewer"  # default


def test_register_duplicate_email(client, admin_user):
    """Test that registering an existing email returns 409."""
    resp = client.post(
        "/auth/register",
        json={"email": admin_user.email, "password": "pw"},
    )
    assert resp.status_code == 409


def test_me_endpoint(client, admin_token):
    """Test /auth/me returns current user info."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/auth/me", headers=headers)
    assert resp.status_code == 200
    assert "email" in resp.json()


def test_create_user_by_admin(client, admin_token):
    """Test that admins can create users with explicit role."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.post(
        "/auth/users",
        json={"email": "operator2@example.com", "password": "pw", "role": "operator"},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "operator"


def test_create_user_by_operator_forbidden(client, operator_token):
    """Test that operators cannot create users (403)."""
    headers = {"Authorization": f"Bearer {operator_token}"}
    resp = client.post(
        "/auth/users",
        json={"email": "bad@example.com", "password": "pw"},
        headers=headers,
    )
    assert resp.status_code == 403
