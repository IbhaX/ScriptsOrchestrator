"""Load tests for API endpoints.

Tests concurrency and latency under stress.
"""
import pytest
from fastapi.testclient import TestClient
from concurrent.futures import ThreadPoolExecutor, as_completed
import time


def test_api_scripts_load_create(client, admin_token):
    """Test creating many scripts concurrently."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload_template = {
        "name": "load-script-{}",
        "description": "Load test",
        "repo_url": "https://example.com/load{}.git",
        "entrypoint": "run.py",
        "timeout_seconds": 300,
        "container_image": "python:3.11",
    }

    def create_script(i):
        payload = {k: v.format(i) if isinstance(v, str) else v for k, v in payload_template.items()}
        resp = client.post("/scripts/", json=payload, headers=headers)
        return resp.status_code

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(create_script, i) for i in range(50)]
        results = [f.result() for f in as_completed(futures)]
    # Most should succeed; some may conflict due to name collisions in this naive test
    success = sum(1 for r in results if r == 200)
    assert success >= 45


def test_api_runs_load_trigger(client, script, operator_token, mock_docker_exec, mock_loki):
    """Test triggering many runs concurrently."""
    headers = {"Authorization": f"Bearer {operator_token}"}
    script_id = str(script.id)

    def trigger():
        resp = client.post(f"/scripts/{script_id}/trigger", headers=headers)
        return resp.status_code

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(trigger) for _ in range(30)]
        results = [f.result() for f in as_completed(futures)]
    # All should succeed (queued)
    assert all(r == 200 for r in results)


def test_api_logs_load_fetch(client, script_run, admin_token, mock_loki):
    """Test fetching logs concurrently."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    run_id = str(script_run.id)

    def fetch():
        resp = client.get(f"/logs/{run_id}?limit=500", headers=headers)
        return resp.status_code

    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = [executor.submit(fetch) for _ in range(40)]
        results = [f.result() for f in as_completed(futures)]
    assert all(r == 200 for r in results)


def test_api_admin_overview_load(client, admin_token):
    """Test admin overview endpoint under concurrent reads."""
    headers = {"Authorization": f"Bearer {admin_token}"}

    def overview():
        start = time.time()
        resp = client.get("/admin/metrics/overview", headers=headers)
        elapsed = time.time() - start
        return resp.status_code, elapsed

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(overview) for _ in range(20)]
        results = [f.result() for f in as_completed(futures)]
    statuses, times = zip(*results)
    assert all(s == 200 for s in statuses)
    # Ensure reasonable latency (< 1s)
    assert all(t < 1.0 for t in times)
