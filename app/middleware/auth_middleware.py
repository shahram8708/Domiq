"""Authentication middleware and decorators for DOMIQ platform."""

import functools
from typing import Callable

import structlog
from flask import g, request

from app.exceptions import AuthorizationError
from app.models.user import UserRole
from app.repositories.user_repository import UserRepository
from app.utils.jwt_utils import decode_access_token, extract_token_from_header

logger = structlog.get_logger(__name__)
_user_repo = UserRepository()


def require_auth(f: Callable) -> Callable:
    """Decorator that verifies JWT authentication.

    Validates the Bearer token, fetches the user, and sets g.current_user,
    g.current_user_id, and g.current_user_role.

    Args:
        f: The view function to wrap.

    Returns:
        The wrapped view function.
    """
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        token = extract_token_from_header(request)
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        role = payload.get("role")
        user = _user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise AuthorizationError("User account not found or inactive.")
        g.current_user_id = user_id
        g.current_user_role = role
        g.current_user = user
        g.user_id = user_id
        return f(*args, **kwargs)
    return decorated


def require_admin(f: Callable) -> Callable:
    """Decorator that requires admin role with session TTL check.

    Applies require_auth, checks admin role, validates IP whitelist,
    and verifies the admin session has not expired.

    Args:
        f: The view function to wrap.

    Returns:
        The wrapped view function.
    """
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        from app.utils.response_utils import error_response

        token = extract_token_from_header(request)
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        role = payload.get("role")
        user = _user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise AuthorizationError("User account not found or inactive.")

        if role != UserRole.admin.value:
            raise AuthorizationError("Administrator access required.")

        from flask import current_app
        whitelist = current_app.config.get("ADMIN_IP_WHITELIST", [])
        if whitelist:
            remote_addr = request.remote_addr
            if remote_addr not in whitelist:
                raise AuthorizationError("Access denied from this IP address.")

        from app.extensions import redis_client
        session_key = f"admin:session:{user_id}"
        session_val = redis_client.get(session_key)
        if not session_val:
            response, status = error_response(
                "ADMIN_SESSION_EXPIRED",
                "Your admin session has expired due to 30 minutes of inactivity. Please log in again.",
                401,
            )
            return response, status

        redis_client.expire(session_key, 1800)
        g.current_user_id = user_id
        g.current_user_role = role
        g.current_user = user
        g.user_id = user_id
        return f(*args, **kwargs)
    return decorated


def require_owner(model_class, id_param: str) -> Callable:
    """Factory that returns a decorator verifying resource ownership.

    Args:
        model_class: The SQLAlchemy model class to query.
        id_param: The URL route parameter name containing the resource ID.

    Returns:
        A decorator function.
    """
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        @require_auth
        def decorated(*args, **kwargs):
            from app.exceptions import NotFoundError
            from app.extensions import db

            resource_id = kwargs.get(id_param)
            resource = db.session.get(model_class, resource_id)
            if not resource:
                raise NotFoundError(f"Resource not found.")

            if g.current_user_role != UserRole.admin.value:
                if not hasattr(resource, "user_id") or resource.user_id != g.current_user_id:
                    raise AuthorizationError(
                        "You do not have permission to access this resource."
                    )

            g.owned_resource = resource
            return f(*args, **kwargs)
        return decorated
    return decorator
