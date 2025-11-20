"""Test configuration and shared fixtures.

Provides database fixtures, user/script/run factories, and mocks for external services.
"""
import pytest
import uuid
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app.main import create_app
from app.db.base import Base
from app.db.models.user import User
from app.db.models.script import Script
from app.db.models.script_env import ScriptEnv
from app.db.models.script_tag import ScriptTag
from app.db.models.script_run import ScriptRun, TriggerType, RunStatus
from app.auth.jwt import create_access_token
from app.config import settings
from app.services.docker_exec import DockerExecutionService
from app.services.loki import LokiService
from unittest.mock import Mock

# Override DB for tests
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session")
def db():
    """Create test database tables once per session."""
    Base.metadata.create_all(bind=engine)
    yield TestingSessionLocal()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def session(db):
    """Provide a transaction-wrapped session for each test."""
    transaction = engine.begin()
    session = TestingSessionLocal(bind=transaction)
    yield session
    session.close()
    transaction.rollback()


@pytest.fixture
def client(session):
    """Provide a FastAPI TestClient with DB dependency overridden."""
    app = create_app()
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_user(session):
    """Create an admin user for testing."""
    user = User(
        email="admin@example.com",
        password_hash="$2b$12$dummy_hash",  # not used in tests
        full_name="Admin",
        role="admin",
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@pytest.fixture
def operator_user(session):
    """Create an operator user for testing."""
    user = User(
        email="operator@example.com",
        password_hash="$2b$12$dummy_hash",
        full_name="Operator",
        role="operator",
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@pytest.fixture
def viewer_user(session):
    """Create a viewer user for testing."""
    user = User(
        email="viewer@example.com",
        password_hash="$2b$12$dummy_hash",
        full_name="Viewer",
        role="viewer",
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@pytest.fixture
def admin_token(admin_user):
    """Generate a JWT token for the admin user."""
    return create_access_token(data={"sub": str(admin_user.id), "role": admin_user.role})


@pytest.fixture
def operator_token(operator_user):
    """Generate a JWT token for the operator user."""
    return create_access_token(data={"sub": str(operator_user.id), "role": operator_user.role})


@pytest.fixture
def viewer_token(viewer_user):
    """Generate a JWT token for the viewer user."""
    return create_access_token(data={"sub": str(viewer_user.id), "role": viewer_user.role})


@pytest.fixture
def script(session, admin_user):
    """Create a basic script for testing."""
    script = Script(
        name="test-script",
        description="Test script",
        repo_url="https://github.com/example/repo.git",
        branch="main",
        entrypoint="run.py",
        cron_schedule="0 3 * * *",
        timeout_seconds=1800,
        container_image="python:3.11-slim",
        enabled=True,
        created_by=admin_user.id,
    )
    session.add(script)
    session.commit()
    session.refresh(script)
    return script


@pytest.fixture
def script_with_env_and_tags(session, admin_user):
    """Create a script with environment variables and tags."""
    script = Script(
        name="full-script",
        description="Full script",
        repo_url="https://github.com/example/full.git",
        branch="dev",
        entrypoint="main.py",
        cron_schedule=None,
        timeout_seconds=600,
        container_image="python:3.10-slim",
        enabled=True,
        created_by=admin_user.id,
    )
    session.add(script)
    session.flush()
    session.add(ScriptEnv(script_id=script.id, key="API_KEY", value="secret123", is_secret=True))
    session.add(ScriptEnv(script_id=script.id, key="ENV", value="dev", is_secret=False))
    session.add(ScriptTag(script_id=script.id, tag="batch"))
    session.add(ScriptTag(script_id=script.id, tag="daily"))
    session.commit()
    session.refresh(script)
    return script


@pytest.fixture
def script_run(session, script, admin_user):
    """Create a script run record for testing."""
    run = ScriptRun(
        script_id=script.id,
        trigger_type=TriggerType.manual,
        triggered_by=admin_user.id,
        status=RunStatus.queued,
        timeout_seconds=script.timeout_seconds,
        cron_schedule_snapshot=script.cron_schedule,
        repo_url_snapshot=script.repo_url,
        branch_snapshot=script.branch,
        entrypoint_snapshot=script.entrypoint,
        container_image_snapshot=script.container_image,
        env_snapshot='{"ENV":"dev"}',
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


@pytest.fixture
def mock_docker_exec(mocker):
    """Mock DockerExecutionService to avoid real container calls."""
    mock = Mock(spec=DockerExecutionService)
    mock.run_script_in_container.return_value = (0, None, "container-123", False)
    mocker.patch("app.services.docker_exec.DockerExecutionService", return_value=mock)
    return mock


@pytest.fixture
def mock_loki(mocker):
    """Mock LokiService to avoid external HTTP calls."""
    mock = Mock(spec=LokiService)
    mock.get_logs_for_run.return_value = []
    mocker.patch("app.services.loki.LokiService", return_value=mock)
    return mock
