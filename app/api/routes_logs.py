from fastapi import APIRouter, Depends, HTTPException, status, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.db.session import get_db
from app.db.models.user import User
from app.schemas.log import LogRead, LogEntry, LogQueryParams
from app.auth.deps import get_current_user
from app.auth.rbac import require_permission
from app.services.loki import LokiService
from app.services.runs import RunService

router = APIRouter()


@router.get("/{run_id}", response_model=LogRead)
def get_logs(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("logs:read")),
    from_ts: Optional[datetime] = Query(None),
    to_ts: Optional[datetime] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    direction: str = Query("forward", regex="^(forward|backward)$"),
):
    # Validate run exists
    run_svc = RunService(db)
    if not run_svc.get(run_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    loki_svc = LokiService()
    logs = loki_svc.get_logs_for_run(
        run_id=run_id,
        from_ts=from_ts,
        to_ts=to_ts,
        limit=limit,
        direction=direction,
    )
    return LogRead(run_id=run_id, logs=logs)


@router.websocket("/{run_id}/live")
async def live_logs(ws: WebSocket, run_id: str, db: Session = Depends(get_db)):
    await ws.accept()
    # Validate run exists
    run_svc = RunService(db)
    if not run_svc.get(run_id):
        await ws.send_json({"error": "Run not found"})
        await ws.close()
        return
    loki_svc = LokiService()
    try:
        async for entry in loki_svc.tail_logs_for_run(run_id):
            await ws.send_json(entry.dict())
    except WebSocketDisconnect:
        pass
    except Exception as e:
        await ws.send_json({"error": str(e)})
    finally:
        await ws.close()
