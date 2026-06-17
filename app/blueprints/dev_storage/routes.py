"""Local development storage blueprint routes for DOMIQ."""

import io

from flask import Blueprint, current_app, request

from app.utils.response_utils import error_response, success_response

dev_storage_bp = Blueprint("dev_storage", __name__)


def _guard_production():
    """Return error response if running in production."""
    if current_app.config.get("FLASK_ENV") == "production":
        return error_response("NOT_FOUND", "Not found.", 404)
    return None


@dev_storage_bp.route("/upload/<token>", methods=["PUT"])
def local_upload(token: str):
    """Local dev file upload endpoint.

    Accepts a PUT request with raw file bytes and stores them locally.
    The token is validated against Redis and is single-use.

    Args:
        token: The upload token from the presigned URL.

    Returns:
        Success response or error.
    """
    guard = _guard_production()
    if guard:
        return guard

    from app.extensions import redis_client

    file_key = redis_client.get(f"local_upload_token:{token}")
    if not file_key:
        return error_response("TOKEN_INVALID", "Upload token is invalid or has expired.", 401)

    raw_data = request.get_data()
    if not raw_data:
        return error_response("EMPTY_FILE", "Request body is empty. Send file bytes.", 400)

    from app.services.storage.local_provider import LocalStorageProvider
    provider = LocalStorageProvider()
    content_type = request.content_type or "application/octet-stream"

    try:
        provider.upload_bytes(file_key, raw_data, content_type)
    except Exception as exc:
        return error_response("STORAGE_ERROR", f"Failed to store file: {exc}", 500)

    redis_client.delete(f"local_upload_token:{token}")
    return success_response({"message": "File uploaded successfully.", "file_key": file_key})


@dev_storage_bp.route("/files/<token>", methods=["GET"])
def local_serve(token: str):
    """Local dev file serving endpoint.

    Serves a stored file identified by a signed read token.

    Args:
        token: The read token from the signed URL.

    Returns:
        The file bytes with detected MIME type.
    """
    guard = _guard_production()
    if guard:
        return guard

    from flask import send_file

    from app.extensions import redis_client

    file_key = redis_client.get(f"local_read_token:{token}")
    if not file_key:
        return error_response("TOKEN_INVALID", "Read token is invalid or has expired.", 401)

    from app.services.storage.local_provider import LocalStorageProvider
    from app.utils.storage_utils import detect_mime_from_bytes

    provider = LocalStorageProvider()
    if not provider.object_exists(file_key):
        return error_response("NOT_FOUND", "File not found in local storage.", 404)

    file_bytes = provider.read_first_bytes(file_key, 999999)
    detected_mime = detect_mime_from_bytes(file_bytes)
    return send_file(io.BytesIO(file_bytes), mimetype=detected_mime, as_attachment=False)
