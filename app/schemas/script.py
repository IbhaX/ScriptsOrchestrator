"""Script-related schemas.

Defines models for creating, updating, and reading script definitions,
including environment variables and tags.
"""
from pydantic import BaseModel, Field, validator
from typing import List, Optional
from datetime import datetime


class ScriptEnvCreate(BaseModel):
    """Request payload for creating a script environment variable.

    Attributes:
        key: Variable name.
        value: Variable value.
        is_secret: Whether the value should be masked.
    """
    key: str
    value: str
    is_secret: bool = False


class ScriptEnvRead(BaseModel):
    """Response payload for a script environment variable.

    Attributes:
        key: Variable name.
        value: Variable value (masked if secret).
        is_secret: Whether the value is a secret.
    """
    key: str
    value: str
    is_secret: bool


class ScriptTagCreate(BaseModel):
    """Request payload for creating a script tag.

    Attributes:
        tag: Tag string.
    """
    tag: str


class ScriptTagRead(BaseModel):
    """Response payload for a script tag.

    Attributes:
        tag: Tag string.
    """
    tag: str


class ScriptCreate(BaseModel):
    """Request payload for creating a new script.

    Attributes:
        name: Unique script name.
        description: Optional description.
        repo_url: Git repository URL.
        branch: Git branch (defaults to main).
        entrypoint: Python entrypoint path.
        cron_schedule: Optional cron expression.
        timeout_seconds: Maximum runtime in seconds.
        container_image: Docker image to use.
        env: List of environment variables.
        tags: List of tags.
    """
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    repo_url: str = Field(..., min_length=1)
    branch: str = "main"
    entrypoint: str = Field(..., min_length=1, max_length=512)
    cron_schedule: Optional[str] = None
    timeout_seconds: int = Field(..., gt=0, le=86400)
    container_image: str = Field(..., min_length=1)
    env: List[ScriptEnvCreate] = []
    tags: List[str] = []

    @validator("cron_schedule")
    def validate_cron(cls, v):
        """Validate cron schedule format (5 fields)."""
        if v is None:
            return v
        # Simple validation; use croniter in service layer
        parts = v.strip().split()
        if len(parts) != 5:
            raise ValueError("Cron schedule must have 5 fields")
        return v


class ScriptUpdate(BaseModel):
    """Request payload for updating an existing script.

    All fields are optional; only provided fields will be updated.
    """
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    repo_url: Optional[str] = Field(None, min_length=1)
    branch: Optional[str] = None
    entrypoint: Optional[str] = Field(None, min_length=1, max_length=512)
    cron_schedule: Optional[str] = None
    timeout_seconds: Optional[int] = Field(None, gt=0, le=86400)
    container_image: Optional[str] = Field(None, min_length=1)
    enabled: Optional[bool] = None
    env: Optional[List[ScriptEnvCreate]] = None
    tags: Optional[List[str]] = None

    @validator("cron_schedule")
    def validate_cron(cls, v):
        """Validate cron schedule format (5 fields)."""
        if v is None:
            return v
        parts = v.strip().split()
        if len(parts) != 5:
            raise ValueError("Cron schedule must have 5 fields")
        return v


class ScriptRead(BaseModel):
    """Response payload for a script definition.

    Includes masked secrets and associated tags.
    """
    id: str
    name: str
    description: Optional[str] = None
    repo_url: str
    branch: str
    entrypoint: str
    cron_schedule: Optional[str] = None
    timeout_seconds: int
    container_image: str
    enabled: bool
    env: List[ScriptEnvRead]
    tags: List[ScriptTagRead]
    created_at: datetime
    updated_at: Optional[datetime] = None


class RunTriggerRequest(BaseModel):
    """Request payload for manually triggering a script run.

    Allows overriding certain script parameters for a single run.
    """
    timeout_seconds: Optional[int] = Field(None, gt=0, le=86400)
    branch: Optional[str] = None
    entrypoint: Optional[str] = None
    env_overrides: List[ScriptEnvCreate] = []
