"""Security and logging middleware for production-ready FastAPI application."""

import time
import logging
from typing import Callable
from fastapi import Request, Response, HTTPException
from fastapi.middleware.base import BaseHTTPMiddleware
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse
import hashlib
import hmac


logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses."""
    
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory rate limiting middleware."""
    
    def __init__(self, app, calls: int = 100, period: int = 60):
        super().__init__(app)
        self.calls = calls
        self.period = period
        self.clients = {}
    
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Get client IP
        client_ip = request.client.host
        current_time = time.time()
        
        # Clean old entries
        cutoff = current_time - self.period
        self.clients = {
            ip: requests for ip, requests in self.clients.items()
            if any(req_time > cutoff for req_time in requests)
        }
        
        # Check rate limit
        if client_ip in self.clients:
            recent_requests = [req_time for req_time in self.clients[client_ip] if req_time > cutoff]
            if len(recent_requests) >= self.calls:
                logger.warning(f"Rate limit exceeded for IP: {client_ip}")
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded"}
                )
            self.clients[client_ip] = recent_requests + [current_time]
        else:
            self.clients[client_ip] = [current_time]
        
        return await call_next(request)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log all requests with timing and status codes."""
    
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start_time = time.time()
        
        # Generate request ID for tracing
        request_id = hashlib.md5(f"{time.time()}{request.url}".encode()).hexdigest()[:8]
        request.state.request_id = request_id
        
        # Log request
        logger.info(
            f"Request started: {request.method} {request.url} - ID: {request_id} - IP: {request.client.host}"
        )
        
        try:
            response = await call_next(request)
            process_time = time.time() - start_time
            
            # Log response
            logger.info(
                f"Request completed: {request.method} {request.url} - ID: {request_id} - "
                f"Status: {response.status_code} - Time: {process_time:.3f}s"
            )
            
            # Add timing header
            response.headers["X-Process-Time"] = str(process_time)
            response.headers["X-Request-ID"] = request_id
            
            return response
            
        except Exception as e:
            process_time = time.time() - start_time
            logger.error(
                f"Request failed: {request.method} {request.url} - ID: {request_id} - "
                f"Error: {str(e)} - Time: {process_time:.3f}s"
            )
            raise


class HostValidationMiddleware(BaseHTTPMiddleware):
    """Validate request host against allowed hosts for security."""
    
    def __init__(self, app, allowed_hosts: list[str] = None):
        super().__init__(app)
        self.allowed_hosts = allowed_hosts or ["*"]
    
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if "*" in self.allowed_hosts:
            return await call_next(request)
        
        host = request.headers.get("host", "").split(":")[0]
        if host not in self.allowed_hosts:
            logger.warning(f"Invalid host attempted: {host}")
            raise HTTPException(status_code=400, detail="Invalid host")
        
        return await call_next(request)


def setup_cors_middleware(app, allowed_hosts: list[str] = None):
    """Configure CORS middleware with production-ready settings."""
    allowed_origins = allowed_hosts if allowed_hosts else ["*"]
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Requested-With",
            "X-Request-ID"
        ],
        expose_headers=["X-Request-ID", "X-Process-Time"]
    )
