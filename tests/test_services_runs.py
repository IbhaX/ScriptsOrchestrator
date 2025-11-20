"""Unit tests for run service layer.

Validates run triggering, retrieval, and cancellation.
"""
import pytest
from app.services.runs import RunService
from app.db.models.script_run import TriggerType, RunStatus


def test_trigger_manual_run(session, script, admin_user, mock_docker_exec, mock_loki):
    """Test triggering a manual script run."""
    svc = RunService(session)
    run = svc.trigger(
        script_id=str(script.id),
        trigger_type=TriggerType.manual,
        triggered_by=admin_user.id,
        overrides={},
    )
    assert run.script_id == str(script.id)
    assert run.trigger_type == TriggerType.manual
    assert run.triggered_by == admin_user.id
    assert run.status == RunStatus.queued


def test_trigger_cron_run(session, script, mock_docker_exec, mock_loki):
    """Test triggering a cron-scheduled script run."""
    svc = RunService(session)
    run = svc.trigger(
        script_id=str(script.id),
        trigger_type=TriggerType.cron,
        triggered_by=None,
        overrides={},
    )
    assert run.trigger_type == TriggerType.cron
    assert run.triggered_by is None
    assert run.status == RunStatus.queued


def test_get_run(session, script_run):
    """Test retrieving a run by ID."""
    svc = RunService(session)
    result = svc.get(str(script_run.id))
    assert result.id == str(script_run.id)
    assert result.status == script_run.status


def test_list_by_script(session, script, admin_user, mock_docker_exec, mock_loki):
    """Test listing runs for a specific script."""
    svc = RunService(session)
    # Create multiple runs
    for _ in range(3):
        svc.trigger(
            script_id=str(script.id),
            trigger_type=TriggerType.manual,
            triggered_by=admin_user.id,
        )
    items, total = svc.list_by_script(script_id=str(script.id))
    assert total == 3
    assert len(items) == 3


def test_cancel_run(session, script_run):
    """Test canceling a queued/running run."""
    svc = RunService(session)
    result = svc.cancel(str(script_run.id))
    assert result.status == RunStatus.canceled
    assert result.failure_cause == "canceled"


def test_cancel_nonexistent_run(session):
    """Test canceling a non-existent run returns None."""
    svc = RunService(session)
    result = svc.cancel("nonexistent")
    assert result is None
