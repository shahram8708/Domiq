"""Configuration classes for DOMIQ application."""

import os
from typing import Optional


class BaseConfig:
    """Base configuration class with all shared settings."""

    SECRET_KEY: str = os.environ.get("SECRET_KEY", "change-me-in-production")
    DEBUG: bool = False
    TESTING: bool = False

    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_DATABASE_URI: str = os.environ.get("DATABASE_URL", "sqlite:///domiq_dev.db")
    SQLALCHEMY_ENGINE_OPTIONS: dict = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }

    REDIS_URL: str = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL: str = os.environ.get("CELERY_BROKER_URL", os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    CELERY_RESULT_BACKEND: str = os.environ.get("CELERY_RESULT_BACKEND", os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    CELERY_TASK_SERIALIZER: str = "json"
    CELERY_RESULT_SERIALIZER: str = "json"
    CELERY_ACCEPT_CONTENT: list = ["json"]
    CELERY_TIMEZONE: str = "Asia/Singapore"
    CELERY_ENABLE_UTC: bool = True

    MAIL_SERVER: str = os.environ.get("MAIL_SERVER", "localhost")
    MAIL_PORT: int = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USE_TLS: bool = True
    MAIL_USERNAME: Optional[str] = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD: Optional[str] = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER: Optional[str] = os.environ.get("MAIL_DEFAULT_SENDER")

    JWT_ALGORITHM: str = os.environ.get("JWT_ALGORITHM", "RS256")

    @classmethod
    def _process_pem_key(cls, key_value: Optional[str]) -> Optional[str]:
        """Process PEM key string to handle escaped newlines."""
        if not key_value:
            return key_value
        return key_value.replace("\\n", "\n").strip()

    JWT_PRIVATE_KEY: Optional[str] = _process_pem_key.__func__(None, os.environ.get("JWT_PRIVATE_KEY"))
    JWT_PUBLIC_KEY: Optional[str] = _process_pem_key.__func__(None, os.environ.get("JWT_PUBLIC_KEY"))
    ACCESS_TOKEN_TTL_MINUTES: int = int(os.environ.get("ACCESS_TOKEN_TTL_MINUTES", "15"))
    REFRESH_TOKEN_TTL_DAYS: int = int(os.environ.get("REFRESH_TOKEN_TTL_DAYS", "7"))

    STORAGE_PROVIDER: str = os.environ.get("STORAGE_PROVIDER", "local")
    AWS_ACCESS_KEY_ID: Optional[str] = os.environ.get("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY: Optional[str] = os.environ.get("AWS_SECRET_ACCESS_KEY")
    AWS_REGION: str = os.environ.get("AWS_REGION", "ap-southeast-1")
    S3_BUCKET_NAME: Optional[str] = os.environ.get("S3_BUCKET_NAME")

    AI_PROVIDER: str = os.environ.get("AI_PROVIDER", "mock")
    OPENAI_API_KEY: Optional[str] = os.environ.get("OPENAI_API_KEY")
    STABILITY_API_KEY: Optional[str] = os.environ.get("STABILITY_API_KEY")
    AI_DAILY_GENERATION_LIMIT_PER_USER: int = int(os.environ.get("AI_DAILY_GENERATION_LIMIT_PER_USER", "5"))
    MOCK_AI_DELAY_SECONDS: int = int(os.environ.get("MOCK_AI_DELAY_SECONDS", "0"))
    AI_IMAGE_STORAGE_PREFIX: str = "ai-outputs"
    AI_FALLBACK_STORAGE_PREFIX: str = "fallbacks"
    AI_MAX_RETRIES: int = 3
    AI_RETRY_DELAYS: list = [60, 120, 240]

    SENTRY_DSN: Optional[str] = os.environ.get("SENTRY_DSN") or None

    BCRYPT_ROUNDS: int = int(os.environ.get("BCRYPT_ROUNDS", "12"))

    ADMIN_EMAIL: Optional[str] = os.environ.get("ADMIN_EMAIL")
    ADMIN_PASSWORD: Optional[str] = os.environ.get("ADMIN_PASSWORD")
    ADMIN_FULL_NAME: str = os.environ.get("ADMIN_FULL_NAME", "Platform Administrator")
    ADMIN_IP_WHITELIST: list = [
        ip.strip() for ip in os.environ.get("ADMIN_IP_WHITELIST", "").split(",") if ip.strip()
    ]

    RATELIMIT_DEFAULT: str = os.environ.get("RATE_LIMIT_DEFAULT", "200 per day,100 per 15 minutes")
    RATELIMIT_STORAGE_URL: str = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

    LOCAL_STORAGE_PATH: str = "local_storage/"
    MAX_UPLOAD_SIZE_BYTES: int = 10485760

    LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")

    FRONTEND_BASE_URL: str = os.environ.get("FRONTEND_BASE_URL", "http://localhost:3000")
    ADMIN_DASHBOARD_URL: str = os.environ.get("ADMIN_DASHBOARD_URL", "http://localhost:3000/admin")
    BASE_URL: str = os.environ.get("BASE_URL", "http://localhost:5000")

    LOGIN_MAX_ATTEMPTS: int = 10
    LOGIN_LOCKOUT_TTL_SECONDS: int = 900
    EMAIL_VERIFY_TTL_SECONDS: int = 86400
    PASSWORD_RESET_TTL_SECONDS: int = 3600

    UPLOAD_URL_EXPIRY_SECONDS: int = 7200
    READ_URL_EXPIRY_SECONDS: int = 86400
    EXPORT_URL_EXPIRY_SECONDS: int = 900
    CLEANUP_UNCONFIRMED_UPLOAD_HOURS: int = 24

    FORCE_HTTPS: bool = False


class DevelopmentConfig(BaseConfig):
    """Development configuration."""

    DEBUG: bool = True
    SQLALCHEMY_DATABASE_URI: str = os.environ.get("DATABASE_URL", "sqlite:///domiq_dev.db")
    SQLALCHEMY_ECHO: bool = False
    MAIL_USE_TLS: bool = False
    FORCE_HTTPS: bool = False


class ProductionConfig(BaseConfig):
    """Production configuration.

    DOMIQ runs behind an AWS ALB or nginx reverse proxy that handles SSL termination.
    HTTP to HTTPS redirection is configured at the load balancer level.
    The Flask application itself does not perform HTTP redirects but does set HSTS headers
    in production to instruct browsers to use HTTPS.
    """

    DEBUG: bool = False
    SESSION_COOKIE_SECURE: bool = True
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Strict"
    PREFERRED_URL_SCHEME: str = "https"
    FORCE_HTTPS: bool = True


class TestingConfig(BaseConfig):
    """Testing configuration."""

    TESTING: bool = True
    DEBUG: bool = True
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"
    WTF_CSRF_ENABLED: bool = False
    BCRYPT_ROUNDS: int = 4
    CELERY_TASK_ALWAYS_EAGER: bool = True
    CELERY_TASK_EAGER_PROPAGATES: bool = True
    FORCE_HTTPS: bool = False


config_map: dict = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}
