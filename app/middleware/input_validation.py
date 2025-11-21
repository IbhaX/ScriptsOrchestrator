"""Enhanced input validation middleware for security."""

import re
import html
from typing import Dict, Any, List, Optional
from fastapi import Request, HTTPException, status
from fastapi.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import logging

logger = logging.getLogger(__name__)


class InputValidationMiddleware(BaseHTTPMiddleware):
    """Middleware to validate and sanitize input for common injection attacks."""
    
    def __init__(self, app):
        super().__init__(app)
        # SQL injection patterns
        self.sql_patterns = [
            r"(\b(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|EXEC|UNION|SCRIPT)\b)",
            r"(\b(OR|AND)\s+\d+\s*=\s*\d+)",
            r"(\b(OR|AND)\s+['\"]?\w+['\"]?\s*=\s*['\"]?\w+['\"]?)",
            r"(--|#|\/\*|\*\/)",
            r"(\bWAITFOR\s+DELAY\b)",
            r"(\bBENCHMARK\b)",
            r"(\bSLEEP\b)",
            r"(\bPG_SLEEP\b)",
        ]
        
        # XSS patterns
        self.xss_patterns = [
            r"<\s*script[^>]*>.*?<\s*/\s*script\s*>",
            r"javascript\s*:",
            r"on\w+\s*=",
            r"<\s*iframe[^>]*>",
            r"<\s*object[^>]*>",
            r"<\s*embed[^>]*>",
            r"<\s*link[^>]*>",
            r"<\s*meta[^>]*>",
            r"expression\s*\(",
            r"url\s*\(",
        ]
        
        # Command injection patterns
        self.cmd_patterns = [
            r"[;&|`$(){}[\]\\]",
            r"\b(curl|wget|nc|netcat|ssh|ftp|telnet)\b",
            r"\b(rm|mv|cp|chmod|chown)\s",
            r"\b(cat|less|more|head|tail)\s",
            r"\b(python|perl|ruby|bash|sh)\s",
        ]
        
        # Path traversal patterns
        self.path_patterns = [
            r"\.\.[\/\\]",
            r"\.[\/\\]\.[\/\\]",
            r"%2e%2e[\/\\]",
            r"\.\.%2f",
            r"%2e%2e%2f",
        ]
    
    async def dispatch(self, request: Request, call_next):
        """Validate request data for injection attacks."""
        
        # Check URL parameters
        if hasattr(request, 'query_params') and request.query_params:
            for key, value in request.query_params.items():
                if self._detect_injection(value):
                    logger.warning(f"Potential injection detected in query param '{key}': {value}")
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content={"detail": "Invalid input detected"}
                    )
        
        # Check path parameters
        path_params = request.path_params
        if path_params:
            for key, value in path_params.items():
                if isinstance(value, str) and self._detect_injection(value):
                    logger.warning(f"Potential injection detected in path param '{key}': {value}")
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content={"detail": "Invalid input detected"}
                    )
        
        # For POST/PUT requests, we'll validate at the service layer
        # since we need access to the parsed request body
        return await call_next(request)
    
    def _detect_injection(self, value: str) -> bool:
        """Check if input contains potential injection patterns."""
        if not value or len(value) > 10000:  # Reasonable length limit
            return False
        
        # Check SQL injection
        for pattern in self.sql_patterns:
            if re.search(pattern, value, re.IGNORECASE | re.MULTILINE):
                return True
        
        # Check XSS
        for pattern in self.xss_patterns:
            if re.search(pattern, value, re.IGNORECASE | re.MULTILINE):
                return True
        
        # Check command injection
        for pattern in self.cmd_patterns:
            if re.search(pattern, value, re.IGNORECASE):
                return True
        
        # Check path traversal
        for pattern in self.path_patterns:
            if re.search(pattern, value, re.IGNORECASE):
                return True
        
        return False


def sanitize_input(value: str) -> str:
    """Sanitize user input by HTML encoding and removing dangerous characters."""
    if not value:
        return value
    
    # HTML encode to prevent XSS
    sanitized = html.escape(value)
    
    # Remove null bytes
    sanitized = sanitized.replace('\x00', '')
    
    # Limit length
    if len(sanitized) > 10000:
        sanitized = sanitized[:10000]
    
    return sanitized


def validate_script_name(name: str) -> bool:
    """Validate script name format."""
    if not name or len(name) > 255:
        return False
    
    # Allow alphanumeric, hyphens, underscores, and dots
    pattern = r'^[a-zA-Z0-9._-]+$'
    return bool(re.match(pattern, name))


def validate_repo_url(url: str) -> bool:
    """Validate git repository URL format."""
    if not url or len(url) > 2048:
        return False
    
    # Basic URL validation for git repositories
    git_patterns = [
        r'^https?://[a-zA-Z0-9.-]+(?:\.[a-zA-Z]{2,})?/.+\.git$',
        r'^git@[a-zA-Z0-9.-]+:.+\.git$',
        r'^ssh://[a-zA-Z0-9.-]+/.+\.git$',
    ]
    
    for pattern in git_patterns:
        if re.match(pattern, url):
            return True
    
    return False


def validate_docker_image(image: str) -> bool:
    """Validate Docker image name format."""
    if not image or len(image) > 255:
        return False
    
    # Docker image name pattern
    pattern = r'^[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*(?::[a-zA-Z0-9._-]+)?$'
    return bool(re.match(pattern, image))


def validate_cron_expression(cron: str) -> bool:
    """Validate cron expression format."""
    if not cron:
        return True  # None is valid
    
    # Basic cron validation (5 fields)
    parts = cron.strip().split()
    if len(parts) != 5:
        return False
    
    # Each field should contain valid cron characters
    valid_chars = r'^[0-9*,/ -]+$'
    for part in parts:
        if not re.match(valid_chars, part):
            return False
    
    return True


class SecurityValidator:
    """Utility class for validating various input types."""
    
    @staticmethod
    def validate_env_vars(env_vars: List[Dict[str, Any]]) -> bool:
        """Validate environment variables list."""
        if not env_vars:
            return True
        
        if len(env_vars) > 100:  # Reasonable limit
            return False
        
        seen_keys = set()
        for env in env_vars:
            if not isinstance(env, dict):
                return False
            
            key = env.get('key', '')
            value = env.get('value', '')
            
            # Validate key format
            if not key or len(key) > 255:
                return False
            
            if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', key):
                return False
            
            # Check for duplicate keys
            if key in seen_keys:
                return False
            seen_keys.add(key)
            
            # Validate value length
            if len(value) > 10000:
                return False
        
        return True
    
    @staticmethod
    def validate_tags(tags: List[str]) -> bool:
        """Validate tags list."""
        if not tags:
            return True
        
        if len(tags) > 50:  # Reasonable limit
            return False
        
        seen_tags = set()
        for tag in tags:
            if not isinstance(tag, str):
                return False
            
            if not tag or len(tag) > 100:
                return False
            
            # Allow alphanumeric, hyphens, underscores
            if not re.match(r'^[a-zA-Z0-9._-]+$', tag):
                return False
            
            # Check for duplicates
            if tag in seen_tags:
                return False
            seen_tags.add(tag)
        
        return True
