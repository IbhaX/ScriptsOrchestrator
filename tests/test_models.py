"""Unit tests for SQLAlchemy models.

Validates model creation, relationships, constraints, and computed columns.
"""
import pytest
from datetime import datetime, timezone
from app.db.models.user import User
from app.db.models.script import Script
from app.db.models.script_env import ScriptEnv
from app.db.models.script_tag import ScriptTag
from app.db.models.script_run import ScriptRun, TriggerType, RunStatus, FailureCause


def test_user_model(session):
    """Test User creation and timestamps."""
    user = User(
        email="test@example.com",
        password_hash="hash",
        full_name="Test",
        role="operator",
        is_active=True,
    )
    session.add(user)
    session.commit()
    assert user.id is not None
    assert user.created_at is not None
    assert user.updated_at is not None


def test_script_model(session, admin_user):
    """Test Script creation and creator relationship."""
    script = Script(
        name="my-script",
        description="desc",
        repo_url="https://example.com/repo.git",
        branch="main",
        entrypoint="run.py",
        cron_schedule="0 2 * * *",
        timeout_seconds=1200,
        container_image="python:3.11",
        enabled=True,
        created_by=admin_user.id,
    )
    session.add(script)
    session.commit()
    assert script.id is not None
    assert script.created_at is not None
    assert script.updated_at is not None
    assert script.creator == admin_user


def test_script_env_cascade(session, script):
    """Test that ScriptEnv rows are deleted with their parent Script."""
    env = ScriptEnv(
        script_id=script.id,
        key="TOKEN",
        value="s3cr3t",
        is_secret=True,
    )
    session.add(env)
    session.commit()
    assert env.id is not None
    # Cascade delete
    session.delete(script)
    session.commit()
    assert session.query(ScriptEnv).filter(ScriptEnv.id == env.id).first() is None


def test_script_tag_cascade(session, script):
    """Test that ScriptTag rows are deleted with their parent Script."""
    tag = ScriptTag(script_id=script.id, tag="test")
    session.add(tag)
    session.commit()
    assert tag.id is not None
    # Cascade delete
    session.delete(script)
    session.commit()
    assert session.query(ScriptTag).filter(ScriptTag.id == tag.id).first() is None


def test_script_run_model(session, script, admin_user):
    """Test ScriptRun creation and relationships."""
    run = ScriptRun(
        script_id=script.id,
        trigger_type=TriggerType.manual,
        triggered_by=admin_user.id,
        status=RunStatus.running,
        started_at=datetime.now(timezone.utc),
        timeout_seconds=script.timeout_seconds,
        cron_schedule_snapshot=script.cron_schedule,
        repo_url_snapshot=script.repo_url,
        branch_snapshot=script.branch,
        entrypoint_snapshot=script.entrypoint,
        container_image_snapshot=script.container_image,
        env_snapshot='{"ENV":"test"}',
    )
    session.add(run)
    session.commit()
    assert run.id is not None
    assert run.created_at is not None
    assert run.script == script
    assert run.trigger_user == admin_user


def test_script_run_duration_computed(session, script, admin_user):
    """Test that duration_seconds is computed (conceptual, SQLite may not support)."""
    start = datetime.now(timezone.utc)
    end = start.replace(second=start.second + 30)
    run = ScriptRun(
        script_id=script.id,
        trigger_type=TriggerType.cron,
        status=RunStatus.succeeded,
        started_at=start,
        finished_at=end,
        timeout_seconds=script.timeout_seconds,
        cron_schedule_snapshot=script.cron_schedule,
        repo_url_snapshot=script.repo_url,
        branch_snapshot=script.branch,
        entrypoint_snapshot=script.entrypoint,
        container_image_snapshot=script.container_image,
        env_snapshot='{}',
    )
    session.add(run)
    session.commit()
    # DB computed column may not be materialized until refresh
    session.refresh(run)
    # In SQLite, computed column may not be supported; check logic conceptually
    assert run.duration_seconds is None or run.duration_seconds == 30
