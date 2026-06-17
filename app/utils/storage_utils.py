"""Storage utility functions for DOMIQ file handling."""

import os
import re
import uuid
from datetime import datetime
from typing import Optional


def sanitize_filename(filename: str) -> str:
    """Sanitize a filename by removing unsafe characters.

    Args:
        filename: The original filename to sanitize.

    Returns:
        A sanitized filename safe for storage.
    """
    filename = filename.replace("/", "").replace("\\", "").replace("..", "")
    filename = re.sub(r"[^a-zA-Z0-9._-]", "", filename)
    filename = filename[:200]
    return filename if filename else "unnamed_file"


def get_file_extension(filename: str) -> str:
    """Extract the file extension from a filename.

    Args:
        filename: The filename to extract extension from.

    Returns:
        The file extension in lowercase including the leading dot (e.g. '.jpg').
    """
    _, ext = os.path.splitext(filename)
    return ext.lower()


def build_file_key(upload_type: str, user_id: str, original_filename: str) -> str:
    """Build a unique storage key for an uploaded file.

    Args:
        upload_type: The type of upload (e.g. 'room_image', 'floor_plan').
        user_id: The ID of the uploading user.
        original_filename: The original filename to extract extension from.

    Returns:
        A unique storage key string in the format upload_type/user_id/year/month/uuid.ext.
    """
    file_id = str(uuid.uuid4())
    ext = get_file_extension(sanitize_filename(original_filename))
    now = datetime.utcnow()
    year = now.strftime("%Y")
    month = now.strftime("%m")
    return f"{upload_type}/{user_id}/{year}/{month}/{file_id}{ext}"


def validate_mime_type(mime_type: str, upload_type: str) -> bool:
    """Validate a MIME type against the allowed list for an upload type.

    Args:
        mime_type: The MIME type to validate.
        upload_type: The upload type determining the allowed list.

    Returns:
        True if the MIME type is allowed, False otherwise.
    """
    allowlist: dict = {
        "floor_plan": ["image/jpeg", "image/png", "application/pdf"],
        "room_image": ["image/jpeg", "image/png"],
    }
    allowed = allowlist.get(upload_type, [])
    return mime_type in allowed


def detect_mime_from_bytes(file_bytes: bytes) -> str:
    """Detect MIME type from raw file bytes using magic bytes.

    Args:
        file_bytes: The raw bytes to inspect.

    Returns:
        The detected MIME type string.
    """
    if not file_bytes:
        return "application/octet-stream"
    try:
        import magic
        return magic.from_buffer(file_bytes, mime=True)
    except Exception:
        if file_bytes[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if file_bytes[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if file_bytes[:4] == b"%PDF":
            return "application/pdf"
        return "application/octet-stream"


def validate_file_size(file_size: int, max_size_bytes: int) -> bool:
    """Validate file size against a maximum allowed size.

    Args:
        file_size: The file size in bytes.
        max_size_bytes: The maximum allowed file size in bytes.

    Returns:
        True if file size is within limit, False otherwise.
    """
    return file_size <= max_size_bytes


def get_upload_url_expiry(url_purpose: str) -> int:
    """Get the signed URL TTL in seconds for a given purpose.

    Args:
        url_purpose: One of 'upload', 'read', or 'export'.

    Returns:
        TTL in seconds.
    """
    ttl_map: dict = {
        "upload": 7200,
        "read": 86400,
        "export": 900,
    }
    return ttl_map.get(url_purpose, 86400)
