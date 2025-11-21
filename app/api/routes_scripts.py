from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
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
from app.services.security_audit import SecurityAuditService
from app.middleware.input_validation import (
    SecurityValidator,
    validate_script_name,
    validate_repo_url,
    validate_docker_image,
    validate_cron_expression,
    sanitize_input
)
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


def _mask_secrets(envs: List[ScriptEnv]) -> List[ScriptEnvRead]:
    return [
        ScriptEnvRead(key=e.key, value=e.value if not e.is_secret else "***", is_secret=e.is_secret)
        for e in envs
    ]


@router.post("/", response_model=ScriptRead)
def create_script(
    payload: ScriptCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("scripts:create")),
):
    # Get client IP for security logging
    client_ip = request.client.host
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        client_ip = forwarded_for.split(",")[0].strip()
    
    # Initialize security audit service
    security_service = SecurityAuditService(db)
    
    # Validate and sanitize script name
    if not validate_script_name(payload.name):
        security_service.log_security_event(
            event_type="invalid_script_name",
            severity="medium",
            user_id=str(current_user.id),
            ip_address=client_ip,
            details={"invalid_name": payload.name}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid script name. Use only alphanumeric characters, hyphens, underscores, and dots."
        )
    
    # Validate repository URL
    if not validate_repo_url(payload.repo_url):
        security_service.log_security_event(
            event_type="invalid_repo_url",
            severity="medium",
            user_id=str(current_user.id),
            ip_address=client_ip,
            details={"invalid_url": payload.repo_url}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid repository URL format."
        )
    
    # Validate Docker image
    if not validate_docker_image(payload.container_image):
        security_service.log_security_event(
            event_type="invalid_docker_image",
            severity="medium",
            user_id=str(current_user.id),
            ip_address=client_ip,
            details={"invalid_image": payload.container_image}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Docker image name format."
        )
    
    # Validate cron expression
    if payload.cron_schedule and not validate_cron_expression(payload.cron_schedule):
        security_service.log_security_event(
            event_type="invalid_cron_expression",
            severity="medium",
            user_id=str(current_user.id),
            ip_address=client_ip,
            details={"invalid_cron": payload.cron_schedule}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid cron expression format."
        )
    
    # Validate environment variables
    env_data = [env.dict() for env in payload.env]
    if not SecurityValidator.validate_env_vars(env_data):
        security_service.log_security_event(
            event_type="invalid_env_vars",
            severity="medium",
            user_id=str(current_user.id),
            ip_address=client_ip,
            details={"env_count": len(env_data)}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid environment variables format or too many variables."
        )
    
    # Validate tags
    if not SecurityValidator.validate_tags(payload.tags):
        security_service.log_security_event(
            event_type="invalid_tags",
            severity="low",
            user_id=str(current_user.id),
            ip_address=client_ip,
            details={"tags": payload.tags}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid tags format or too many tags."
        )
    
    # Sanitize description
    if payload.description:
        payload.description = sanitize_input(payload.description)
    
    # Check for suspicious input in all string fields
    for field_name, field_value in payload.dict().items():
        if isinstance(field_value, str) and field_value:
            if security_service.detect_suspicious_input(
                field_value, 
                f"script_{field_name}", 
                user_id=str(current_user.id),
                ip_address=client_ip
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Suspicious input detected. Please check your input."
                )
    
    service = ScriptService(db)
    script = service.create(payload, created_by=current_user.id)
    
    # Log script creation for audit
    AuditService.log(
        db,
        actor_user_id=current_user.id,
        action="script.create",
        resource_type="script",
        resource_id=script.id,
        metadata={"name": script.name},
    )
    
    # Log security event
    security_service.log_security_event(
        event_type="script_created",
        severity="info",
        user_id=str(current_user.id),
        ip_address=client_ip,
        details={
            "script_id": str(script.id),
            "script_name": script.name,
            "container_image": script.container_image
        }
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
