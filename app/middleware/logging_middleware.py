"""Logging and security headers middleware for DOMIQ."""

import time
import uuid
from typing import Any

import structlog
from flask import Flask, g, request

logger = structlog.get_logger(__name__)


def init_logging_middleware(app: Flask) -> None:
    """Register request logging and security header hooks on the app.

    Args:
        app: The Flask application instance.
    """

    @app.before_request
    def before_request() -> None:
        """Set correlation ID and log request start."""
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        g.correlation_id = correlation_id
        g.request_start_time = time.monotonic()

        logger.info(
            "Request started",
            method=request.method,
            path=request.path,
            remote_addr=request.remote_addr,
            user_agent=request.headers.get("User-Agent", ""),
            correlation_id=correlation_id,
        )

    @app.after_request
    def after_request(response: Any) -> Any:
        """Add security headers, log completion, and record metrics."""
        correlation_id = getattr(g, "correlation_id", "unknown")
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Request-ID"] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=(), payment=()"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        response.headers["Cache-Control"] = "no-store"

        try:
            from flask import current_app
            if current_app.config.get("FORCE_HTTPS", False):
                response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        except RuntimeError:
            pass

        duration_ms = 0.0
        if hasattr(g, "request_start_time"):
            duration_ms = (time.monotonic() - g.request_start_time) * 1000

        try:
            from app.utils.metrics import http_request_duration_seconds, http_requests_total
            endpoint = request.endpoint or "unknown"
            http_requests_total.labels(
                method=request.method,
                endpoint=endpoint,
                status_code=str(response.status_code),
            ).inc()
            http_request_duration_seconds.labels(
                method=request.method,
                endpoint=endpoint,
            ).observe(duration_ms / 1000.0)
        except Exception:
            pass

        logger.info(
            "Request completed",
            method=request.method,
            path=request.path,
            status_code=response.status_code,
            duration_ms=round(duration_ms, 2),
            correlation_id=correlation_id,
        )
        return response
