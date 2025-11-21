"""Enhanced security headers middleware with CSP and HSTS."""

import logging
from typing import Callable
from fastapi import Request, Response
from fastapi.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

logger = logging.getLogger(__name__)


class EnhancedSecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add comprehensive security headers to all responses."""
    
    def __init__(self, app, 
                 include_csp: bool = True,
                 include_hsts: bool = True,
                 report_uri: str = None):
        super().__init__(app)
        self.include_csp = include_csp
        self.include_hsts = include_hsts
        self.report_uri = report_uri
    
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        
        # Basic security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=(), payment=(), "
            "usb=(), magnetometer=(), gyroscope=(), accelerometer=()"
        )
        
        # HSTS (only in production and HTTPS)
        if self.include_hsts and request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains; preload"
            )
        
        # Content Security Policy
        if self.include_csp:
            csp = self._build_csp(request)
            response.headers["Content-Security-Policy"] = csp
        
        # Additional security headers
        response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        
        return response
    
    def _build_csp(self, request: Request) -> str:
        """Build Content Security Policy based on request context."""
        # Base CSP directives
        directives = [
            "default-src 'self'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'none'",
            "upgrade-insecure-requests",
        ]
        
        # Script sources - allow self and specific CDNs if needed
        script_src = ["'self'"]
        if self._is_api_request(request):
            # For API endpoints, be more restrictive
            script_src.append("'unsafe-inline'")  # May need for some JS frameworks
        
        directives.append(f"script-src {' '.join(script_src)}")
        
        # Style sources
        style_src = ["'self'", "'unsafe-inline'"]  # Inline styles often needed
        directives.append(f"style-src {' '.join(style_src)}")
        
        # Image sources
        img_src = ["'self'", "data:", "https:"]
        directives.append(f"img-src {' '.join(img_src)}")
        
        # Font sources
        font_src = ["'self'", "data:"]
        directives.append(f"font-src {' '.join(font_src)}")
        
        # Connect sources - allow API endpoints
        connect_src = ["'self'"]
        if request.url.scheme == "https":
            connect_src.append("https:")
        directives.append(f"connect-src {' '.join(connect_src)}")
        
        # Report URI for CSP violations
        if self.report_uri:
            directives.append(f"report-uri {self.report_uri}")
            directives.append("report-to csp-endpoint")
        
        return "; ".join(directives)
    
    def _is_api_request(self, request: Request) -> bool:
        """Check if this is an API request."""
        return request.url.path.startswith("/api/")


class RateLimitEnhancedMiddleware(BaseHTTPMiddleware):
    """Enhanced rate limiting with Redis backend and sliding window."""
    
    def __init__(self, app, redis_client=None, calls: int = 100, period: int = 60):
        super().__init__(app)
        self.redis = redis_client
        self.calls = calls
        self.period = period
        # Fallback to in-memory if Redis not available
        self.clients = {}
    
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        import time
        
        client_ip = self._get_client_ip(request)
        current_time = time.time()
        
        if self.redis:
            # Use Redis for distributed rate limiting
            allowed = await self._check_rate_limit_redis(client_ip, current_time)
        else:
            # Fallback to in-memory
            allowed = self._check_rate_limit_memory(client_ip, current_time)
        
        if not allowed:
            logger.warning(f"Rate limit exceeded for IP: {client_ip}")
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded",
                    "retry_after": self.period
                },
                headers={"Retry-After": str(self.period)}
            )
        
        return await call_next(request)
    
    def _get_client_ip(self, request: Request) -> str:
        """Get client IP considering proxies."""
        # Check for forwarded headers
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()
        
        return request.client.host
    
    async def _check_rate_limit_redis(self, client_ip: str, current_time: float) -> bool:
        """Check rate limit using Redis sliding window."""
        import json
        
        key = f"rate_limit:{client_ip}"
        pipe = self.redis.pipeline()
        
        # Remove old entries
        cutoff = current_time - self.period
        pipe.zremrangebyscore(key, 0, cutoff)
        
        # Count current requests
        pipe.zcard(key)
        
        # Add current request
        pipe.zadd(key, {str(current_time): current_time})
        
        # Set expiration
        pipe.expire(key, self.period)
        
        results = pipe.execute()
        current_count = results[1]
        
        return current_count < self.calls
    
    def _check_rate_limit_memory(self, client_ip: str, current_time: float) -> bool:
        """Check rate limit using in-memory sliding window."""
        cutoff = current_time - self.period
        
        # Clean old entries
        if client_ip in self.clients:
            self.clients[client_ip] = [
                req_time for req_time in self.clients[client_ip]
                if req_time > cutoff
            ]
        else:
            self.clients[client_ip] = []
        
        # Check current count
        if len(self.clients[client_ip]) >= self.calls:
            return False
        
        # Add current request
        self.clients[client_ip].append(current_time)
        return True


class IPWhitelistMiddleware(BaseHTTPMiddleware):
    """IP whitelist middleware for admin endpoints."""
    
    def __init__(self, app, allowed_ips: list = None, whitelist_paths: list = None):
        super().__init__(app)
        self.allowed_ips = set(allowed_ips or [])
        self.whitelist_paths = whitelist_paths or ["/api/admin", "/admin"]
    
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Check if request path requires IP whitelist
        if any(request.url.path.startswith(path) for path in self.whitelist_paths):
            client_ip = self._get_client_ip(request)
            
            if client_ip not in self.allowed_ips:
                logger.warning(f"Access denied for IP {client_ip} to {request.url.path}")
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Access denied from this IP address"}
                )
        
        return await call_next(request)
    
    def _get_client_ip(self, request: Request) -> str:
        """Get client IP considering proxies."""
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()
        
        return request.client.host
