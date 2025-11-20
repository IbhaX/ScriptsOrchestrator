from datetime import datetime, timedelta
from croniter import croniter
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.db.models.script import Script
from app.db.models.script_run import ScriptRun, TriggerType, RunStatus
from app.services.runs import RunService
import uuid


def evaluate_and_dispatch():
    db = SessionLocal()
    try:
        scripts = db.query(Script).filter(Script.enabled == True, Script.cron_schedule.isnot(None)).all()
        for script in scripts:
            cron = croniter(script.cron_schedule, datetime.utcnow())
            next_run = cron.get_next(datetime)
            # Check if there is already a run scheduled for this next time
            existing = (
                db.query(ScriptRun)
                .filter(
                    ScriptRun.script_id == script.id,
                    ScriptRun.trigger_type == TriggerType.cron,
                    ScriptRun.created_at >= next_run - timedelta(seconds=59),
                    ScriptRun.created_at <= next_run + timedelta(seconds=1),
                )
                .first()
            )
            if existing:
                continue
            # No run yet; trigger
            run_svc = RunService(db)
            run_svc.trigger(
                script_id=str(script.id),
                trigger_type=TriggerType.cron,
                triggered_by=None,
            )
    finally:
        db.close()
