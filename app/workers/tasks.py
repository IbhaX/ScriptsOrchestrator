from celery import current_task
from app.workers.celery_app import celery_app, loki_service
from app.db.session import SessionLocal
from app.db.models.script import Script
from app.db.models.script_run import ScriptRun, RunStatus, FailureCause
from app.services.docker_exec import DockerExecutionService
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=3)
def execute_script_run(self, run_id: str):
    """Execute a script run and log all events to Loki."""
    db = SessionLocal()
    task_id = self.request.id
    worker_name = self.request.hostname
    
    try:
        # Log task start
        loki_service.push_celery_log(
            worker_name=worker_name,
            task_id=task_id,
            task_name="execute_script_run",
            message=f"Starting script execution for run_id: {run_id}",
            level="INFO"
        )
        
        run = db.query(ScriptRun).filter(ScriptRun.id == run_id).first()
        if not run:
            loki_service.push_celery_log(
                worker_name=worker_name,
                task_id=task_id,
                task_name="execute_script_run",
                message=f"Script run not found: {run_id}",
                level="ERROR"
            )
            return
            
        if run.status != RunStatus.queued:
            loki_service.push_celery_log(
                worker_name=worker_name,
                task_id=task_id,
                task_name="execute_script_run",
                message=f"Script run {run_id} not in queued status: {run.status}",
                level="WARNING"
            )
            return
            
        # Mark running
        run.status = RunStatus.running
        run.started_at = datetime.utcnow()
        db.commit()
        
        loki_service.push_celery_log(
            worker_name=worker_name,
            task_id=task_id,
            task_name="execute_script_run",
            message=f"Script run {run_id} marked as running",
            level="INFO"
        )
        
        script = db.query(Script).filter(Script.id == run.script_id).first()
        if not script:
            run.status = RunStatus.failed
            run.failure_cause = FailureCause.unknown
            run.finished_at = datetime.utcnow()
            db.commit()
            
            loki_service.push_celery_log(
                worker_name=worker_name,
                task_id=task_id,
                task_name="execute_script_run",
                message=f"Script not found for run_id: {run_id}",
                level="ERROR"
            )
            return
            
        # Prepare env overrides from snapshot (non-secret only)
        env_overrides = {}
        env_snapshot = json.loads(run.env_snapshot or "{}")
        for k, v in env_snapshot.items():
            if v != "***":
                env_overrides[k] = v
                
        loki_service.push_celery_log(
            worker_name=worker_name,
            task_id=task_id,
            task_name="execute_script_run",
            message=f"Executing script {script.name} (id: {script.id}) for run {run_id}",
            level="INFO"
        )
        
        # Run container
        docker_svc = DockerExecutionService()
        exit_code, failure_cause, container_id, timed_out = docker_svc.run_script_in_container(
            run_id=str(run.id), script=script, env_overrides=env_overrides
        )
        
        run.exit_code = exit_code
        run.container_id = container_id
        run.finished_at = datetime.utcnow()
        
        if timed_out:
            run.status = RunStatus.timeout
            run.failure_cause = FailureCause.timeout
            loki_service.push_celery_log(
                worker_name=worker_name,
                task_id=task_id,
                task_name="execute_script_run",
                message=f"Script run {run_id} timed out",
                level="WARNING"
            )
        elif exit_code == 0:
            run.status = RunStatus.succeeded
            loki_service.push_celery_log(
                worker_name=worker_name,
                task_id=task_id,
                task_name="execute_script_run",
                message=f"Script run {run_id} completed successfully",
                level="INFO"
            )
        else:
            if failure_cause in {FailureCause.repo_error, FailureCause.docker_error} and run.retry_count < run.max_retries:
                run.retry_count += 1
                run.status = RunStatus.queued
                run.started_at = None
                run.finished_at = None
                run.exit_code = None
                run.container_id = None
                run.failure_cause = None
                db.commit()
                
                loki_service.push_celery_log(
                    worker_name=worker_name,
                    task_id=task_id,
                    task_name="execute_script_run",
                    message=f"Script run {run_id} failed, scheduling retry {run.retry_count}/{run.max_retries}",
                    level="WARNING"
                )
                
                # Retry with exponential backoff
                countdown = 2 ** run.retry_count * 60
                self.retry(countdown=countdown, max_retries=run.max_retries)
                return
            else:
                run.status = RunStatus.failed
                run.failure_cause = failure_cause or FailureCause.script_error
                loki_service.push_celery_log(
                    worker_name=worker_name,
                    task_id=task_id,
                    task_name="execute_script_run",
                    message=f"Script run {run_id} failed with cause: {failure_cause}",
                    level="ERROR"
                )
        db.commit()
        
    except Exception as exc:
        run.status = RunStatus.failed
        run.failure_cause = FailureCause.unknown
        run.finished_at = datetime.utcnow()
        db.commit()
        
        loki_service.push_error_log(
            component="celery-task",
            error_type=type(exc).__name__,
            error_message=str(exc),
            task_id=task_id,
            task_name="execute_script_run",
            run_id=run_id,
            worker_name=worker_name
        )
        
        raise self.retry(exc=exc, countdown=60, max_retries=3)
    finally:
        db.close()
