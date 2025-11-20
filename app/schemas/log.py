"""Log-related schemas.

Defines models for querying and streaming logs from Loki.
"""
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime


class LogEntry(BaseModel):
    """A single log line with metadata.

    Attributes:
        timestamp: Log line timestamp.
        stream: Stream name (stdout/stderr).
        message: Log message content.
    """
    timestamp: datetime
    stream: str
    message: str


class LogRead(BaseModel):
    """Response payload for a log query.

    Attributes:
        run_id: Associated run UUID.
        logs: List of log entries.
    """
    run_id: str
    logs: List[LogEntry]


class LogQueryParams(BaseModel):
    """Parameters for log queries.

    Attributes:
        from_ts: Optional start time filter.
        to_ts: Optional end time filter.
        limit: Maximum number of entries to return.
        direction: Forward or backward pagination.
    """
    from_ts: Optional[datetime] = None
    to_ts: Optional[datetime] = None
    limit: int = 1000
    direction: str = "forward"  # forward or backward
