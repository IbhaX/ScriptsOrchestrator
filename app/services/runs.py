from sqlalchemy.orm import Session
from typing import List, Tuple, Optional, Dict, Any
from datetime import datetime
import uuid
import json

from app.db.models.script import Script
from app.db.models.script_run import ScriptRun, TriggerType, RunStatus, FailureCause
from app.db.models.script_env import ScriptEnv
from app.schemas.script_run import ScriptRunRead
from app.workers.celery_app import celery_app
from app.workers.tasks import execute_script_run


class RunService:
    def __init__(self, db: Session):
        self.db = db

    def trigger(
        self,
        script_id: str,
        trigger_type: TriggerType,
        triggered_by: Optional[uuid.UUID] = None,
        overrides: Optional[Dict[str, Any]] = None,
    ) -> Optional[ScriptRunRead]:
        script = self.db.query(Script).filter(Script.id == script_id).first()
        if not script:
            return None
        overrides = overrides or {}
        # Snapshot script and env
        envs = self.db.query(ScriptEnv).filter(ScriptEnv.script_id == script.id).all()
        env_snapshot = {}
        for e in envs:
            env_snapshot[e.key] = "***" if e.is_secret else e.value
        # Apply overrides (for runtime only, not persisted)
        env_overrides = overrides.get("env_overrides", [])
        for o in env_overrides:
            env_snapshot[o["key"]] = "***" if o.get("is_secret") else o["value"]
        run = ScriptRun(
            script_id=script.id,
            trigger_type=trigger_type,
            triggered_by=triggered_by,
            status=RunStatus.queued,
            timeout_seconds=overrides.get("timeout_seconds", script.timeout_seconds),
            cron_schedule_snapshot=script.cron_schedule,
            repo_url_snapshot=script.repo_url,
            branch_snapshot=overrides.get("branch", script.branch),
            entrypoint_snapshot=overrides.get("entrypoint", script.entrypoint),
            container_image_snapshot=script.container_image,
            env_snapshot=json.dumps(env_snapshot),
            max_retries=0,  # can be configured per script later
        )
        self.db.add(run)
        self.db.commit()
        # Enqueue Celery task
        execute_script_run.delay(str(run.id))
        return self._to_read(run)

    def get(self, run_id: str) -> Optional[ScriptRunRead]:
        run = self.db.query(ScriptRun).filter(ScriptRun.id == run_id).first()
        if not run:
            return None
        return self._to_read(run)

    def list_by_script(
        self,
        script_id: str,
        status: Optional[RunStatus] = None,
        trigger_type: Optional[TriggerType] = None,
        from_ts: Optional[datetime] = None,
        to_ts: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[ScriptRunRead], int]:
        q = self.db.query(ScriptRun).filter(ScriptRun.script_id == script_id)
        if status:
            q = q.filter(ScriptRun.status == status)
        if trigger_type:
            q = q.filter(ScriptRun.trigger_type == trigger_type)
        if from_ts:
            q = q.filter(ScriptRun.created_at >= from_ts)
        if to_ts:
            q = q.filter(ScriptRun.created_at <= to_ts)
        total = q.count()
        items = q.order_by(ScriptRun.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return [self._to_read(r) for r in items], total

    def cancel(self, run_id: str) -> Optional[ScriptRunRead]:
        run = self.db.query(ScriptRun).filter(ScriptRun.id == run_id).first()
        if not run:
            return None
        if run.status not in {RunStatus.queued, RunStatus.running}:
            return self._to_read(run)
        run.status = RunStatus.canceled
        run.failure_cause = FailureCause.canceled
        run.finished_at = datetime.utcnow()
        self.db.commit()
        # Revoke Celery task if queued/running
        celery_app.control.revoke(str(run.id), terminate=True)
        return self._to_read(run)

    def _to_read(self, run: ScriptRun) -> ScriptRunRead:
        return ScriptRunRead(
            id=str(run.id),
            script_id=str(run.script_id),
            trigger_type=run.trigger_type,
            triggered_by=str(run.triggered_by) if run.triggered_by else None,
            status=run.status,
            created_at=run.created_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            duration_seconds=run.duration_seconds,
            exit_code=run.exit_code,
            container_id=run.container_id,
            failure_cause=run.failure_cause,
            retry_count=run.retry_count,
            max_retries=run.max_retries,
            timeout_seconds=run.timeout_seconds,
            cron_schedule_snapshot=run.cron_schedule_snapshot,
            repo_url_snapshot=run.repo_url_snapshot,
            branch_snapshot=run.branch_snapshot,
            entrypoint_snapshot=run.entrypoint_snapshot,
            container_image_snapshot=run.container_image_snapshot,
            env_snapshot=run.env_snapshot,
            notes=run.notes,
        )
