"""Script run schemas.

Defines models for script execution records, including status enums and trigger types.
"""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from enum import Enum


class TriggerType(str, Enum):
    """Enum for how a run was triggered."""
    manual = "manual"
    cron = "cron"


class RunStatus(str, Enum):
    """Enum for execution status of a run."""
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    canceled = "canceled"
    timeout = "timeout"


class FailureCause(str, Enum):
    """Enum for categorized failure reasons."""
    repo_error = "repo_error"
    docker_error = "docker_error"
    timeout = "timeout"
    script_error = "script_error"
    canceled = "canceled"
    unknown = "unknown"


class ScriptRunCreate(BaseModel):
    """Internal payload for creating a script run record.

    Not exposed via API; used by the run service.
    """
    script_id: str
    trigger_type: TriggerType
    triggered_by: Optional[str] = None
    timeout_seconds: int
    cron_schedule_snapshot: Optional[str] = None
    repo_url_snapshot: str
    branch_snapshot: str
    entrypoint_snapshot: str
    container_image_snapshot: str
    env_snapshot: Optional[str] = None


class ScriptRunRead(BaseModel):
    """Response payload for a script run record.

    Includes timing, status, and metadata.
    """
    id: str
    script_id: str
    trigger_type: TriggerType
    triggered_by: Optional[str] = None
    status: RunStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    exit_code: Optional[int] = None
    container_id: Optional[str] = None
    failure_cause: Optional[FailureCause] = None
    retry_count: int
    max_retries: int
    timeout_seconds: int
    cron_schedule_snapshot: Optional[str] = None
    repo_url_snapshot: str
    branch_snapshot: str
    entrypoint_snapshot: str
    container_image_snapshot: str
    env_snapshot: Optional[str] = None
    notes: Optional[str] = None
