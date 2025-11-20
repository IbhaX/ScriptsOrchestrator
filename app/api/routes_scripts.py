from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.script import Script
from app.db.models.script_env import ScriptEnv
from app.db.models.script_tag import ScriptTag
from app.schemas.script import (
    ScriptCreate,
    ScriptUpdate,
    ScriptRead,
    ScriptEnvCreate,
    ScriptEnvRead,
    ScriptTagRead,
)
from app.schemas.common import PaginatedResponse
from app.auth.deps import get_current_user
from app.auth.rbac import Role, require_role, require_permission
from app.api.deps import pagination_params
from app.services.scripts import ScriptService
from app.services.audit import AuditService

router = APIRouter()


def _mask_secrets(envs: List[ScriptEnv]) -> List[ScriptEnvRead]:
    return [
        ScriptEnvRead(key=e.key, value=e.value if not e.is_secret else "***", is_secret=e.is_secret)
        for e in envs
    ]


@router.post("/", response_model=ScriptRead)
def create_script(
    payload: ScriptCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("scripts:create")),
):
    service = ScriptService(db)
    script = service.create(payload, created_by=current_user.id)
    AuditService.log(
        db,
        actor_user_id=current_user.id,
        action="script.create",
        resource_type="script",
        resource_id=script.id,
        metadata={"name": script.name},
    )
    return script


@router.get("/", response_model=PaginatedResponse[ScriptRead])
def list_scripts(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("scripts:read")),
    search: Optional[str] = Query(None),
    tag: Optional[str] = Query(None),
    enabled: Optional[bool] = Query(None),
    pagination: dict = Depends(pagination_params),
):
    service = ScriptService(db)
    items, total = service.list(
        search=search,
        tag=tag,
        enabled=enabled,
        page=pagination["page"],
        page_size=pagination["page_size"],
    )
    return PaginatedResponse(items=items, total=total, **pagination)


@router.get("/{script_id}", response_model=ScriptRead)
def get_script(
    script_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("scripts:read")),
):
    service = ScriptService(db)
    script = service.get(script_id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")
    return script


@router.put("/{script_id}", response_model=ScriptRead)
def update_script(
    script_id: str,
    payload: ScriptUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("scripts:update")),
):
    service = ScriptService(db)
    script = service.update(script_id, payload, updated_by=current_user.id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")
    AuditService.log(
        db,
        actor_user_id=current_user.id,
        action="script.update",
        resource_type="script",
        resource_id=script.id,
        metadata={"name": script.name},
    )
    return script


@router.delete("/{script_id}")
def delete_script(
    script_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("scripts:delete")),
):
    service = ScriptService(db)
    script = service.delete(script_id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")
    AuditService.log(
        db,
        actor_user_id=current_user.id,
        action="script.delete",
        resource_type="script",
        resource_id=script.id,
        metadata={"name": script.name},
    )
    return {"detail": "Script deleted"}
