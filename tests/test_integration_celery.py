"""Integration tests for Celery task execution.

Tests the execute_script_run task behavior and error handling.
"""
import pytest
from unittest.mock import Mock, patch
from app.workers.tasks import execute_script_run
from app.db.models.script_run import RunStatus, FailureCause
from app.db.session import SessionLocal


@pytest.fixture
def mock_docker_exec_task(mocker):
    """Mock DockerExecutionService at the task level."""
    mock = Mock()
    mock.run_script_in_container.return_value = (0, None, "c123", False)
    mocker.patch("app.workers.tasks.DockerExecutionService", return_value=mock)
    return mock


def test_execute_script_run_success(session, script_run, mock_docker_exec_task):
    """Test successful task execution updates run to succeeded."""
    # Ensure run is queued
    script_run.status = RunStatus.queued
    session.commit()
    execute_script_run(str(script_run.id))
    session.refresh(script_run)
    assert script_run.status == RunStatus.succeeded
    assert script_run.exit_code == 0
    assert script_run.container_id == "c123"
    assert script_run.finished_at is not None


def test_execute_script_run_nonexistent(session):
    """Test that task exits gracefully for non-existent run ID."""
    # Should not raise
    execute_script_run("00000000-0000-0000-0000-000000000000")
    # No exception


def test_execute_script_run_already_running(session, script_run):
    """Test that task skips runs not in queued state."""
    script_run.status = RunStatus.running
    session.commit()
    execute_script_run(str(script_run.id))
    # Should not change status
    session.refresh(script_run)
    assert script_run.status == RunStatus.running


def test_execute_script_run_docker_failure_retries(session, script_run, mock_docker_exec_task):
    """Test that task retries on Docker failure."""
    script_run.status = RunStatus.queued
    script_run.max_retries = 2
    session.commit()
    mock_docker_exec_task.run_script_in_container.return_value = (1, FailureCause.docker_error, None, False)
    # Simulate task with retry
    with patch("app.workers.tasks.execute_script_run.retry") as mock_retry:
        execute_script_run(str(script_run.id))
        # Should retry
        mock_retry.assert_called_once()


def test_execute_script_run_timeout(session, script_run, mock_docker_exec_task):
    """Test that timeout sets failure cause and status."""
    script_run.status = RunStatus.queued
    session.commit()
    mock_docker_exec_task.run_script_in_container.return_value = (1, FailureCause.timeout, None, True)
    execute_script_run(str(script_run.id))
    session.refresh(script_run)
    assert script_run.status == RunStatus.timeout
    assert script_run.failure_cause == FailureCause.timeout


def test_execute_script_run_repo_error_retries(session, script_run, mock_docker_exec_task):
    """Test that task retries on repository error."""
    script_run.status = RunStatus.queued
    script_run.max_retries = 1
    session.commit()
    mock_docker_exec_task.run_script_in_container.return_value = (1, FailureCause.repo_error, None, False)
    with patch("app.workers.tasks.execute_script_run.retry") as mock_retry:
        execute_script_run(str(script_run.id))
        mock_retry.assert_called_once()


def test_execute_script_run_nonzero_exit_code_marks_failed(session, script_run, mock_docker_exec_task):
    script_run.status = RunStatus.queued
    session.commit()
    mock_docker_exec_task.run_script_in_container.return_value = (1, FailureCause.script_error, "c456", False)
    execute_script_run(str(script_run.id))
    session.refresh(script_run)
    assert script_run.status == RunStatus.failed
    assert script_run.exit_code == 1
    assert script_run.failure_cause == FailureCause.script_error
