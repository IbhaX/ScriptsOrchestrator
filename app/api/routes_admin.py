from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from datetime import datetime, timedelta
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.script import Script
from app.db.models.script_run import ScriptRun, RunStatus
from app.auth.deps import get_current_user
from app.auth.rbac import Role, require_role

router = APIRouter()


@router.get("/metrics/overview")
def overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
):
    total_scripts = db.query(func.count(Script.id)).scalar()
    enabled_scripts = db.query(func.count(Script.id)).filter(Script.enabled == True).scalar()
    last_24h = datetime.utcnow() - timedelta(hours=24)
    total_runs_24h = db.query(func.count(ScriptRun.id)).filter(ScriptRun.created_at >= last_24h).scalar()
    succeeded_24h = (
        db.query(func.count(ScriptRun.id))
        .filter(ScriptRun.created_at >= last_24h, ScriptRun.status == RunStatus.succeeded)
        .scalar()
    )
    failed_24h = (
        db.query(func.count(ScriptRun.id))
        .filter(ScriptRun.created_at >= last_24h, ScriptRun.status == RunStatus.failed)
        .scalar()
    )
    avg_duration = (
        db.query(func.avg(ScriptRun.duration_seconds))
        .filter(ScriptRun.status == RunStatus.succeeded, ScriptRun.duration_seconds.isnot(None))
        .scalar()
    )
    return {
        "total_scripts": total_scripts,
        "enabled_scripts": enabled_scripts,
        "runs_last_24h": {
            "total": total_runs_24h,
            "succeeded": succeeded_24h,
            "failed": failed_24h,
        },
        "average_duration_seconds": avg_duration,
    }


@router.get("/scripts/health")
def scripts_health(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
):
    subq = (
        db.query(
            ScriptRun.script_id,
            func.max(ScriptRun.created_at).label("last_run_at"),
            func.max(ScriptRun.status).label("last_status"),
        )
        .group_by(ScriptRun.script_id)
        .subquery()
    )
    rows = (
        db.query(
            Script.id,
            Script.name,
            Script.enabled,
            subq.c.last_run_at,
            subq.c.last_status,
        )
        .outerjoin(subq, Script.id == subq.c.script_id)
        .all()
    )
    return [
        {
            "id": row.id,
            "name": row.name,
            "enabled": row.enabled,
            "last_run_at": row.last_run_at,
            "last_status": row.last_status,
        }
        for row in rows
    ]


@router.get("/errors")
def top_errors(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
    days: int = Query(7, ge=1, le=90),
    limit: int = Query(10, ge=1, le=100),
):
    since = datetime.utcnow() - timedelta(days=days)
    rows = (
        db.query(
            Script.id,
            Script.name,
            func.count(ScriptRun.id).label("failures"),
        )
        .join(ScriptRun, Script.id == ScriptRun.script_id)
        .filter(ScriptRun.status == RunStatus.failed, ScriptRun.created_at >= since)
        .group_by(Script.id, Script.name)
        .order_by(func.count(ScriptRun.id).desc())
        .limit(limit)
        .all()
    )
    return [{"script_id": row.id, "script_name": row.name, "failures": row.failures} for row in rows]
