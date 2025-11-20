import pytest
from unittest.mock import Mock, patch
from app.workers.tasks import execute_script_run
from app.db.session import SessionLocal
from app.db.models.script import Script
from app.db.models.script_run import ScriptRun, TriggerType, RunStatus
from concurrent.futures import ThreadPoolExecutor, as_completed
import uuid


def create_test_script_and_run(session):
    script = Script(
        name="load-script",
        repo_url="https://example.com/load.git",
        entrypoint="run.py",
        timeout_seconds=300,
        container_image="python:3.11",
        enabled=True,
        created_by=uuid.uuid4(),
    )
    session.add(script)
    session.flush()
    run = ScriptRun(
        script_id=script.id,
        trigger_type=TriggerType.manual,
        status=RunStatus.queued,
        timeout_seconds=script.timeout_seconds,
        cron_schedule_snapshot=None,
        repo_url_snapshot=script.repo_url,
        branch_snapshot=script.branch,
        entrypoint_snapshot=script.entrypoint,
        container_image_snapshot=script.container_image,
        env_snapshot='{}',
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


@pytest.fixture(autouse=True)
def mock_docker_exec(mocker):
    """
    Mock Docker execution service.

    Returns:
        Mock instance.
    """
    mock = Mock()
    mock.run_script_in_container.return_value = (0, None, "c123", False)
    mocker.patch("app.workers.tasks.DockerExecutionService", return_value=mock)


def test_worker_concurrent_task_processing():
    """
    Test that workers can process multiple tasks concurrently.

    Verify that all tasks complete successfully.
    """
    # Create multiple runs in DB
    runs = []
    for _ in range(20):
        db = SessionLocal()
        run = create_test_script_and_run(db)
        runs.append(run)
        db.close()

    def execute(run_id):
        execute_script_run(str(run_id))

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(execute, run.id) for run in runs]
        results = list(as_completed(futures))
    # Verify all runs succeeded
    db = SessionLocal()
    succeeded = db.query(ScriptRun).filter(ScriptRun.status == RunStatus.succeeded).count()
    db.close()
    assert succeeded == len(runs)


def test_worker_throughput_per_second():
    """
    Test that workers can process tasks at a certain throughput.

    Verify that at least 2 tasks are processed per second.
    """
    db = SessionLocal()
    runs = [create_test_script_and_run(db) for _ in range(10)]
    db.close()
    start = time.time()
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(execute_script_run, str(run.id)) for run in runs]
        list(as_completed(futures))
    elapsed = time.time() - start
    # Rough throughput: at least 2 runs per second
    assert len(runs) / elapsed >= 2.0
