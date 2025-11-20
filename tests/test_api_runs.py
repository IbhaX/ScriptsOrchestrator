"""Unit tests for runs API endpoints.

Validates run triggering, listing, retrieval, and cancellation with RBAC.
"""
import pytest
from fastapi.testclient import TestClient


def test_trigger_script_as_operator(client, script, operator_token, mock_docker_exec, mock_loki):
    """Test that operators can trigger manual runs."""
    headers = {"Authorization": f"Bearer {operator_token}"}
    resp = client.post(f"/scripts/{script.id}/trigger", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["script_id"] == str(script.id)
    assert data["trigger_type"] == "manual"


def test_trigger_script_as_viewer_forbidden(client, script, viewer_token):
    """Test that viewers cannot trigger runs (403)."""
    headers = {"Authorization": f"Bearer {viewer_token}"}
    resp = client.post(f"/scripts/{script.id}/trigger", headers=headers)
    assert resp.status_code == 403


def test_trigger_script_with_overrides(client, script, operator_token, mock_docker_exec, mock_loki):
    """Test triggering a run with parameter overrides."""
    headers = {"Authorization": f"Bearer {operator_token}"}
    payload = {"timeout_seconds": 300, "branch": "feat", "env_overrides": [{"key": "MODE", "value": "test", "is_secret": False}]}
    resp = client.post(f"/scripts/{script.id}/trigger", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["timeout_seconds"] == 300


def test_list_script_runs(client, script, script_run, admin_token):
    """Test listing runs for a specific script."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get(f"/scripts/{script.id}/runs", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert any(r["id"] == str(script_run.id) for r in data["items"])


def test_get_run(client, script_run, admin_token):
    """Test retrieving a run by ID."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get(f"/runs/{script_run.id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == str(script_run.id)


def test_cancel_run(client, script_run, admin_token):
    """Test canceling a run."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.post(f"/runs/{script_run.id}/cancel", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["detail"] == "Run canceled"


def test_cancel_nonexistent_run(client, admin_token):
    """Test canceling a non-existent run returns 404."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.post("/runs/00000000-0000-0000-0000-000000000000/cancel", headers=headers)
    assert resp.status_code == 404
