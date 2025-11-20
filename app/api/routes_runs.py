from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.script_run import ScriptRun, TriggerType, RunStatus
from app.schemas.script_run import ScriptRunRead, RunTriggerRequest
from app.schemas.common import PaginatedResponse
from app.auth.deps import get_current_user
from app.auth.rbac import Role, require_role, require_permission
from app.api.deps import pagination_params
from app.services.runs import RunService
from app.services.audit import AuditService

router = APIRouter()


@router.post("/scripts/{script_id}/trigger", response_model=ScriptRunRead)
def trigger_script(
    script_id: str,
    payload: Optional[RunTriggerRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:trigger")),
):
    service = RunService(db)
    run = service.trigger(
        script_id=script_id,
        trigger_type=TriggerType.manual,
        triggered_by=current_user.id,
        overrides=payload.dict(exclude_unset=True) if payload else {},
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")
    AuditService.log(
        db,
        actor_user_id=current_user.id,
        action="run.trigger",
        resource_type="script_run",
        resource_id=run.id,
        metadata={"script_id": script_id},
    )
    return run


@router.get("/scripts/{script_id}/runs", response_model=PaginatedResponse[ScriptRunRead])
def list_script_runs(
    script_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:read")),
    status: Optional[RunStatus] = Query(None),
    trigger_type: Optional[TriggerType] = Query(None),
    from_ts: Optional[datetime] = Query(None),
    to_ts: Optional[datetime] = Query(None),
    pagination: dict = Depends(pagination_params),
):
    service = RunService(db)
    items, total = service.list_by_script(
        script_id=script_id,
        status=status,
        trigger_type=trigger_type,
        from_ts=from_ts,
        to_ts=to_ts,
        page=pagination["page"],
        page_size=pagination["page_size"],
    )
    return PaginatedResponse(items=items, total=total, **pagination)


@router.get("/{run_id}", response_model=ScriptRunRead)
def get_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:read")),
):
    service = RunService(db)
    run = service.get(run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return run


@router.post("/{run_id}/cancel")
def cancel_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:cancel")),
):
    service = RunService(db)
    run = service.cancel(run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    AuditService.log(
        db,
        actor_user_id=current_user.id,
        action="run.cancel",
        resource_type="script_run",
        resource_id=run.id,
        metadata={"script_id": run.script_id},
    )
    return {"detail": "Run canceled"}
