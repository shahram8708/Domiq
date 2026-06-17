"""Response utility functions for consistent API responses."""

import math
from datetime import datetime, timezone
from typing import Any, Optional

from flask import Response, g, jsonify, make_response


def _get_request_id() -> str:
    """Get the current request correlation ID from Flask g.

    Returns:
        The correlation ID string or 'unknown' if not set.
    """
    try:
        return getattr(g, "correlation_id", "unknown")
    except RuntimeError:
        return "unknown"


def success_response(
    data: Any,
    status_code: int = 200,
    meta: Optional[dict] = None,
) -> tuple:
    """Build a successful API response envelope.

    Args:
        data: The response data payload.
        status_code: HTTP status code (default 200).
        meta: Optional additional metadata to merge into the meta object.

    Returns:
        A tuple of (Flask Response, status_code).
    """
    response_meta: dict = {
        "request_id": _get_request_id(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if meta:
        response_meta.update(meta)

    body: dict = {
        "data": data,
        "meta": response_meta,
    }
    return jsonify(body), status_code


def error_response(
    error_code: str,
    message: str,
    status_code: int,
    details: Optional[dict] = None,
) -> tuple:
    """Build an error API response envelope.

    Args:
        error_code: SCREAMING_SNAKE_CASE error code string.
        message: Human-readable error message.
        status_code: HTTP status code.
        details: Optional dictionary with additional error details.

    Returns:
        A tuple of (Flask Response, status_code).
    """
    body: dict = {
        "error": {
            "code": error_code,
            "message": message,
            "details": details or {},
        }
    }
    return jsonify(body), status_code


def paginated_response(
    data: list,
    page: int,
    per_page: int,
    total: int,
) -> tuple:
    """Build a paginated API response envelope.

    Args:
        data: List of items for the current page.
        page: Current page number.
        per_page: Number of items per page.
        total: Total number of items across all pages.

    Returns:
        A tuple of (Flask Response, 200).
    """
    total_pages = math.ceil(total / per_page) if per_page > 0 else 0

    meta: dict = {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "request_id": _get_request_id(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    body: dict = {
        "data": data,
        "meta": meta,
    }
    return jsonify(body), 200
