"""Unit tests for admin API endpoints.

Validates admin-only metrics, health, and error reports.
"""
import pytest
from fastapi.testclient import TestClient


def test_admin_overview(client, admin_token):
    """Test admin overview returns system metrics."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/admin/metrics/overview", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "total_scripts" in data
    assert "enabled_scripts" in data
    assert "runs_last_24h" in data
    assert isinstance(data["runs_last_24h"]["total"], int)


def test_admin_scripts_health(client, script, admin_token):
    """Test admin scripts health endpoint includes the script."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/admin/scripts/health", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert any(item["id"] == str(script.id) for item in data)


def test_admin_top_errors(client, script, admin_token):
    """Test admin top errors returns a list."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/admin/errors?days=7&limit=5", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)


def test_admin_endpoints_forbidden_for_operator(client, operator_token):
    """Test that operators cannot access admin endpoints (403)."""
    headers = {"Authorization": f"Bearer {operator_token}"}
    for endpoint in [
        "/admin/metrics/overview",
        "/admin/scripts/health",
        "/admin/errors",
    ]:
        resp = client.get(endpoint, headers=headers)
        assert resp.status_code == 403


def test_admin_endpoints_forbidden_for_viewer(client, viewer_token):
    """Test that viewers cannot access admin endpoints (403)."""
    headers = {"Authorization": f"Bearer {viewer_token}"}
    for endpoint in [
        "/admin/metrics/overview",
        "/admin/scripts/health",
        "/admin/errors",
    ]:
        resp = client.get(endpoint, headers=headers)
        assert resp.status_code == 403
