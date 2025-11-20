"""Unit tests for Pydantic schemas.

Validates field validation, serialization, and enum handling.
"""
import pytest
from pydantic import ValidationError
from app.schemas.auth import LoginRequest, UserCreate, UserUpdate
from app.schemas.script import ScriptCreate, ScriptUpdate, ScriptEnvCreate, ScriptTagCreate
from app.schemas.script_run import ScriptRunRead, TriggerType, RunStatus, FailureCause


def test_login_request_valid():
    """Test a valid LoginRequest payload."""
    payload = LoginRequest(email="user@example.com", password="secret")
    assert payload.email == "user@example.com"
    assert payload.password == "secret"


def test_user_create_valid():
    """Test a valid UserCreate payload."""
    payload = UserCreate(
        email="new@example.com",
        password="pw",
        full_name="New",
        role="operator",
    )
    assert payload.role == "operator"


def test_script_create_valid():
    """Test a valid ScriptCreate payload with env and tags."""
    payload = ScriptCreate(
        name="my-script",
        description="desc",
        repo_url="https://example.com/repo.git",
        branch="main",
        entrypoint="run.py",
        cron_schedule="0 2 * * *",
        timeout_seconds=1800,
        container_image="python:3.11",
        env=[ScriptEnvCreate(key="TOKEN", value="abc", is_secret=True)],
        tags=["batch"],
    )
    assert payload.cron_schedule == "0 2 * * *"
    assert len(payload.env) == 1
    assert payload.env[0].is_secret is True


def test_script_create_invalid_cron():
    """Test that invalid cron expressions raise ValidationError."""
    with pytest.raises(ValidationError):
        ScriptCreate(
            name="bad",
            repo_url="https://example.com/repo.git",
            entrypoint="run.py",
            timeout_seconds=1800,
            container_image="python:3.11",
            cron_schedule="invalid",
        )


def test_script_update_partial():
    """Test that ScriptUpdate accepts partial updates."""
    payload = ScriptUpdate(description="new desc", enabled=False)
    assert payload.description == "new desc"
    assert payload.enabled is False
    assert payload.name is None


def test_script_run_read_enum():
    """Test ScriptRunRead serialization with enums."""
    run = ScriptRunRead(
        id="uuid",
        script_id="uuid",
        trigger_type=TriggerType.manual,
        status=RunStatus.succeeded,
        created_at="2025-01-01T00:00:00Z",
        started_at="2025-01-01T00:00:01Z",
        finished_at="2025-01-01T00:00:05Z",
        duration_seconds=4,
        exit_code=0,
        container_id="c123",
        failure_cause=None,
        retry_count=0,
        max_retries=0,
        timeout_seconds=1800,
        cron_schedule_snapshot="0 2 * * *",
        repo_url_snapshot="https://example.com/repo.git",
        branch_snapshot="main",
        entrypoint_snapshot="run.py",
        container_image_snapshot="python:3.11",
        env_snapshot='{"ENV":"test"}',
    )
    assert run.trigger_type == TriggerType.manual
    assert run.status == RunStatus.succeeded
    assert run.failure_cause is None
