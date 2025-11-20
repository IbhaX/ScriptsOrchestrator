"""Unit tests for scripts API endpoints.

Validates CRUD operations, RBAC enforcement, and pagination.
"""
import pytest
from fastapi.testclient import TestClient


def test_create_script_as_admin(client, admin_token):
    """Test that admins can create scripts with env and tags."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = {
        "name": "new-script",
        "description": "desc",
        "repo_url": "https://example.com/repo.git",
        "branch": "main",
        "entrypoint": "run.py",
        "cron_schedule": "0 2 * * *",
        "timeout_seconds": 1800,
        "container_image": "python:3.11",
        "env": [{"key": "TOKEN", "value": "secret", "is_secret": True}],
        "tags": ["batch"],
    }
    resp = client.post("/scripts/", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "new-script"
    assert any(e["key"] == "TOKEN" and e["value"] == "***" for e in data["env"])
    assert data["tags"] == ["batch"]


def test_create_script_as_viewer_forbidden(client, viewer_token):
    """Test that viewers cannot create scripts (403)."""
    headers = {"Authorization": f"Bearer {viewer_token}"}
    payload = {
        "name": "bad",
        "repo_url": "https://example.com/repo.git",
        "entrypoint": "run.py",
        "timeout_seconds": 1800,
        "container_image": "python:3.11",
    }
    resp = client.post("/scripts/", json=payload, headers=headers)
    assert resp.status_code == 403


def test_list_scripts(client, script, admin_token):
    """Test listing scripts with pagination."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/scripts/", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert any(s["id"] == str(script.id) for s in data["items"])


def test_list_scripts_with_filters(client, admin_user, admin_token):
    """Test filtering scripts by tag."""
    # Create another script with tag
    headers = {"Authorization": f"Bearer {admin_token}"}
    client.post(
        "/scripts/",
        json={
            "name": "tagged",
            "repo_url=": "https://example.com/t.git",
            "entrypoint": "t.py",
            "timeout_seconds": 600,
            "container_image": "python:3.11",
            "tags": ["test"],
        },
        headers=headers,
    )
    resp = client.get("/scripts/?tag=test", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert all("test" in s["tags"] for s in data["items"])


def test_get_script(client, script, admin_token):
    """Test retrieving a script by ID."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get(f"/scripts/{script.id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == str(script.id)


def test_update_script(client, script, admin_token):
    """Test partial update of a script."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = {"description": "updated", "enabled": False}
    resp = client.put(f"/scripts/{script.id}", json=payload, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["description"] == "updated"
    assert resp.json()["enabled"] is False


def test_delete_script(client, script, admin_token):
    """Test script deletion and subsequent 404."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.delete(f"/scripts/{script.id}", headers=headers)
    assert resp.status_code == 200
    # Verify deletion
    resp2 = client.get(f"/scripts/{script.id}", headers=headers)
    assert resp2.status_code == 404
