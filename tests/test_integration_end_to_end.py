"""End-to-end integration tests.

Tests full workflows spanning multiple API endpoints and internal services.
"""
import pytest
from fastapi.testclient import TestClient
from app.db.session import get_db
from app.db.models.script import Script
from app.db.models.script_env import ScriptEnv
from app.db.models.script_tag import ScriptTag


def test_full_lifecycle_script_create_trigger_cancel(client, admin_token, mock_docker_exec, mock_loki):
    """Test complete script lifecycle: create, trigger, cancel, delete."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    # 1. Create script
    payload = {
        "name": "lifecycle-script",
        "description": "E2E test",
        "repo_url": "https://github.com/example/lifecycle.git",
        "branch": "main",
        "entrypoint": "main.py",
        "cron_schedule": None,
        "timeout_seconds": 600,
        "container_image": "python:3.11",
        "env": [{"key": "TOKEN", "value": "s3cr3t", "is_secret": True}],
        "tags": ["e2e"],
    }
    resp = client.post("/scripts/", json=payload, headers=headers)
    assert resp.status_code == 200
    script_id = resp.json()["id"]

    # 2. List scripts and find it
    resp = client.get("/scripts/", headers=headers)
    assert resp.status_code == 200
    assert any(s["id"] == script_id for s in resp.json()["items"])

    # 3. Trigger manual run
    resp = client.post(f"/scripts/{script_id}/trigger", headers=headers)
    assert resp.status_code == 200
    run_id = resp.json()["id"]
    assert resp.json()["status"] == "queued"

    # 4. Get run details
    resp = client.get(f"/runs/{run_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["status"] in {"queued", "running"}

    # 5. Cancel run
    resp = client.post(f"/runs/{run_id}/cancel", headers=headers)
    assert resp.status_code == 200

    # 6. Verify run is canceled
    resp = client.get(f"/runs/{run_id}", headers=headers)
    assert resp.json()["status"] == "canceled"

    # 7. Get logs (empty due to mock)
    resp = client.get(f"/logs/{run_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["logs"] == []

    # 8. Delete script
    resp = client.delete(f"/scripts/{script_id}", headers=headers)
    assert resp.status_code == 200

    # 9. Verify script gone
    resp = client.get(f"/scripts/{script_id}", headers=headers)
    assert resp.status_code == 404


def test_rbac_permissions_matrix(client, admin_token, operator_token, viewer_token):
    """Test RBAC enforcement across roles for key operations."""
    # Create a script as admin
    headers_admin = {"Authorization": f"Bearer {admin_token}"}
    payload = {
        "name": "rbac-test",
        "repo_url": "https://example.com/rbac.git",
        "entrypoint": "run.py",
        "timeout_seconds": 300,
        "container_image": "python:3.11",
    }
    resp = client.post("/scripts/", json=payload, headers=headers_admin)
    assert resp.status_code == 200
    script_id = resp.json()["id"]

    # Operator can trigger
    headers_operator = {"Authorization": f"Bearer {operator_token}"}
    resp = client.post(f"/scripts/{script_id}/trigger", headers=headers_operator)
    assert resp.status_code == 200

    # Viewer cannot trigger
    headers_viewer = {"Authorization": f"Bearer {viewer_token}"}
    resp = client.post(f"/scripts/{script_id}/trigger", headers=headers_viewer)
    assert resp.status_code == 403

    # Viewer can read runs
    resp = client.get(f"/scripts/{script_id}/runs", headers=headers_viewer)
    assert resp.status_code == 200

    # Operator cannot delete script
    resp = client.delete(f"/scripts/{script_id}", headers=headers_operator)
    assert resp.status_code == 403

    # Admin can delete
    resp = client.delete(f"/scripts/{script_id}", headers=headers_admin)
    assert resp.status_code == 200


def test_cron_scheduling_simulation(client, admin_token, mock_docker_exec, mock_loki):
    """Test that scripts with cron schedules are created correctly."""
    # Create script with cron
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = {
        "name": "cron-script",
        "repo_url": "https://example.com/cron.git",
        "entrypoint": "cron.py",
        "cron_schedule": "0 2 * * *",
        "timeout_seconds": 600,
        "container_image": "python:3.11",
    }
    resp = client.post("/scripts/", json=payload, headers=headers)
    assert resp.status_code == 200
    script_id = resp.json()["id"]

    # Simulate Beat trigger (via internal API, not exposed)
    # For integration, we manually trigger a cron-type run
    # This endpoint is internal; we test via service layer in unit tests
    # Here we just ensure script created successfully
    resp = client.get(f"/scripts/{script_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["cron_schedule"] == "0 2 * * *"

    # Cleanup
    client.delete(f"/scripts/{script_id}", headers=headers)
