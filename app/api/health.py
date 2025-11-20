"""Production-ready health check and monitoring endpoints."""

import asyncio
import logging
import time
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.db.session import get_db
from app.workers.celery_app import celery_app
from app.config import settings
from app.middleware.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


class HealthCheckResult:
    """Health check result model."""
    
    def __init__(self, service: str, status: str, details: Dict[str, Any] = None):
        self.service = service
        self.status = status
        self.details = details or {}
        self.timestamp = time.time()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON response."""
        return {
            "service": self.service,
            "status": self.status,
            "details": self.details,
            "timestamp": self.timestamp
        }


async def check_database_health(db: Session) -> HealthCheckResult:
    """Check database connectivity and performance."""
    try:
        start_time = time.time()
        result = db.execute(text("SELECT 1"))
        result.fetchone()
        response_time = time.time() - start_time
        
        # Get connection pool info
        pool_status = {
            "response_time_ms": round(response_time * 1000, 2),
            "status": "healthy" if response_time < 1.0 else "slow"
        }
        
        return HealthCheckResult("database", "healthy", pool_status)
    
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return HealthCheckResult("database", "unhealthy", {"error": str(e)})


async def check_redis_health() -> HealthCheckResult:
    """Check Redis connectivity."""
    try:
        import redis
        start_time = time.time()
        
        # Parse Redis URL and create client
        redis_client = redis.from_url(settings.CELERY_BROKER_URL)
        redis_client.ping()
        response_time = time.time() - start_time
        
        # Get Redis info
        info = redis_client.info()
        pool_status = {
            "response_time_ms": round(response_time * 1000, 2),
            "connected_clients": info.get("connected_clients", 0),
            "used_memory": info.get("used_memory_human", "unknown"),
            "status": "healthy" if response_time < 0.5 else "slow"
        }
        
        return HealthCheckResult("redis", "healthy", pool_status)
    
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        return HealthCheckResult("redis", "unhealthy", {"error": str(e)})


async def check_celery_health() -> HealthCheckResult:
    """Check Celery worker health."""
    try:
        start_time = time.time()
        
        # Check if we can inspect workers
        inspect = celery_app.control.inspect()
        stats = inspect.stats()
        
        if not stats:
            return HealthCheckResult("celery", "unhealthy", {"error": "No workers available"})
        
        response_time = time.time() - start_time
        worker_count = len(stats)
        
        # Calculate active tasks
        active_tasks = inspect.active()
        active_task_count = sum(len(tasks) for tasks in active_tasks.values()) if active_tasks else 0
        
        pool_status = {
            "response_time_ms": round(response_time * 1000, 2),
            "worker_count": worker_count,
            "active_tasks": active_task_count,
            "workers": list(stats.keys()),
            "status": "healthy" if worker_count > 0 else "unhealthy"
        }
        
        return HealthCheckResult("celery", "healthy", pool_status)
    
    except Exception as e:
        logger.error(f"Celery health check failed: {e}")
        return HealthCheckResult("celery", "unhealthy", {"error": str(e)})


async def check_loki_health() -> HealthCheckResult:
    """Check Loki service health."""
    try:
        import httpx
        start_time = time.time()
        
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{settings.LOKI_PUSH_URL.replace('/push', '/ready')}")
            response.raise_for_status()
        
        response_time = time.time() - start_time
        
        pool_status = {
            "response_time_ms": round(response_time * 1000, 2),
            "status_code": response.status_code,
            "status": "healthy" if response_time < 2.0 else "slow"
        }
        
        return HealthCheckResult("loki", "healthy", pool_status)
    
    except Exception as e:
        logger.error(f"Loki health check failed: {e}")
        return HealthCheckResult("loki", "unhealthy", {"error": str(e)})


async def check_docker_health() -> HealthCheckResult:
    """Check Docker daemon health."""
    try:
        import docker
        start_time = time.time()
        
        client = docker.from_env()
        client.ping()
        response_time = time.time() - start_time
        
        # Get Docker info
        info = client.info()
        container_count = len(client.containers.list(all=True))
        
        pool_status = {
            "response_time_ms": round(response_time * 1000, 2),
            "docker_version": info.get("Version", "unknown"),
            "container_count": container_count,
            "status": "healthy" if response_time < 1.0 else "slow"
        }
        
        return HealthCheckResult("docker", "healthy", pool_status)
    
    except Exception as e:
        logger.error(f"Docker health check failed: {e}")
        return HealthCheckResult("docker", "unhealthy", {"error": str(e)})


@router.get("/health", summary="Basic Health Check")
async def health_check():
    """Basic health check endpoint."""
    return {
        "status": "healthy",
        "environment": settings.APP_ENV,
        "version": "1.0.0",
        "timestamp": time.time()
    }


@router.get("/health/detailed", summary="Detailed Health Check")
async def detailed_health_check(db: Session = Depends(get_db)):
    """Comprehensive health check of all system components."""
    
    # Run all health checks in parallel
    health_checks = await asyncio.gather(
        check_database_health(db),
        check_redis_health(),
        check_celery_health(),
        check_loki_health(),
        check_docker_health(),
        return_exceptions=True
    )
    
    # Process results
    results = {}
    overall_healthy = True
    
    for check in health_checks:
        if isinstance(check, Exception):
            logger.error(f"Health check exception: {check}")
            continue
        
        results[check.service] = check.to_dict()
        if check.status != "healthy":
            overall_healthy = False
    
    # Determine overall status
    overall_status = "healthy" if overall_healthy else "unhealthy"
    
    return {
        "status": overall_status,
        "environment": settings.APP_ENV,
        "version": "1.0.0",
        "timestamp": time.time(),
        "services": results
    }


@router.get("/health/{service}", summary="Service-Specific Health Check")
async def service_health_check(service: str, db: Session = Depends(get_db)):
    """Health check for a specific service."""
    
    service_checks = {
        "database": check_database_health(db),
        "redis": check_redis_health(),
        "celery": check_celery_health(),
        "loki": check_loki_health(),
        "docker": check_docker_health(),
    }
    
    if service not in service_checks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Service '{service}' not found. Available services: {list(service_checks.keys())}"
        )
    
    try:
        result = await service_checks[service]
        return result.to_dict()
    
    except Exception as e:
        logger.error(f"Service health check failed for {service}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Health check failed for service '{service}': {str(e)}"
        )


@router.get("/metrics", summary="System Metrics")
async def get_metrics(db: Session = Depends(get_db)):
    """Get system metrics and performance data."""
    try:
        # Get database metrics
        db_stats = db.execute(text("""
            SELECT 
                schemaname,
                tablename,
                n_tup_ins as inserts,
                n_tup_upd as updates,
                n_tup_del as deletes,
                n_live_tup as live_tuples,
                n_dead_tup as dead_tuples
            FROM pg_stat_user_tables 
            LIMIT 10
        """)).fetchall()
        
        # Get Celery metrics
        inspect = celery_app.control.inspect()
        active_tasks = inspect.active() or {}
        scheduled_tasks = inspect.scheduled() or {}
        
        metrics = {
            "timestamp": time.time(),
            "database": {
                "table_stats": [
                    {
                        "schema": row[0],
                        "table": row[1],
                        "inserts": row[2],
                        "updates": row[3],
                        "deletes": row[4],
                        "live_tuples": row[5],
                        "dead_tuples": row[6]
                    }
                    for row in db_stats
                ]
            },
            "celery": {
                "active_tasks": sum(len(tasks) for tasks in active_tasks.values()),
                "scheduled_tasks": sum(len(tasks) for tasks in scheduled_tasks.values()),
                "worker_count": len(active_tasks)
            }
        }
        
        return metrics
    
    except Exception as e:
        logger.error(f"Failed to get metrics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve metrics: {str(e)}"
        )
