"""JWT utility functions for DOMIQ authentication."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from flask import current_app, request

from app.exceptions import AuthenticationError, TokenExpiredError, TokenInvalidError


def generate_access_token(user_id: str, role: str, jti: Optional[str] = None) -> str:
    """Generate a signed RS256 JWT access token.

    Args:
        user_id: The user's unique identifier.
        role: The user's role string.
        jti: Optional JWT ID. A new UUID4 is generated if not provided.

    Returns:
        A signed JWT access token string.
    """
    if jti is None:
        jti = str(uuid.uuid4())

    now = datetime.now(timezone.utc)
    ttl_minutes = int(current_app.config.get("ACCESS_TOKEN_TTL_MINUTES", 15))
    exp = now + timedelta(minutes=ttl_minutes)

    payload: dict = {
        "sub": user_id,
        "role": role,
        "jti": jti,
        "iat": now,
        "exp": exp,
    }

    private_key = current_app.config.get("JWT_PRIVATE_KEY")
    algorithm = current_app.config.get("JWT_ALGORITHM", "RS256")

    if not private_key and algorithm == "RS256":
        algorithm = "HS256"
        private_key = current_app.config.get("SECRET_KEY", "dev-secret-key")

    return jwt.encode(payload, private_key, algorithm=algorithm)


def generate_refresh_token_value() -> str:
    """Generate a cryptographically secure refresh token value.

    Returns:
        A URL-safe random token string (not the hash).
    """
    from app.utils.crypto_utils import generate_secure_token
    return generate_secure_token(32)


def decode_access_token(token: str) -> dict:
    """Decode and verify a JWT access token.

    Args:
        token: The JWT token string to decode.

    Returns:
        The decoded token payload dictionary.

    Raises:
        TokenExpiredError: If the token has expired.
        TokenInvalidError: If the token is invalid.
    """
    public_key = current_app.config.get("JWT_PUBLIC_KEY")
    algorithm = current_app.config.get("JWT_ALGORITHM", "RS256")

    if not public_key and algorithm == "RS256":
        algorithm = "HS256"
        public_key = current_app.config.get("SECRET_KEY", "dev-secret-key")

    try:
        payload = jwt.decode(token, public_key, algorithms=[algorithm])
        return payload
    except jwt.ExpiredSignatureError:
        raise TokenExpiredError("Access token has expired.")
    except jwt.InvalidTokenError:
        raise TokenInvalidError("Access token is invalid.")


def extract_token_from_header(req: object) -> str:
    """Extract Bearer token from Authorization header.

    Args:
        req: The Flask request object.

    Returns:
        The raw token string.

    Raises:
        AuthenticationError: If the header is missing or malformed.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise AuthenticationError("Authorization header missing or malformed.")
    return auth_header[7:]
