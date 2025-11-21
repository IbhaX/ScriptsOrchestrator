import docker
import os
import json
import uuid
import tempfile
import shutil
from datetime import datetime, timezone
from typing import Tuple, Optional
from app.config import settings
from app.services.loki import LokiService
from app.db.models.script import Script
from app.db.models.script_run import ScriptRun, RunStatus, FailureCause
from app.db.models.script_env import ScriptEnv
from app.db.session import SessionLocal
from cryptography.fernet import Fernet
import logging

logger = logging.getLogger(__name__)


class DockerExecutionService:
    def __init__(self):
        self.client = docker.from_env()
        self.loki = LokiService()
        self.cipher = Fernet(settings.ENCRYPTION_KEY)

    def run_script_in_container(self, run_id: str, script: Script, env_overrides: dict = None) -> Tuple[int, Optional[FailureCause], str, bool]:
        # Build environment with security validation
        db = SessionLocal()
        try:
            env_rows = db.query(ScriptEnv).filter(ScriptEnv.script_id == script.id).all()
            env = {}
            
            # Validate and decrypt environment variables
            for e in env_rows:
                if not self._validate_env_key(e.key):
                    logger.warning(f"Invalid environment variable key: {e.key}")
                    return 1, FailureCause.script_error, None, False
                
                if e.is_secret:
                    try:
                        env[e.key] = self.cipher.decrypt(e.value.encode()).decode()
                    except Exception as decrypt_error:
                        logger.error(f"Failed to decrypt secret {e.key}: {decrypt_error}")
                        return 1, FailureCause.script_error, None, False
                else:
                    env[e.key] = e.value
            
            # Apply overrides with validation
            if env_overrides:
                for k, v in env_overrides.items():
                    if self._validate_env_key(k) and self._validate_env_value(v):
                        env[k] = v
            
            # Add secure runtime variables
            env.update({
                "SCRIPT_REPO_URL": script.repo_url,
                "SCRIPT_BRANCH": script.branch,
                "SCRIPT_ENTRYPOINT": script.entrypoint,
                "RUN_ID": run_id,
                "SCRIPT_ID": str(script.id),
                "PYTHONUNBUFFERED": "1",  # Ensure Python output is not buffered
                "PYTHONDONTWRITEBYTECODE": "1",  # Prevent .pyc files
            })
            
            # Create temporary workspace for better isolation
            with tempfile.TemporaryDirectory() as temp_dir:
                # Enhanced container configuration with security
                container_name = f"script-run-{run_id[:8]}"  # Shorter name for security
                labels = {
                    "script_id": str(script.id),
                    "run_id": run_id,
                    "job": script.name,
                    "env": settings.APP_ENV,
                    "managed_by": "script-scheduler"
                }
                
                # Security-focused container configuration
                container_config = {
                    "image": script.container_image,
                    "command": ["/bin/sh", "-c", "/runner/start.sh"],
                    "name": container_name,
                    "environment": env,
                    "detach": True,
                    "labels": labels,
                    # Enhanced security settings
                    "network_disabled": settings.DEFAULT_NETWORK_DISABLED,
                    "read_only": True,  # Read-only filesystem
                    "tmpfs": {
                        "/tmp": "rw,noexec,nosuid,size=100m",
                        "/var/tmp": "rw,noexec,nosuid,size=50m"
                    },
                    # Resource limits
                    "mem_limit": settings.DEFAULT_MEMORY_LIMIT,
                    "nano_cpus": int(float(settings.DEFAULT_CPU_LIMIT) * 1e9),
                    # Security options
                    "security_opt": ["no-new-privileges:true"],
                    "cap_drop": ["ALL"],  # Drop all capabilities
                    "cap_add": ["CHOWN", "DAC_OVERRIDE"],  # Add only necessary capabilities
                    # User isolation
                    "user": "nobody",  # Run as non-root user
                    # Health check
                    "healthcheck": {
                        "test": ["CMD", "test", "-f", "/tmp/script-run/complete"],
                        "interval": 10000000000,  # 10 seconds in nanoseconds
                        "timeout": 5000000000,    # 5 seconds in nanoseconds
                        "retries": 3
                    }
                }
                
                try:
                    logger.info(f"Starting container {container_name} for script {script.name}")
                    container = self.client.containers.run(**container_config)
                    
                    # Stream logs with enhanced security monitoring
                    exit_code, failure_cause, timed_out = self._stream_logs_enhanced(
                        container, labels, script.timeout_seconds, run_id
                    )
                    
                    # Cleanup with timeout
                    try:
                        container.remove(force=True, timeout=10)
                    except Exception as cleanup_error:
                        logger.warning(f"Container cleanup failed: {cleanup_error}")
                        # Force remove if timeout fails
                        try:
                            container.remove(force=True)
                        except:
                            pass
                    
                    return exit_code, failure_cause, container.id, timed_out
                    
                except docker.errors.APIError as e:
                    logger.error(f"Docker API error: {e}")
                    return 1, FailureCause.docker_error, None, False
                except Exception as e:
                    logger.error(f"Unexpected error in container execution: {e}")
                    return 1, FailureCause.unknown, None, False
                    
        finally:
            db.close()
    
    def _validate_env_key(self, key: str) -> bool:
        """Validate environment variable key for security."""
        if not key or len(key) > 255:
            return False
        
        # Allow only alphanumeric, underscores, and no special characters
        import re
        pattern = r'^[a-zA-Z_][a-zA-Z0-9_]*$'
        return bool(re.match(pattern, key))
    
    def _validate_env_value(self, value: str) -> bool:
        """Validate environment variable value for security."""
        if not value:
            return True
        
        if len(value) > 10000:  # Reasonable length limit
            return False
        
        # Check for suspicious patterns
        suspicious_patterns = [
            '$(', '${', '`', '&', '|', ';', '<', '>', '"', "'",
            'curl', 'wget', 'nc', 'netcat', 'ssh', 'ftp', 'telnet'
        ]
        
        value_lower = value.lower()
        for pattern in suspicious_patterns:
            if pattern in value_lower:
                logger.warning(f"Suspicious pattern in environment value: {pattern}")
                return False
        
        return True

    def _stream_logs_enhanced(self, container, labels: dict, timeout_seconds: int, run_id: str) -> Tuple[int, Optional[FailureCause], bool]:
        """Enhanced log streaming with security monitoring and anomaly detection."""
        start = datetime.now(timezone.utc)
        logs = []
        security_violations = []
        
        # Enhanced labels for better log organization
        enhanced_labels = {
            **labels,
            "component": "script-execution",
            "container_name": container.name,
            "container_image": container.image.tags[0] if container.image.tags else "unknown",
            "started_at": start.isoformat()
        }
        
        # Security monitoring patterns
        suspicious_patterns = [
            r'(?i)(password|secret|key|token)\s*[:=]\s*["\']?[\w\-]+["\']?',
            r'(?i)(curl|wget|nc|netcat|ssh|ftp|telnet)\s+',
            r'(?i)(rm\s+-rf|dd\s+if=/dev/zero|mkfs)',
            r'(?i)(sudo|su\s+|chmod\s+777)',
            r'(?i)(/etc/passwd|/etc/shadow|/etc/hosts)',
            r'(?i)(python\s+-c|perl\s+-e|ruby\s+-e)',
            r'(?i)(eval|exec|system|popen)',
            r'(?i)(base64|hex|xxd)\s+',
        ]
        
        try:
            for chunk in container.logs(stream=True, follow=True, stdout=True, stderr=True, timestamps=True):
                ts_str, line = chunk.decode().split(" ", 1)
                ts = datetime.fromisoformat(ts_str.rstrip("Z"))
                logs.append((ts, line))
                
                # Security analysis of log output
                line_stripped = line.strip()
                for pattern in suspicious_patterns:
                    import re
                    if re.search(pattern, line_stripped):
                        security_violations.append({
                            "timestamp": ts.isoformat(),
                            "pattern": pattern,
                            "line": line_stripped[:200]  # Truncate for storage
                        })
                        logger.warning(f"Security violation detected in container output: {pattern}")
                
                # Determine stream type with enhanced detection
                stream = "stderr"
                error_indicators = ["ERROR", "TRACEBACK", "EXCEPTION", "FAILED", "CRITICAL", "FATAL"]
                warning_indicators = ["WARNING", "WARN", "CAUTION"]
                
                line_upper = line.upper()
                if any(indicator in line_upper for indicator in error_indicators):
                    stream = "stderr"
                elif any(indicator in line_upper for indicator in warning_indicators):
                    stream = "stderr"  # Treat warnings as stderr for monitoring
                else:
                    stream = "stdout"
                
                # Push to Loki with enhanced metadata
                self.loki.push_script_log(
                    run_id=labels.get("run_id", "unknown"),
                    script_id=labels.get("script_id", "unknown"),
                    script_name=labels.get("job", "unknown"),
                    container_id=container.id,
                    message=line.rstrip(),
                    stream=stream
                )
                
                # Enhanced timeout check with resource monitoring
                elapsed = (datetime.now(timezone.utc) - start).total_seconds()
                if elapsed > timeout_seconds:
                    self.loki.push_script_log(
                        run_id=labels.get("run_id", "unknown"),
                        script_id=labels.get("script_id", "unknown"),
                        script_name=labels.get("job", "unknown"),
                        container_id=container.id,
                        message=f"Script execution timed out after {timeout_seconds} seconds",
                        stream="system"
                    )
                    
                    # Log security violations if any
                    if security_violations:
                        self.loki.push_script_log(
                            run_id=labels.get("run_id", "unknown"),
                            script_id=labels.get("script_id", "unknown"),
                            script_name=labels.get("job", "unknown"),
                            container_id=container.id,
                            message=f"Security violations detected: {len(security_violations)}",
                            stream="security"
                        )
                    
                    try:
                        container.stop(timeout=5)
                    except:
                        pass  # Container might already be stopped
                    
                    return 1, FailureCause.timeout, True
            
            # Wait for container to exit and get detailed status
            container.wait(timeout=30)  # Add timeout to wait
            exit_code = container.attrs["State"]["ExitCode"]
            
            # Determine failure cause with enhanced analysis
            failure_cause = None
            if exit_code != 0:
                if security_violations:
                    failure_cause = FailureCause.security_violation
                elif exit_code == 137:  # Killed (likely OOM)
                    failure_cause = FailureCause.resource_limit
                elif exit_code == 125:  # Docker daemon error
                    failure_cause = FailureCause.docker_error
                elif exit_code == 126:  # Container command not executable
                    failure_cause = FailureCause.script_error
                elif exit_code == 127:  # Container command not found
                    failure_cause = FailureCause.script_error
                else:
                    failure_cause = FailureCause.script_error
            
            # Enhanced completion logging
            status_msg = f"Script execution completed with exit code {exit_code}"
            if failure_cause:
                status_msg += f" (failure cause: {failure_cause.value})"
            
            if security_violations:
                status_msg += f" ({len(security_violations)} security violations detected)"
            
            self.loki.push_script_log(
                run_id=labels.get("run_id", "unknown"),
                script_id=labels.get("script_id", "unknown"),
                script_name=labels.get("job", "unknown"),
                container_id=container.id,
                message=status_msg,
                stream="system"
            )
            
            # Log security violations separately if any
            for violation in security_violations:
                self.loki.push_script_log(
                    run_id=labels.get("run_id", "unknown"),
                    script_id=labels.get("script_id", "unknown"),
                    script_name=labels.get("job", "unknown"),
                    container_id=container.id,
                    message=f"Security violation: {violation['pattern']} - {violation['line']}",
                    stream="security"
                )
            
            return exit_code, failure_cause, False
            
        except Exception as e:
            # Enhanced error logging
            error_details = {
                "error_type": type(e).__name__,
                "error_message": str(e),
                "container_id": container.id,
                "elapsed_time": (datetime.now(timezone.utc) - start).total_seconds(),
                "security_violations": len(security_violations)
            }
            
            self.loki.push_error_log(
                component="script-execution",
                error_type=type(e).__name__,
                error_message=str(e),
                run_id=labels.get("run_id", "unknown"),
                script_id=labels.get("script_id", "unknown"),
                container_id=container.id
            )
            
            # Log security violations even on error
            for violation in security_violations:
                self.loki.push_script_log(
                    run_id=labels.get("run_id", "unknown"),
                    script_id=labels.get("script_id", "unknown"),
                    script_name=labels.get("job", "unknown"),
                    container_id=container.id,
                    message=f"Security violation during error: {violation['pattern']} - {violation['line']}",
                    stream="security"
                )
            
            return 1, FailureCause.unknown, False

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
