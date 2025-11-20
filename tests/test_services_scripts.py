"""Unit tests for script service layer.

Validates CRUD operations, validation, and tag handling.
"""
import pytest
from app.services.scripts import ScriptService
from app.schemas.script import ScriptCreate, ScriptUpdate, ScriptEnvCreate, ScriptTagCreate
from app.db.models.script import Script
from app.db.models.script_env import ScriptEnv
from app.db.models.script_tag import ScriptTag


def test_create_script(session, admin_user):
    """Test script creation with environment variables and tags."""
    payload = ScriptCreate(
        name="new-script",
        description="desc",
        repo_url="https://example.com/repo.git",
        branch="main",
        entrypoint="run.py",
        cron_schedule="0 3 * * *",
        timeout_seconds=1200,
        container_image="python:3.11",
        env=[ScriptEnvCreate(key="TOKEN", value="secret", is_secret=True)],
        tags=["batch"],
    )
    svc = ScriptService(session)
    script = svc.create(payload, created_by=admin_user.id)
    assert script.name == "new-script"
    assert len(script.env) == 1
    assert script.env[0].key == "TOKEN"
    assert script.env[0].value == "***"
    assert script.env[0].is_secret is True
    assert script.tags == ["batch"]


def test_create_script_invalid_cron(session, admin_user):
    """Test that invalid cron expressions raise ValueError."""
    payload = ScriptCreate(
        name="bad",
        repo_url="https://example.com/repo.git",
        entrypoint="run.py",
        timeout_seconds=1200,
        container_image="python:3.11",
        cron_schedule="badcron",
    )
    svc = ScriptService(session)
    with pytest.raises(ValueError):
        svc.create(payload, created_by=admin_user.id)


def test_get_script(session, script):
    """Test retrieving a script by ID."""
    svc = ScriptService(session)
    result = svc.get(str(script.id))
    assert result.id == str(script.id)
    assert result.name == script.name


def test_list_scripts_search_and_tag(session, admin_user):
    """Test script listing with search and tag filters."""
    # Create scripts with tags
    s1 = Script(name="alpha", repo_url="https://a.git", entrypoint="a.py", container_image="py", created_by=admin_user.id)
    s2 = Script(name="beta", repo_url="https://b.git", entrypoint="b.py", container_image="py", created_by=admin_user.id)
    session.add_all([s1, s2])
    session.flush()
    session.add(ScriptTag(script_id=s1.id, tag="batch"))
    session.add(ScriptTag(script_id=s2.id, tag="daily"))
    session.commit()
    svc = ScriptService(session)
    items, total = svc.list(search="al", tag=None)
    assert total == 1
    assert items[0].name == "alpha"
    items, total = svc.list(tag="batch")
    assert total == 1
    assert items[0].name == "alpha"


def test_update_script(session, script, admin_user):
    """Test partial update of a script."""
    payload = ScriptUpdate(description="new desc", enabled=False)
    svc = ScriptService(session)
    result = svc.update(str(script.id), payload, updated_by=admin_user.id)
    assert result.description == "new desc"
    assert result.enabled is False
    assert result.updated_by == admin_user.id


def test_delete_script(session, script):
    """Test script deletion and cascade behavior."""
    svc = ScriptService(session)
    result = svc.delete(str(script.id))
    assert result.id == str(script.id)
    assert session.query(Script).filter(Script.id == script.id).first() is None
