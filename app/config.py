"""Application settings and configuration management.

Uses Pydantic BaseSettings to load configuration from environment variables
and .env files. All settings are documented with type hints.
"""
import os
from enum import Enum
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, validator


class Environment(str, Enum):
    """Supported environment types."""
    DEVELOPMENT = "dev"
    STAGING = "staging"
    PRODUCTION = "prod"


class Settings(BaseSettings):
    """Centralized settings for the application.

    Attributes:
        APP_ENV: Runtime environment (dev, staging, prod).
        SECRET_KEY: Secret key for JWT signing.
        JWT_ALGORITHM: Algorithm used for JWT tokens.
        ACCESS_TOKEN_EXPIRE_MINUTES: JWT token expiration in minutes.
        ALLOWED_HOSTS: List of allowed CORS origins.
        DATABASE_URL: PostgreSQL connection string for metadata.
        LOKI_DB_URL: PostgreSQL connection string for Loki (optional).
        CELERY_BROKER_URL: Redis broker URL for Celery.
        CELERY_RESULT_BACKEND: Redis backend URL for Celery.
        CELERY_TASK_DEFAULT_QUEUE: Default Celery queue name.
        DOCKER_HOST: Docker daemon socket or TCP address.
        DEFAULT_CPU_LIMIT: Default CPU limit for containers (e.g., '0.5').
        DEFAULT_MEMORY_LIMIT: Default memory limit for containers (e.g., '512m').
        DEFAULT_NETWORK_DISABLED: Whether to disable networking by default.
        WORKER_NETWORK: Docker network name for workers (optional).
        LOKI_PUSH_URL: Loki push API endpoint.
        LOKI_QUERY_URL: Loki query API endpoint.
        PASSWORD_HASH_SCHEME: Password hashing scheme (bcrypt).
        API_KEY_PREFIX: Prefix for generated API keys.
        ENCRYPTION_KEY: Fernet key for encrypting secret environment variables.
    """
    model_config = SettingsConfigDict(
        env_file=".env", 
        env_ignore_empty=True, 
        extra="ignore",
        case_sensitive=False
    )

    # Environment configuration
    APP_ENV: Environment = Environment.DEVELOPMENT
    DEBUG: bool = Field(default_factory=lambda: Environment.DEVELOPMENT.value == "dev")
    
    # Security settings
    SECRET_KEY: str = Field(..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=1, le=1440)
    ALLOWED_HOSTS: List[str] = Field(default=["*"])
    
    # Database settings
    DATABASE_URL: str = Field(...)
    LOKI_DB_URL: str = ""
    DATABASE_POOL_SIZE: int = Field(default=20, ge=1, le=100)
    DATABASE_MAX_OVERFLOW: int = Field(default=30, ge=0, le=100)
    
    # Celery/Redis settings
    CELERY_BROKER_URL: str = Field(default="redis://redis:6379/0")
    CELERY_RESULT_BACKEND: str = Field(default="redis://redis:6379/1")
    CELERY_TASK_DEFAULT_QUEUE: str = "script_runs"
    CELERY_WORKER_CONCURRENCY: int = Field(default=4, ge=1, le=20)
    CELERY_WORKER_MAX_TASKS_PER_CHILD: int = Field(default=1000, ge=100, le=10000)
    
    # Docker settings
    DOCKER_HOST: str = "unix:///var/run/docker.sock"
    DEFAULT_CPU_LIMIT: str = "0.5"
    DEFAULT_MEMORY_LIMIT: str = "512m"
    DEFAULT_NETWORK_DISABLED: bool = True
    WORKER_NETWORK: str = ""
    DOCKER_TIMEOUT: int = Field(default=300, ge=30, le=3600)
    
    # Loki settings
    LOKI_PUSH_URL: str = "http://loki:3100/loki/api/v1/push"
    LOKI_QUERY_URL: str = "http://loki:3100/loki/api/v1/query_range"
    LOKI_BATCH_SIZE: int = Field(default=100, ge=10, le=1000)
    LOKI_TIMEOUT: int = Field(default=10, ge=1, le=60)
    
    # Authentication settings
    PASSWORD_HASH_SCHEME: str = "bcrypt"
    API_KEY_PREFIX: str = "sk_"
    
    # Security settings
    ENCRYPTION_KEY: str = Field(..., min_length=44)  # Fernet key length
    RATE_LIMIT_ENABLED: bool = Field(default_factory=lambda: Environment.PRODUCTION.value == "prod")
    RATE_LIMIT_CALLS: int = Field(default=100, ge=1, le=10000)
    RATE_LIMIT_PERIOD: int = Field(default=60, ge=10, le=3600)
    
    # Logging settings
    LOG_LEVEL: str = Field(default_factory=lambda: "DEBUG" if Environment.DEVELOPMENT.value == "dev" else "INFO")
    LOG_FORMAT: str = Field(default_factory=lambda: "json" if Environment.PRODUCTION.value == "prod" else "default")
    LOG_FILE: Optional[str] = Field(default_factory=lambda: "/app/logs/app.log" if Environment.PRODUCTION.value == "prod" else None)
    
    # Performance settings
    MAX_REQUEST_SIZE: int = Field(default=16 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)  # 16MB default
    REQUEST_TIMEOUT: int = Field(default=300, ge=30, le=3600)
    
    # Monitoring settings
    METRICS_ENABLED: bool = True
    HEALTH_CHECK_ENABLED: bool = True
    
    # Flower settings (Celery monitoring)
    FLOWER_ENABLED: bool = Field(default_factory=lambda: Environment.PRODUCTION.value == "prod")
    FLOWER_PORT: int = Field(default=5555, ge=1024, le=65535)
    FLOWER_BASIC_AUTH: str = "admin:admin"
    
    @validator('ALLOWED_HOSTS', pre=True)
    def parse_allowed_hosts(cls, v):
        if isinstance(v, str):
            return [host.strip() for host in v.split(',') if host.strip()]
        return v
    
    @validator('DEBUG', pre=True, always=True)
    def set_debug_from_env(cls, v, values):
        if 'APP_ENV' in values:
            return values['APP_ENV'] == Environment.DEVELOPMENT
        return v
    
    @validator('RATE_LIMIT_ENABLED', pre=True, always=True)
    def set_rate_limit_from_env(cls, v, values):
        if 'APP_ENV' in values:
            return values['APP_ENV'] == Environment.PRODUCTION
        return v
    
    @validator('LOG_LEVEL', pre=True, always=True)
    def set_log_level_from_env(cls, v, values):
        if 'APP_ENV' in values:
            env = values['APP_ENV']
            if env == Environment.DEVELOPMENT:
                return "DEBUG"
            elif env == Environment.PRODUCTION:
                return "WARNING"
            else:
                return "INFO"
        return v
    
    @validator('LOG_FORMAT', pre=True, always=True)
    def set_log_format_from_env(cls, v, values):
        if 'APP_ENV' in values:
            return "json" if values['APP_ENV'] == Environment.PRODUCTION else "default"
        return v
    
    @validator('LOG_FILE', pre=True, always=True)
    def set_log_file_from_env(cls, v, values):
        if 'APP_ENV' in values and values['APP_ENV'] == Environment.PRODUCTION:
            return v or "/app/logs/app.log"
        return v
    
    @property
    def is_development(self) -> bool:
        """Check if running in development mode."""
        return self.APP_ENV == Environment.DEVELOPMENT
    
    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return self.APP_ENV == Environment.PRODUCTION
    
    @property
    def is_staging(self) -> bool:
        """Check if running in staging mode."""
        return self.APP_ENV == Environment.STAGING
    
    def get_database_config(self) -> dict:
        """Get database configuration for SQLAlchemy."""
        return {
            "pool_size": self.DATABASE_POOL_SIZE,
            "max_overflow": self.DATABASE_MAX_OVERFLOW,
            "pool_pre_ping": True,
            "pool_recycle": 3600,
        }
    
    def get_celery_config(self) -> dict:
        """Get Celery configuration."""
        return {
            "worker_concurrency": self.CELERY_WORKER_CONCURRENCY,
            "worker_max_tasks_per_child": self.CELERY_WORKER_MAX_TASKS_PER_CHILD,
            "task_default_queue": self.CELERY_TASK_DEFAULT_QUEUE,
        }


settings = Settings()
