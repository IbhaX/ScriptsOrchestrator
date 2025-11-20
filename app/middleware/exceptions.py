"""Production-ready error handling and exception management."""

import logging
import time
import traceback
from typing import Dict, Any, Optional
from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError
from celery.exceptions import CeleryError

from app.config import settings
from app.middleware.logging import get_logger

logger = get_logger(__name__)


class ScriptSchedulerException(Exception):
    """Base exception for the Script Scheduler application."""
    
    def __init__(self, message: str, error_code: str = None, details: Dict[str, Any] = None):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)


class AuthenticationError(ScriptSchedulerException):
    """Authentication related errors."""
    
    def __init__(self, message: str = "Authentication failed", details: Dict[str, Any] = None):
        super().__init__(message, "AUTH_ERROR", details)


class AuthorizationError(ScriptSchedulerException):
    """Authorization related errors."""
    
    def __init__(self, message: str = "Access denied", details: Dict[str, Any] = None):
        super().__init__(message, "AUTHZ_ERROR", details)


class ValidationError(ScriptSchedulerException):
    """Validation related errors."""
    
    def __init__(self, message: str = "Validation failed", details: Dict[str, Any] = None):
        super().__init__(message, "VALIDATION_ERROR", details)


class DatabaseError(ScriptSchedulerException):
    """Database related errors."""
    
    def __init__(self, message: str = "Database operation failed", details: Dict[str, Any] = None):
        super().__init__(message, "DB_ERROR", details)


class ExternalServiceError(ScriptSchedulerException):
    """External service related errors (Docker, Loki, etc.)."""
    
    def __init__(self, service: str, message: str = "External service error", details: Dict[str, Any] = None):
        details = details or {}
        details["service"] = service
        super().__init__(message, "EXTERNAL_SERVICE_ERROR", details)


class ScriptExecutionError(ScriptSchedulerException):
    """Script execution related errors."""
    
    def __init__(self, message: str = "Script execution failed", details: Dict[str, Any] = None):
        super().__init__(message, "SCRIPT_EXECUTION_ERROR", details)


async def script_scheduler_exception_handler(request: Request, exc: ScriptSchedulerException):
    """Handle custom ScriptSchedulerException."""
    logger.error(
        f"ScriptSchedulerException: {exc.message} - Code: {exc.error_code} - "
        f"Path: {request.url.path} - Details: {exc.details}"
    )
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "type": "ScriptSchedulerException",
                "message": exc.message,
                "code": exc.error_code,
                "details": exc.details,
                "path": str(request.url.path)
            }
        }
    )


async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTPException with enhanced logging."""
    logger.warning(
        f"HTTPException: {exc.status_code} - {exc.detail} - "
        f"Path: {request.url.path} - Method: {request.method}"
    )
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "type": "HTTPException",
                "message": exc.detail,
                "status_code": exc.status_code,
                "path": str(request.url.path)
            }
        }
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle RequestValidationError with detailed information."""
    logger.warning(
        f"Validation error: {exc.errors()} - Path: {request.url.path} - "
        f"Method: {request.method}"
    )
    
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "type": "ValidationError",
                "message": "Request validation failed",
                "details": exc.errors(),
                "path": str(request.url.path)
            }
        }
    )


async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    """Handle database errors with appropriate responses."""
    logger.error(
        f"Database error: {str(exc)} - Path: {request.url.path} - "
        f"Method: {request.method}"
    )
    
    # Determine error type and response
    if isinstance(exc, IntegrityError):
        message = "Data integrity violation"
        status_code = status.HTTP_409_CONFLICT
    elif isinstance(exc, OperationalError):
        message = "Database operation failed"
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        message = "Database error occurred"
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    
    # Don't expose detailed database errors in production
    if settings.APP_ENV == "prod":
        detail_message = message
    else:
        detail_message = f"{message}: {str(exc)}"
    
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "type": "DatabaseError",
                "message": detail_message,
                "path": str(request.url.path)
            }
        }
    )


async def celery_exception_handler(request: Request, exc: CeleryError):
    """Handle Celery-related errors."""
    logger.error(
        f"Celery error: {str(exc)} - Path: {request.url.path} - "
        f"Method: {request.method}"
    )
    
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "error": {
                "type": "CeleryError",
                "message": "Task queue service unavailable",
                "path": str(request.url.path)
            }
        }
    )


async def general_exception_handler(request: Request, exc: Exception):
    """Handle all other unhandled exceptions."""
    logger.error(
        f"Unhandled exception: {type(exc).__name__}: {str(exc)} - "
        f"Path: {request.url.path} - Method: {request.method} - "
        f"Traceback: {traceback.format_exc()}"
    )
    
    # Don't expose internal errors in production
    if settings.APP_ENV == "prod":
        message = "Internal server error"
        details = None
    else:
        message = f"Internal server error: {str(exc)}"
        details = {
            "exception_type": type(exc).__name__,
            "traceback": traceback.format_exc()
        }
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "type": "InternalServerError",
                "message": message,
                "details": details,
                "path": str(request.url.path)
            }
        }
    )


def setup_exception_handlers(app):
    """Register all exception handlers with the FastAPI application."""
    
    # Custom exceptions
    app.add_exception_handler(ScriptSchedulerException, script_scheduler_exception_handler)
    
    # HTTP exceptions
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    
    # Validation errors
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    
    # Database errors
    app.add_exception_handler(SQLAlchemyError, database_exception_handler)
    
    # External service errors
    app.add_exception_handler(CeleryError, celery_exception_handler)
    
    # General exception handler (must be last)
    app.add_exception_handler(Exception, general_exception_handler)


class ErrorReporter:
    """Utility class for reporting errors with context."""
    
    @staticmethod
    def report_error(
        error: Exception,
        context: Dict[str, Any] = None,
        user_id: Optional[str] = None,
        request_id: Optional[str] = None
    ):
        """Report an error with additional context."""
        error_context = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "user_id": user_id,
            "request_id": request_id,
            **(context or {})
        }
        
        logger.error(f"Error reported: {error_context}")
        
        # Here you could add external error reporting (Sentry, etc.)
        # if settings.SENTRY_DSN:
        #     sentry_sdk.capture_exception(error, extra=error_context)


def create_error_response(
    message: str,
    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
    error_type: str = "Error",
    details: Dict[str, Any] = None
) -> JSONResponse:
    """Create a standardized error response."""
    
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "type": error_type,
                "message": message,
                "details": details or {},
                "timestamp": time.time()
            }
        }
    )


# Utility functions for common error scenarios
def handle_not_found(resource: str, identifier: str = None) -> HTTPException:
    """Create a not found HTTP exception."""
    message = f"{resource} not found"
    if identifier:
        message += f" with identifier: {identifier}"
    
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=message
    )


def handle_conflict(message: str) -> HTTPException:
    """Create a conflict HTTP exception."""
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=message
    )


def handle_bad_request(message: str, details: Dict[str, Any] = None) -> HTTPException:
    """Create a bad request HTTP exception."""
    content = {"detail": message}
    if details:
        content["details"] = details
    
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=content
    )
