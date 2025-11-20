"""Enhanced logging handler to send all application logs to Loki."""

import logging
import json
from datetime import datetime, timezone
from typing import Dict, Any
from app.services.loki import LokiService
from app.config import settings


class LokiHandler(logging.Handler):
    """Custom logging handler that sends logs to Loki."""
    
    def __init__(self, level: int = logging.INFO):
        super().__init__(level)
        self.loki = LokiService()
    
    def emit(self, record: logging.LogRecord):
        """Emit a log record to Loki."""
        try:
            # Format the log message
            message = self.format(record)
            
            # Extract additional context from record
            extra_data = {}
            for key, value in record.__dict__.items():
                if key not in ['name', 'msg', 'args', 'levelname', 'levelno', 
                              'pathname', 'filename', 'module', 'lineno', 
                              'funcName', 'created', 'msecs', 'relativeCreated',
                              'thread', 'threadName', 'processName', 'process',
                              'getMessage', 'exc_info', 'exc_text', 'stack_info']:
                    extra_data[key] = value
            
            # Determine component based on logger name
            component = "application"
            if "celery" in record.name:
                component = "celery"
            elif "security" in record.name:
                component = "security"
            elif "performance" in record.name:
                component = "performance"
            elif "docker" in record.name:
                component = "docker-execution"
            
            # Create labels for Loki
            labels = {
                "component": component,
                "logger": record.name,
                "level": record.levelname,
                "module": record.module,
                "function": record.funcName,
                "line": str(record.lineno),
                **extra_data
            }
            
            # Send to Loki
            timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc)
            self.loki.push_single_log(labels, timestamp, message)
            
        except Exception as e:
            # Don't let logging errors break the application
            print(f"Failed to send log to Loki: {e}")


class StructuredLokiHandler(LokiHandler):
    """Handler that structures logs as JSON for better parsing in Loki."""
    
    def __init__(self, level: int = logging.INFO):
        super().__init__(level)
        # Set JSON formatter
        self.setFormatter(logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        ))
    
    def emit(self, record: logging.LogRecord):
        """Emit a structured log record to Loki."""
        try:
            # Create structured log entry
            log_entry = {
                "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "module": record.module,
                "function": record.funcName,
                "line": record.lineno,
                "message": record.getMessage(),
                "thread": record.thread,
                "process": record.process
            }
            
            # Add exception info if present
            if record.exc_info:
                log_entry["exception"] = self.formatException(record.exc_info)
            
            # Add stack trace if present
            if record.stack_info:
                log_entry["stack_trace"] = record.stack_info
            
            # Add any extra fields
            for key, value in record.__dict__.items():
                if key not in ['name', 'msg', 'args', 'levelname', 'levelno', 
                              'pathname', 'filename', 'module', 'lineno', 
                              'funcName', 'created', 'msecs', 'relativeCreated',
                              'thread', 'threadName', 'processName', 'process',
                              'getMessage', 'exc_info', 'exc_text', 'stack_info']:
                    log_entry[key] = value
            
            # Determine component
            component = "application"
            if "celery" in record.name:
                component = "celery"
            elif "security" in record.name:
                component = "security"
            elif "performance" in record.name:
                component = "performance"
            elif "docker" in record.name:
                component = "docker-execution"
            
            # Create labels
            labels = {
                "component": component,
                "logger": record.name,
                "level": record.levelname,
                "structured": "true"
            }
            
            # Send structured log to Loki
            message = json.dumps(log_entry, default=str)
            timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc)
            self.loki.push_single_log(labels, timestamp, message)
            
        except Exception as e:
            print(f"Failed to send structured log to Loki: {e}")


def setup_loki_logging():
    """Setup Loki logging handlers for all application logs."""
    
    # Don't setup in development unless explicitly enabled
    if settings.APP_ENV.value == "dev" and not settings.LOG_FILE:
        return
    
    # Get root logger
    root_logger = logging.getLogger()
    
    # Determine which handler to use based on log format
    if settings.LOG_FORMAT == "json":
        handler = StructuredLokiHandler(logging.INFO)
    else:
        handler = LokiHandler(logging.INFO)
    
    # Set the handler level based on configuration
    log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    handler.setLevel(log_level)
    
    # Add handler to root logger
    root_logger.addHandler(handler)
    
    # Also add to specific loggers
    loggers_to_setup = [
        'app.workers.celery_app',
        'app.services.docker_exec',
        'app.middleware.security',
        'app.middleware.logging',
        'app.middleware.performance',
        'app.api.health'
    ]
    
    for logger_name in loggers_to_setup:
        logger = logging.getLogger(logger_name)
        logger.addHandler(handler)


def get_loki_handler() -> LokiHandler:
    """Get a configured Loki handler for custom use."""
    if settings.LOG_FORMAT == "json":
        return StructuredLokiHandler()
    else:
        return LokiHandler()
