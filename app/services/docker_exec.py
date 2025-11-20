import docker
import os
import json
import uuid
from datetime import datetime, timezone
from typing import Tuple, Optional
from app.config import settings
from app.services.loki import LokiService
from app.db.models.script import Script
from app.db.models.script_run import ScriptRun, RunStatus, FailureCause
from app.db.models.script_env import ScriptEnv
from app.db.session import SessionLocal
from cryptography.fernet import Fernet


class DockerExecutionService:
    def __init__(self):
        self.client = docker.from_env()
        self.loki = LokiService()
        self.cipher = Fernet(settings.ENCRYPTION_KEY)

    def run_script_in_container(self, run_id: str, script: Script, env_overrides: dict = None) -> Tuple[int, Optional[FailureCause], str, bool]:
        # Build environment
        db = SessionLocal()
        env_rows = db.query(ScriptEnv).filter(ScriptEnv.script_id == script.id).all()
        env = {}
        for e in env_rows:
            if e.is_secret:
                env[e.key] = self.cipher.decrypt(e.value.encode()).decode()
            else:
                env[e.key] = e.value
        if env_overrides:
            for k, v in env_overrides.items():
                env[k] = v
        # Add runtime vars
        env.update(
            {
                "SCRIPT_REPO_URL": script.repo_url,
                "SCRIPT_BRANCH": script.branch,
                "SCRIPT_ENTRYPOINT": script.entrypoint,
                "RUN_ID": run_id,
                "SCRIPT_ID": str(script.id),
            }
        )
        # Container config
        container_name = f"script-run-{run_id}"
        labels = {
            "script_id": str(script.id),
            "run_id": run_id,
            "job": script.name,
            "env": settings.APP_ENV,
        }
        try:
            container = self.client.containers.run(
                image=script.container_image,
                command=["/bin/sh", "-c", "/runner/start.sh"],
                name=container_name,
                environment=env,
                detach=True,
                network_disabled=settings.DEFAULT_NETWORK_DISABLED,
                mem_limit=settings.DEFAULT_MEMORY_LIMIT,
                nano_cpus=int(float(settings.DEFAULT_CPU_LIMIT) * 1e9),
                labels=labels,
            )
            # Stream logs to Loki
            exit_code, failure_cause, timed_out = self._stream_logs(container, labels, script.timeout_seconds)
            # Cleanup
            container.remove(force=True)
            return exit_code, failure_cause, container.id, timed_out
        except docker.errors.APIError as e:
            return 1, FailureCause.docker_error, None, False
        except Exception as e:
            return 1, FailureCause.unknown, None, False

    def _stream_logs(self, container, labels: dict, timeout_seconds: int) -> Tuple[int, Optional[FailureCause], bool]:
        """Stream container logs to Loki with enhanced metadata."""
        start = datetime.now(timezone.utc)
        logs = []
        
        # Enhanced labels for better log organization
        enhanced_labels = {
            **labels,
            "component": "script-execution",
            "container_name": container.name,
            "container_image": container.image.tags[0] if container.image.tags else "unknown",
            "started_at": start.isoformat()
        }
        
        try:
            for chunk in container.logs(stream=True, follow=True, stdout=True, stderr=True, timestamps=True):
                ts_str, line = chunk.decode().split(" ", 1)
                ts = datetime.fromisoformat(ts_str.rstrip("Z"))
                logs.append((ts, line))
                
                # Determine if stdout or stderr based on content or container inspection
                stream = "stderr" if "ERROR" in line.upper() or "TRACEBACK" in line.upper() else "stdout"
                
                # Push to Loki with enhanced metadata
                self.loki.push_script_log(
                    run_id=labels.get("run_id", "unknown"),
                    script_id=labels.get("script_id", "unknown"),
                    script_name=labels.get("job", "unknown"),
                    container_id=container.id,
                    message=line.rstrip(),
                    stream=stream
                )
                
                # Timeout check
                if (datetime.now(timezone.utc) - start).total_seconds() > timeout_seconds:
                    self.loki.push_script_log(
                        run_id=labels.get("run_id", "unknown"),
                        script_id=labels.get("script_id", "unknown"),
                        script_name=labels.get("job", "unknown"),
                        container_id=container.id,
                        message=f"Script execution timed out after {timeout_seconds} seconds",
                        stream="system"
                    )
                    container.stop()
                    return 1, FailureCause.timeout, True
                    
            # Wait for container to exit and log completion
            container.wait()
            exit_code = container.attrs["State"]["ExitCode"]
            failure_cause = FailureCause.script_error if exit_code != 0 else None
            
            # Log execution completion
            status_msg = f"Script execution completed with exit code {exit_code}"
            if failure_cause:
                status_msg += f" (failure cause: {failure_cause.value})"
                
            self.loki.push_script_log(
                run_id=labels.get("run_id", "unknown"),
                script_id=labels.get("script_id", "unknown"),
                script_name=labels.get("job", "unknown"),
                container_id=container.id,
                message=status_msg,
                stream="system"
            )
            
            return exit_code, failure_cause, False
            
        except Exception as e:
            # Log the error to Loki
            self.loki.push_error_log(
                component="script-execution",
                error_type=type(e).__name__,
                error_message=str(e),
                run_id=labels.get("run_id", "unknown"),
                script_id=labels.get("script_id", "unknown"),
                container_id=container.id
            )
            return 1, FailureCause.unknown, False

    @staticmethod
    def generate_startup_script() -> str:
        return """#!/bin/sh
set -e
WORKDIR=/tmp/script-run
mkdir -p "$WORKDIR"
cd "$WORKDIR"
git clone --branch "$SCRIPT_BRANCH" --depth 1 "$SCRIPT_REPO_URL" repo
cd repo
if [ -f "requirements.txt" ]; then
  pip install --no-cache-dir -r requirements.txt
fi
python "$SCRIPT_ENTRYPOINT"
"""
