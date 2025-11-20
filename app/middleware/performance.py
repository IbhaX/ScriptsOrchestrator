"""Performance optimization and caching utilities for production deployment."""

import time
import hashlib
import json
from typing import Any, Optional, Union, Callable
from functools import wraps
from fastapi import Request, Response
from starlette.responses import JSONResponse

import redis
from app.config import settings
from app.middleware.logging import get_logger

logger = get_logger(__name__)

# Redis client for caching
redis_client = redis.from_url(settings.CELERY_BROKER_URL, decode_responses=True)


class CacheManager:
    """Production-ready cache manager with Redis backend."""
    
    def __init__(self, redis_client: redis.Redis, default_ttl: int = 3600):
        self.redis = redis_client
        self.default_ttl = default_ttl
        self.key_prefix = "script_scheduler:"
    
    def _make_key(self, key: str) -> str:
        """Create a namespaced cache key."""
        return f"{self.key_prefix}{key}"
    
    def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        try:
            cached_value = self.redis.get(self._make_key(key))
            if cached_value:
                return json.loads(cached_value)
            return None
        except Exception as e:
            logger.error(f"Cache get error for key {key}: {e}")
            return None
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """Set value in cache."""
        try:
            ttl = ttl or self.default_ttl
            serialized_value = json.dumps(value, default=str)
            return self.redis.setex(self._make_key(key), ttl, serialized_value)
        except Exception as e:
            logger.error(f"Cache set error for key {key}: {e}")
            return False
    
    def delete(self, key: str) -> bool:
        """Delete value from cache."""
        try:
            return bool(self.redis.delete(self._make_key(key)))
        except Exception as e:
            logger.error(f"Cache delete error for key {key}: {e}")
            return False
    
    def clear_pattern(self, pattern: str) -> int:
        """Clear keys matching a pattern."""
        try:
            keys = self.redis.keys(f"{self.key_prefix}{pattern}")
            if keys:
                return self.redis.delete(*keys)
            return 0
        except Exception as e:
            logger.error(f"Cache clear pattern error for pattern {pattern}: {e}")
            return 0
    
    def exists(self, key: str) -> bool:
        """Check if key exists in cache."""
        try:
            return bool(self.redis.exists(self._make_key(key)))
        except Exception as e:
            logger.error(f"Cache exists error for key {key}: {e}")
            return False


# Global cache manager instance
cache_manager = CacheManager(redis_client)


def cache_response(ttl: int = 3600, key_func: Optional[Callable] = None):
    """Decorator to cache FastAPI response data.
    
    Args:
        ttl: Time to live in seconds
        key_func: Function to generate cache key from request
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Generate cache key
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                # Default key generation
                cache_key = f"{func.__module__}.{func.__name__}:{hashlib.md5(str(args).encode()).hexdigest()}"
            
            # Try to get from cache
            cached_result = cache_manager.get(cache_key)
            if cached_result is not None:
                logger.debug(f"Cache hit for key: {cache_key}")
                return cached_result
            
            # Execute function and cache result
            start_time = time.time()
            result = await func(*args, **kwargs)
            execution_time = time.time() - start_time
            
            # Cache the result
            cache_manager.set(cache_key, result, ttl)
            logger.debug(f"Cached result for key: {cache_key} (execution time: {execution_time:.3f}s)")
            
            return result
        
        return wrapper
    return decorator


def cache_api_response(ttl: int = 300, include_query_params: bool = True):
    """Decorator specifically for caching API responses.
    
    Args:
        ttl: Time to live in seconds (default 5 minutes for API)
        include_query_params: Whether to include query parameters in cache key
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Extract request from kwargs if available
            request = next((arg for arg in args if isinstance(arg, Request)), None)
            if not request:
                request = kwargs.get('request')
            
            if request:
                # Generate cache key based on URL and optionally query params
                key_parts = [request.method, request.url.path]
                
                if include_query_params and request.query_params:
                    # Sort query params for consistent key generation
                    sorted_params = sorted(request.query_params.items())
                    key_parts.append(f"query:{sorted_params}")
                
                cache_key = f"api:{':'.join(key_parts)}"
            else:
                # Fallback to function-based key
                cache_key = f"api:{func.__module__}.{func.__name__}"
            
            # Try to get from cache
            cached_result = cache_manager.get(cache_key)
            if cached_result is not None:
                logger.debug(f"API cache hit for key: {cache_key}")
                return cached_result
            
            # Execute function
            result = await func(*args, **kwargs)
            
            # Cache the result
            cache_manager.set(cache_key, result, ttl)
            logger.debug(f"Cached API response for key: {cache_key}")
            
            return result
        
        return wrapper
    return decorator


class PerformanceMiddleware:
    """Middleware to track and optimize performance metrics."""
    
    def __init__(self, app):
        self.app = app
        self.request_times = {}
        self.slow_request_threshold = 2.0  # seconds
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        start_time = time.time()
        request_id = hashlib.md5(f"{start_time}{scope['path']}".encode()).hexdigest()[:8]
        
        # Store request start time
        self.request_times[request_id] = start_time
        
        # Custom send wrapper to track response time
        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                # Calculate request duration
                duration = time.time() - start_time
                
                # Add performance headers
                if "headers" not in message:
                    message["headers"] = []
                
                message["headers"].append([
                    b"x-response-time",
                    f"{duration:.3f}".encode()
                ])
                
                message["headers"].append([
                    b"x-request-id",
                    request_id.encode()
                ])
                
                # Log slow requests
                if duration > self.slow_request_threshold:
                    logger.warning(
                        f"Slow request detected: {scope['method']} {scope['path']} - "
                        f"Duration: {duration:.3f}s - ID: {request_id}"
                    )
                
                # Cache performance metrics
                self._record_performance_metrics(scope, duration)
            
            await send(message)
        
        await self.app(scope, receive, send_wrapper)
        
        # Clean up request tracking
        self.request_times.pop(request_id, None)
    
    def _record_performance_metrics(self, scope: dict, duration: float):
        """Record performance metrics for monitoring."""
        try:
            metrics_key = f"perf:{scope['method']}:{scope['path']}"
            
            # Get existing metrics
            metrics = cache_manager.get(metrics_key) or {
                "count": 0,
                "total_duration": 0.0,
                "avg_duration": 0.0,
                "max_duration": 0.0,
                "min_duration": float('inf')
            }
            
            # Update metrics
            metrics["count"] += 1
            metrics["total_duration"] += duration
            metrics["avg_duration"] = metrics["total_duration"] / metrics["count"]
            metrics["max_duration"] = max(metrics["max_duration"], duration)
            metrics["min_duration"] = min(metrics["min_duration"], duration)
            
            # Cache updated metrics (with 1 hour TTL)
            cache_manager.set(metrics_key, metrics, ttl=3600)
            
        except Exception as e:
            logger.error(f"Failed to record performance metrics: {e}")


class DatabaseConnectionPool:
    """Optimized database connection pool manager."""
    
    def __init__(self, engine):
        self.engine = engine
        self.pool_stats = {
            "total_connections": 0,
            "active_connections": 0,
            "idle_connections": 0
        }
    
    def get_pool_stats(self) -> dict:
        """Get current connection pool statistics."""
        try:
            pool = self.engine.pool
            return {
                "size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "overflow": pool.overflow(),
                "invalid": pool.invalid()
            }
        except Exception as e:
            logger.error(f"Failed to get pool stats: {e}")
            return {}
    
    def optimize_pool_settings(self) -> dict:
        """Get optimized pool settings based on current configuration."""
        return settings.get_database_config()


class RateLimiter:
    """Advanced rate limiter with sliding window algorithm."""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.key_prefix = "rate_limit:"
    
    def is_allowed(
        self, 
        identifier: str, 
        limit: int, 
        window: int,
        increment: bool = True
    ) -> dict:
        """Check if request is allowed based on rate limit.
        
        Args:
            identifier: Unique identifier (IP, user ID, etc.)
            limit: Maximum requests allowed
            window: Time window in seconds
            increment: Whether to increment the counter
            
        Returns:
            dict with 'allowed', 'remaining', 'reset_time' keys
        """
        key = f"{self.key_prefix}{identifier}"
        current_time = int(time.time())
        window_start = current_time - window
        
        try:
            # Remove old entries outside the window
            self.redis.zremrangebyscore(key, 0, window_start)
            
            # Count current requests
            current_requests = self.redis.zcard(key)
            
            if increment and current_requests < limit:
                # Add current request
                self.redis.zadd(key, {str(current_time): current_time})
                self.redis.expire(key, window)
                current_requests += 1
            
            remaining = max(0, limit - current_requests)
            reset_time = current_time + window
            
            return {
                "allowed": current_requests <= limit,
                "remaining": remaining,
                "reset_time": reset_time,
                "current_requests": current_requests
            }
            
        except Exception as e:
            logger.error(f"Rate limiter error: {e}")
            # Fail open - allow request if rate limiter fails
            return {
                "allowed": True,
                "remaining": limit,
                "reset_time": current_time + window,
                "current_requests": 0
            }


# Global rate limiter instance
rate_limiter = RateLimiter(redis_client)


def get_performance_metrics() -> dict:
    """Get comprehensive performance metrics."""
    try:
        # Get all performance keys
        perf_keys = redis_client.keys("perf:*")
        
        metrics = {}
        total_requests = 0
        total_duration = 0.0
        
        for key in perf_keys:
            key_str = key.decode()
            perf_data = cache_manager.get(key_str.replace("script_scheduler:", ""))
            
            if perf_data:
                endpoint = key_str.replace("perf:", "")
                metrics[endpoint] = perf_data
                total_requests += perf_data["count"]
                total_duration += perf_data["total_duration"]
        
        # Calculate overall metrics
        overall_metrics = {
            "total_requests": total_requests,
            "overall_avg_duration": total_duration / total_requests if total_requests > 0 else 0,
            "endpoints": metrics
        }
        
        return overall_metrics
        
    except Exception as e:
        logger.error(f"Failed to get performance metrics: {e}")
        return {}


def clear_cache(pattern: str = "*") -> int:
    """Clear cache entries matching pattern."""
    return cache_manager.clear_pattern(pattern)


def warm_cache():
    """Warm up cache with frequently accessed data."""
    try:
        # Cache common configuration
        cache_manager.set("config:app_env", settings.APP_ENV.value, ttl=3600)
        cache_manager.set("config:version", "1.0.0", ttl=3600)
        
        # Cache database stats
        # This would typically call your database service
        # cache_manager.set("stats:database", get_database_stats(), ttl=300)
        
        logger.info("Cache warm-up completed")
        
    except Exception as e:
        logger.error(f"Cache warm-up failed: {e}")

