"""DOMIQ Flask application factory."""

import logging
import sys
from typing import Optional

import structlog
from dotenv import load_dotenv
from flask import Flask, jsonify, g

from app.config import config_map
from app.exceptions import DOMIQBaseException


def create_app(config_name: str = "default") -> Flask:
    """Create and configure the DOMIQ Flask application.

    Args:
        config_name: Configuration name key ('development', 'production', 'testing', 'default').

    Returns:
        The configured Flask application instance.
    """
    load_dotenv()

    app = Flask(__name__)
    config_class = config_map.get(config_name, config_map["default"])
    app.config.from_object(config_class)
    app.config["FLASK_ENV"] = config_name

    _setup_structlog(app)
    _init_extensions(app)
    _init_sentry(app)
    _init_swagger(app)
    _register_blueprints(app, config_name)
    _register_error_handlers(app)

    from app.middleware.logging_middleware import init_logging_middleware
    init_logging_middleware(app)

    _auto_init_db(app)

    return app


def _setup_structlog(app: Flask) -> None:
    """Configure structlog for JSON structured logging.

    Args:
        app: The Flask application instance.
    """
    log_level_str = app.config.get("LOG_LEVEL", "INFO")
    log_level = getattr(logging, log_level_str.upper(), logging.INFO)

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
    )

    def add_flask_context(logger, method, event_dict):
        try:
            event_dict["correlation_id"] = getattr(g, "correlation_id", None)
            event_dict["user_id"] = getattr(g, "user_id", None) or getattr(g, "current_user_id", None)
            from flask import request
            event_dict["endpoint"] = request.endpoint
        except RuntimeError:
            event_dict.setdefault("correlation_id", None)
            event_dict.setdefault("user_id", None)
            event_dict.setdefault("endpoint", None)
        return event_dict

    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            add_flask_context,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )


def _init_extensions(app: Flask) -> None:
    """Initialize all Flask extensions.

    Args:
        app: The Flask application instance.
    """
    from app.extensions import db, limiter, mail, migrate, redis_client, make_celery
    import app.extensions as ext_module

    db.init_app(app)
    migrate.init_app(app, db)
    mail.init_app(app)
    limiter.init_app(app)
    redis_client.init_app(app)

    celery_instance = make_celery(app)
    ext_module.celery = celery_instance
    app.extensions["celery"] = celery_instance

    with app.app_context():
        from app.models import (  # noqa: F401
            User, RefreshToken, Project, Room, RoomStyleSelection,
            Upload, AIOutput, MaterialCategory, Material, PackageTier,
            PricingRule, Quotation, QuotationItem, AdminLog,
        )


def _init_sentry(app: Flask) -> None:
    """Initialize Sentry error tracking.

    Args:
        app: The Flask application instance.
    """
    sentry_dsn = app.config.get("SENTRY_DSN")
    if not sentry_dsn:
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.celery import CeleryIntegration
        from sentry_sdk.integrations.flask import FlaskIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

        def before_send(event, hint):
            try:
                event.setdefault("extra", {})["correlation_id"] = getattr(g, "correlation_id", None)
                event["extra"]["user_id"] = getattr(g, "current_user_id", None)
                if "request" in event and "data" in event.get("request", {}):
                    sensitive = ("password", "token", "key", "secret")
                    data = event["request"]["data"]
                    if isinstance(data, dict):
                        for key in list(data.keys()):
                            if any(s in key.lower() for s in sensitive):
                                data[key] = "[REDACTED]"
            except Exception:
                pass
            return event

        sentry_sdk.init(
            dsn=sentry_dsn,
            integrations=[FlaskIntegration(), CeleryIntegration(), SqlalchemyIntegration()],
            traces_sample_rate=0.1,
            profiles_sample_rate=0.1,
            environment=app.config.get("FLASK_ENV", "development"),
            release=app.config.get("APP_VERSION", "1.0.0"),
            before_send=before_send,
            send_default_pii=False,
        )
    except Exception as exc:
        app.logger.warning(f"Failed to initialize Sentry: {exc}")


def _init_swagger(app: Flask) -> None:
    """Initialize Swagger UI documentation.

    Args:
        app: The Flask application instance.
    """
    try:
        from flasgger import Swagger

        swagger_config = {
            "headers": [],
            "specs": [
                {
                    "endpoint": "apispec",
                    "route": "/api/v1/apispec.json",
                    "rule_filter": lambda rule: True,
                    "model_filter": lambda tag: True,
                }
            ],
            "static_url_path": "/swagger-static",
            "swagger_ui": True,
            "specs_route": "/api/v1/docs",
        }
        swagger_template = {
            "swagger": "2.0",
            "info": {
                "title": "DOMIQ Renovation Platform API",
                "description": "Backend API for DOMIQ — Singapore's AI-powered renovation quotation platform.",
                "version": "1.0.0",
                "contact": {"email": "api@domiq.sg"},
            },
            "basePath": "/",
            "schemes": ["https", "http"],
            "securityDefinitions": {
                "BearerAuth": {
                    "type": "apiKey",
                    "name": "Authorization",
                    "in": "header",
                    "description": "JWT Bearer token. Format: 'Bearer {access_token}'",
                }
            },
            "security": [{"BearerAuth": []}],
            "tags": [
                {"name": "Auth", "description": "Authentication and session management"},
                {"name": "Projects", "description": "Renovation project management"},
                {"name": "Rooms", "description": "Room configuration, styles, and uploads"},
                {"name": "AI", "description": "AI image generation"},
                {"name": "Catalogue", "description": "Materials catalogue and package tiers"},
                {"name": "Quotations", "description": "Quotation generation and PDF export"},
                {"name": "Admin", "description": "Platform administration"},
                {"name": "Health", "description": "Service health and observability"},
            ],
            "consumes": ["application/json"],
            "produces": ["application/json"],
        }
        Swagger(app, config=swagger_config, template=swagger_template)
    except Exception as exc:
        app.logger.warning(f"Failed to initialize Swagger: {exc}")


def _register_blueprints(app: Flask, config_name: str) -> None:
    """Register all blueprints with their URL prefixes.

    Args:
        app: The Flask application instance.
        config_name: The configuration name to determine dev-only blueprints.
    """
    from app.blueprints.auth.routes import auth_bp
    from app.blueprints.projects.routes import projects_bp
    from app.blueprints.rooms.routes import rooms_bp
    from app.blueprints.ai.routes import ai_bp
    from app.blueprints.catalogue.routes import catalogue_bp
    from app.blueprints.quotations.routes import quotations_bp
    from app.blueprints.admin.routes import admin_bp
    from app.blueprints.health.routes import health_bp

    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(projects_bp, url_prefix="/api/v1/projects")
    app.register_blueprint(rooms_bp, url_prefix="/api/v1/rooms")
    app.register_blueprint(ai_bp, url_prefix="/api/v1")
    app.register_blueprint(catalogue_bp, url_prefix="/api/v1")
    app.register_blueprint(quotations_bp, url_prefix="/api/v1/quotations")
    app.register_blueprint(admin_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(health_bp, url_prefix="/")

    if config_name in ("development", "testing", "default"):
        from app.blueprints.dev_storage.routes import dev_storage_bp
        app.register_blueprint(dev_storage_bp, url_prefix="/api/v1/dev/storage")


def _register_error_handlers(app: Flask) -> None:
    """Register global error handlers.

    Args:
        app: The Flask application instance.
    """
    from app.utils.response_utils import error_response

    @app.errorhandler(DOMIQBaseException)
    def handle_domiq_exception(exc: DOMIQBaseException):
        return error_response(exc.error_code, exc.message, exc.http_status_code, exc.details)

    @app.errorhandler(404)
    def handle_404(exc):
        return error_response("NOT_FOUND", "The requested resource was not found.", 404)

    @app.errorhandler(405)
    def handle_405(exc):
        return error_response("METHOD_NOT_ALLOWED", "HTTP method not allowed.", 405)

    @app.errorhandler(Exception)
    def handle_generic(exc):
        import traceback
        logger = structlog.get_logger(__name__)

        try:
            correlation_id = getattr(g, "correlation_id", "unknown")
            user_id = getattr(g, "current_user_id", None)
        except RuntimeError:
            correlation_id = "unknown"
            user_id = None

        logger.error(
            "Unhandled exception",
            exc_info=True,
            correlation_id=correlation_id,
            user_id=user_id,
        )

        try:
            import sentry_sdk
            sentry_sdk.capture_exception(exc)
        except Exception:
            pass

        return error_response("INTERNAL_ERROR", "An unexpected error occurred.", 500)

    try:
        from flask_limiter.errors import RateLimitExceeded
        @app.errorhandler(RateLimitExceeded)
        def handle_rate_limit(exc):
            from flask import make_response
            resp_data, status_code = error_response(
                "RATE_LIMIT_EXCEEDED", "Too many requests. Please slow down.", 429
            )
            resp = make_response(resp_data, status_code)
            resp.headers["Retry-After"] = "60"
            return resp
    except ImportError:
        pass

    try:
        from sqlalchemy.exc import IntegrityError
        @app.errorhandler(IntegrityError)
        def handle_integrity_error(exc):
            return error_response("CONFLICT", "A resource with the provided data already exists.", 409)
    except ImportError:
        pass

    try:
        import marshmallow
        @app.errorhandler(marshmallow.ValidationError)
        def handle_marshmallow(exc):
            return error_response("VALIDATION_ERROR", "Validation failed.", 422, exc.messages)
    except ImportError:
        pass


def _auto_init_db(app: Flask) -> None:
    """Auto-create database tables and run seed on first startup.

    Args:
        app: The Flask application instance.
    """
    if app.config.get("TESTING"):
        with app.app_context():
            from app.extensions import db
            try:
                db.create_all()
            except Exception as exc:
                app.logger.warning(f"DB create_all warning (testing): {exc}")
        return

    with app.app_context():
        try:
            from app.extensions import db
            db.create_all()
        except Exception as exc:
            app.logger.warning(f"Auto-create DB tables warning: {exc}")
