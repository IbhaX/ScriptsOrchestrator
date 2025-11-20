"""FastAPI application factory and top-level router configuration.

This module initializes the FastAPI app, includes all routers, and configures
production-ready middleware, logging, and security features.
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.api.routes_auth import router as auth_router
from app.api.routes_scripts import router as scripts_router
from app.api.routes_runs import router as runs_router
from app.api.routes_logs import router as logs_router
from app.api.routes_admin import router as admin_router
from app.api.health import router as health_router
from app.middleware.security import (
    SecurityHeadersMiddleware,
    RateLimitMiddleware,
    RequestLoggingMiddleware,
    HostValidationMiddleware,
    setup_cors_middleware
)
from app.middleware.logging import setup_logging, SecurityLogger, AuditLogger
from app.middleware.exceptions import setup_exception_handlers
from app.middleware.performance import PerformanceMiddleware, warm_cache
from app.db.session import engine
from app.db.base import Base


logger = logging.getLogger(__name__)
security_logger = SecurityLogger()
audit_logger = AuditLogger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown events.
    
    Handles database initialization, logging setup, and graceful shutdown.
    """
    # Startup
    logger.info("Application starting up...")
    
    # Setup structured logging
    log_level = "INFO" if settings.APP_ENV == "prod" else "DEBUG"
    log_file = "/app/logs/app.log" if settings.APP_ENV == "prod" else None
    setup_logging(level=log_level, log_file=log_file)
    
    # Create tables only in development (use Alembic in production)
    if settings.APP_ENV == "dev":
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables created for development")
    
    logger.info(f"Application started successfully in {settings.APP_ENV} mode")
    
    # Warm up cache for better performance
    if settings.APP_ENV.value in ["prod", "staging"]:
        warm_cache()
    
    yield
    
    # Shutdown
    logger.info("Application shutting down...")
    # Cleanup resources here
    logger.info("Application shutdown complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application with production-ready features.

    Returns:
        FastAPI: Configured application instance.
    """
    app = FastAPI(
        title="Script Scheduler API",
        description="Distributed Script Orchestration, Execution, and Centralized Logging Platform",
        version="1.0.0",
        docs_url="/docs" if settings.APP_ENV != "prod" else None,
        redoc_url="/redoc" if settings.APP_ENV != "prod" else None,
        lifespan=lifespan,
    )
    # Setup CORS with production-ready configuration
    setup_cors_middleware(app, settings.ALLOWED_HOSTS)
    
    # Add security middleware in the correct order
    if settings.APP_ENV == "prod":
        # Rate limiting (100 requests per minute per IP)
        app.add_middleware(RateLimitMiddleware, calls=100, period=60)
        
        # Host validation for security
        app.add_middleware(HostValidationMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
    
    # Request logging middleware
    app.add_middleware(RequestLoggingMiddleware)
    
    # Security headers middleware
    app.add_middleware(SecurityHeadersMiddleware)

    # Setup exception handlers
    setup_exception_handlers(app)
    
    # Add performance monitoring middleware
    app.add_middleware(PerformanceMiddleware)

    app.include_router(auth_router, prefix="/auth", tags=["auth"])
    app.include_router(scripts_router, prefix="/scripts", tags=["scripts"])
    app.include_router(runs_router, prefix="/runs", tags=["runs"])
    app.include_router(logs_router, prefix="/logs", tags=["logs"])
    app.include_router(admin_router, prefix="/admin", tags=["admin"])
    app.include_router(health_router, prefix="/health", tags=["health"])

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Enhanced health check endpoint.

        Returns:
            dict: Status response with environment and version info.
        """
        return {
            "status": "ok",
            "environment": settings.APP_ENV,
            "version": "1.0.0"
        }
    
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        """Global exception handler for unhandled errors."""
        logger.error(
            f"Unhandled exception: {exc} - Path: {request.url.path} - "
            f"Method: {request.method} - IP: {request.client.host}"
        )
        
        # Don't expose internal errors in production
        if settings.APP_ENV == "prod":
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error"}
            )
        else:
            return JSONResponse(
                status_code=500,
                content={"detail": str(exc), "type": type(exc).__name__}
            )

    return app


app = create_app()
