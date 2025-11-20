"""Production-ready logging configuration."""

import logging
import logging.config
import logging.handlers
import sys
from pathlib import Path
from typing import Any, Dict


def setup_logging(
    level: str = "INFO",
    log_format: str = None,
    log_file: str = None,
    enable_loki: bool = True
) -> None:
    """Setup structured logging for production.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_format: Custom log format string
        log_file: Path to log file (optional)
        enable_loki: Whether to enable Loki logging (default: True)
    """
    if not log_format:
        log_format = (
            "%(asctime)s - %(name)s - %(levelname)s - "
            "%(funcName)s:%(lineno)d - %(message)s"
        )
    
    # Base configuration
    config: Dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "format": log_format,
            },
            "json": {
                "()": "pythonjsonlogger.jsonlogger.JsonFormatter",
                "format": (
                    "%(asctime)s %(name)s %(levelname)s %(funcName)s %(lineno)d "
                    "%(message)s %(pathname)s %(module)s %(process)d %(thread)d"
                ),
            },
            "detailed": {
                "format": (
                    "%(asctime)s - %(name)s - %(levelname)s - "
                    "%(funcName)s:%(lineno)d - %(process)d:%(thread)d - %(message)s"
                ),
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": level,
                "formatter": "default",
                "stream": sys.stdout,
            },
            "console_json": {
                "class": "logging.StreamHandler",
                "level": level,
                "formatter": "json",
                "stream": sys.stdout,
            },
        },
        "loggers": {
            "": {  # Root logger
                "level": level,
                "handlers": ["console"],
            },
            "uvicorn": {
                "level": "INFO",
                "handlers": ["console"],
                "propagate": False,
            },
            "uvicorn.access": {
                "level": "INFO",
                "handlers": ["console"],
                "propagate": False,
            },
            "sqlalchemy.engine": {
                "level": "WARNING",
                "handlers": ["console"],
                "propagate": False,
            },
            "celery": {
                "level": "INFO",
                "handlers": ["console"],
                "propagate": False,
            },
            "docker": {
                "level": "INFO",
                "handlers": ["console"],
                "propagate": False,
            },
        },
    }
    
    # Add file handler if log_file is specified
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        config["handlers"]["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "level": level,
            "formatter": "detailed",
            "filename": log_file,
            "maxBytes": 10485760,  # 10MB
            "backupCount": 5,
            "encoding": "utf8",
        }
        
        # Add file handler to all loggers
        for logger_config in config["loggers"].values():
            logger_config["handlers"].append("file")
    
    # Use JSON formatter in production
    if level.upper() in ("INFO", "WARNING", "ERROR", "CRITICAL"):
        config["handlers"]["console"]["formatter"] = "json"
        config["loggers"][""]["handlers"] = ["console_json"]
    
    # Apply logging configuration
    logging.config.dictConfig(config)
    
    # Setup Loki handler if enabled and not in development
    if enable_loki and level.upper() != "DEBUG":
        try:
            from app.middleware.loki_handler import setup_loki_logging
            setup_loki_logging()
        except ImportError as e:
            # Loki handler not available, skip setup
            logging.getLogger(__name__).warning(f"Loki logging not available: {e}")
        except Exception as e:
            # Failed to setup Loki, log but don't break
            logging.getLogger(__name__).error(f"Failed to setup Loki logging: {e}")


class SecurityLogger:
    """Specialized logger for security events."""
    
    def __init__(self):
        self.logger = logging.getLogger("security")
    
    def log_auth_attempt(self, username: str, ip: str, success: bool):
        """Log authentication attempts."""
        if success:
            self.logger.info(f"Authentication successful - User: {username} - IP: {ip}")
        else:
            self.logger.warning(f"Authentication failed - User: {username} - IP: {ip}")
    
    def log_permission_denied(self, user: str, resource: str, action: str, ip: str):
        """Log permission denied events."""
        self.logger.warning(
            f"Permission denied - User: {user} - Resource: {resource} - "
            f"Action: {action} - IP: {ip}"
        )
    
    def log_suspicious_activity(self, description: str, ip: str, details: dict = None):
        """Log suspicious activity."""
        self.logger.error(
            f"Suspicious activity - IP: {ip} - Description: {description} - "
            f"Details: {details or {}}"
        )
    
    def log_script_execution(self, script_id: str, user: str, success: bool):
        """Log script execution events."""
        status = "completed" if success else "failed"
        self.logger.info(f"Script execution {status} - Script: {script_id} - User: {user}")


class AuditLogger:
    """Logger for audit trail."""
    
    def __init__(self):
        self.logger = logging.getLogger("audit")
    
    def log_data_change(self, table: str, record_id: str, action: str, user: str, changes: dict = None):
        """Log data changes for audit purposes."""
        self.logger.info(
            f"Data change - Table: {table} - ID: {record_id} - Action: {action} - "
            f"User: {user} - Changes: {changes or {}}"
        )
    
    def log_configuration_change(self, component: str, setting: str, old_value: str, new_value: str, user: str):
        """Log configuration changes."""
        self.logger.info(
            f"Configuration change - Component: {component} - Setting: {setting} - "
            f"Old value: {old_value} - New value: {new_value} - User: {user}"
        )


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance with the specified name."""
    return logging.getLogger(name)
