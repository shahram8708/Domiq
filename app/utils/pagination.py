"""Pagination utilities for DOMIQ API endpoints."""

import math
from dataclasses import dataclass, field
from typing import Any, Optional, Tuple

from flask import Request


@dataclass
class PaginationParams:
    """Pagination parameters with validation."""

    page: int = 1
    per_page: int = 20

    def validate(self) -> None:
        """Validate and clamp pagination parameters."""
        if self.page < 1:
            self.page = 1
        if self.per_page < 1:
            self.per_page = 1
        if self.per_page > 100:
            self.per_page = 100


def paginate_query(query: Any, page: int, per_page: int) -> Tuple[list, int]:
    """Apply pagination to a SQLAlchemy query.

    Args:
        query: A SQLAlchemy query object.
        page: The page number (1-indexed).
        per_page: Number of items per page.

    Returns:
        A tuple of (items list, total count).
    """
    total: int = query.count()
    offset: int = (page - 1) * per_page
    items: list = query.offset(offset).limit(per_page).all()
    return items, total


def get_pagination_params(request: Request) -> PaginationParams:
    """Extract pagination parameters from a Flask request.

    Args:
        request: The Flask request object.

    Returns:
        A validated PaginationParams instance.
    """
    try:
        page = int(request.args.get("page", 1))
    except (ValueError, TypeError):
        page = 1

    try:
        per_page = int(request.args.get("per_page", 20))
    except (ValueError, TypeError):
        per_page = 20

    params = PaginationParams(page=page, per_page=per_page)
    params.validate()
    return params
