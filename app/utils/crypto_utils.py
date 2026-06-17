"""Cryptographic utility functions for DOMIQ."""

import hashlib
import hmac
import secrets
import uuid


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random token.

    Args:
        nbytes: Number of random bytes to use (default 32).

    Returns:
        A URL-safe random token string.
    """
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Hash a token using SHA-256.

    Args:
        token: The raw token string to hash.

    Returns:
        The SHA-256 hex digest of the token.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token_hash(token: str, token_hash: str) -> bool:
    """Verify a token against its stored hash using constant-time comparison.

    Args:
        token: The raw token value to verify.
        token_hash: The stored SHA-256 hash to compare against.

    Returns:
        True if the token matches the hash, False otherwise.
    """
    computed_hash = hash_token(token)
    return hmac.compare_digest(computed_hash, token_hash)


def generate_uuid() -> str:
    """Generate a new UUID4 string.

    Returns:
        A new UUID4 as a string.
    """
    return str(uuid.uuid4())
