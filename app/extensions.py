"""Flask extensions initialization for DOMIQ."""

from typing import Any, Optional

from celery import Celery
from flask import Flask
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_mail import Mail
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db: SQLAlchemy = SQLAlchemy()
migrate: Migrate = Migrate()
mail: Mail = Mail()
limiter: Limiter = Limiter(key_func=get_remote_address)

_redis_client: Optional[Any] = None


class RedisClient:
    """Lazy Redis client wrapper that initializes within app context."""

    def __init__(self) -> None:
        """Initialize the Redis client wrapper."""
        self._client: Optional[Any] = None

    def init_app(self, app: Flask) -> None:
        """Initialize the Redis connection from app config.

        Args:
            app: The Flask application instance.
        """
        import redis as redis_lib

        self._client = redis_lib.from_url(
            app.config["REDIS_URL"],
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
        app.extensions["redis"] = self._client

    @property
    def client(self) -> Any:
        """Get the underlying Redis client.

        Returns:
            The Redis client instance.
        """
        return self._client

    def __getattr__(self, name: str) -> Any:
        """Proxy attribute access to the underlying Redis client.

        Args:
            name: Attribute name to proxy.

        Returns:
            The attribute from the Redis client.
        """
        if self._client is None:
            raise RuntimeError("Redis client not initialized. Call init_app first.")
        return getattr(self._client, name)


redis_client: RedisClient = RedisClient()


def make_celery(app: Flask) -> Celery:
    """Create and configure a Celery instance for use with Flask.

    Args:
        app: The Flask application instance.

    Returns:
        A configured Celery instance with Flask app context integration.
    """
    celery_instance = Celery(
        app.import_name,
        broker=app.config["CELERY_BROKER_URL"],
        backend=app.config["CELERY_RESULT_BACKEND"],
    )

    celery_instance.conf.update(
        task_serializer=app.config.get("CELERY_TASK_SERIALIZER", "json"),
        result_serializer=app.config.get("CELERY_RESULT_SERIALIZER", "json"),
        accept_content=app.config.get("CELERY_ACCEPT_CONTENT", ["json"]),
        timezone=app.config.get("CELERY_TIMEZONE", "Asia/Singapore"),
        enable_utc=app.config.get("CELERY_ENABLE_UTC", True),
        task_always_eager=app.config.get("CELERY_TASK_ALWAYS_EAGER", False),
        task_eager_propagates=app.config.get("CELERY_TASK_EAGER_PROPAGATES", False),
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=300,
        task_time_limit=360,
        task_routes={
            "app.tasks.ai_tasks.*": {"queue": "ai"},
            "app.tasks.export_tasks.*": {"queue": "exports"},
            "app.tasks.cleanup_tasks.*": {"queue": "cleanup"},
        },
    )

    class ContextTask(celery_instance.Task):  # type: ignore
        """Celery task that runs within the Flask application context."""

        abstract = True

        def __call__(self, *args: Any, **kwargs: Any) -> Any:
            with app.app_context():
                return self.run(*args, **kwargs)

    celery_instance.Task = ContextTask
    return celery_instance


celery: Optional[Celery] = None
