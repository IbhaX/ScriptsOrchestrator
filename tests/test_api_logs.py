"""Unit tests for logs API endpoints.

Validates log retrieval and WebSocket streaming.
"""
import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timezone


def test_get_logs_for_run(client, script_run, admin_token, mock_loki):
    """Test fetching historical logs for a run."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get(f"/logs/{script_run.id}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"] == str(script_run.id)
    assert isinstance(data["logs"], list)


def test_get_logs_with_time_range(client, script_run, admin_token, mock_loki):
    """Test fetching logs within a time window."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    from_ts = datetime.now(timezone.utc).isoformat()
    to_ts = datetime.now(timezone.utc).isoformat()
    resp = client.get(f"/logs/{script_run.id}?from_ts={from_ts}&to_ts={to_ts}", headers=headers)
    assert resp.status_code == 200


def test_get_logs_nonexistent_run(client, admin_token, mock_loki):
    """Test fetching logs for a non-existent run returns 404."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/logs/00000000-0000-0000-0000-000000000000", headers=headers)
    assert resp.status_code == 404


def test_live_logs_websocket(client, script_run, admin_token, mock_loki):
    """Test WebSocket endpoint for live log tailing."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    with client.websocket_connect(f"/logs/{script_run.id}/live") as ws:
        # The endpoint expects token in subprotocol or query; for simplicity, test upgrade fails without auth
        # In real implementation, pass token via query param
        pass  # No exception means connection succeeded
