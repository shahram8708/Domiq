"""Rooms blueprint routes for DOMIQ platform."""

from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_auth
from app.services.room_service import RoomService
from app.services.upload_service import UploadService
from app.utils.response_utils import success_response

rooms_bp = Blueprint("rooms", __name__)
_room_service = RoomService()
_upload_service = UploadService()


def _is_admin() -> bool:
    return getattr(g, "current_user_role", "") == "admin"


@rooms_bp.route("/<room_id>", methods=["GET"])
@require_auth
def get_room(room_id: str):
    """Get room detail with style selections.
    ---
    tags:
      - Rooms
    summary: Get room detail
    responses:
      200:
        description: Room detail
      404:
        description: Not found
    """
    room = _room_service.get_room(room_id, g.current_user_id, _is_admin())
    return success_response(room.to_dict(include_styles=True))


@rooms_bp.route("/<room_id>", methods=["PATCH"])
@require_auth
def update_room(room_id: str):
    """Update room metadata.
    ---
    tags:
      - Rooms
    summary: Update room
    responses:
      200:
        description: Room updated
    """
    data = request.get_json(silent=True) or {}
    size_sqm = None
    if data.get("size_sqm") is not None:
        from decimal import Decimal
        try:
            size_sqm = Decimal(str(data["size_sqm"]))
        except Exception:
            pass

    room = _room_service.update_room(
        room_id=room_id,
        user_id=g.current_user_id,
        name=data.get("name"),
        size_sqm=size_sqm,
        is_admin=_is_admin(),
    )
    return success_response(room.to_dict(include_styles=True))


@rooms_bp.route("/<room_id>", methods=["DELETE"])
@require_auth
def delete_room(room_id: str):
    """Delete a room.
    ---
    tags:
      - Rooms
    summary: Delete room
    responses:
      200:
        description: Room deleted
    """
    _room_service.delete_room(room_id, g.current_user_id, _is_admin())
    return success_response({"message": "Room deleted successfully."})


@rooms_bp.route("/<room_id>/styles", methods=["POST"])
@require_auth
def set_styles(room_id: str):
    """Set design style selections for a room.
    ---
    tags:
      - Rooms
    summary: Set style selections
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [styles]
          properties:
            styles:
              type: array
              items:
                type: string
    responses:
      200:
        description: Styles updated
    """
    data = request.get_json(silent=True) or {}
    styles = data.get("styles", [])
    room = _room_service.set_style_selections(room_id, g.current_user_id, styles, _is_admin())
    return success_response(room.to_dict(include_styles=True))


@rooms_bp.route("/<room_id>/styles", methods=["GET"])
@require_auth
def get_styles(room_id: str):
    """Get style selections for a room.
    ---
    tags:
      - Rooms
    summary: Get style selections
    responses:
      200:
        description: Style selections
    """
    room = _room_service.get_room(room_id, g.current_user_id, _is_admin())
    return success_response({
        "styles": room.get_styles(),
        "style_selections": [{"id": s.id, "style": s.style, "created_at": s.created_at.isoformat()} for s in room.style_selections],
    })


@rooms_bp.route("/<room_id>/uploads/presign", methods=["POST"])
@require_auth
def presign_upload(room_id: str):
    """Generate a presigned upload URL.
    ---
    tags:
      - Rooms
    summary: Generate presigned upload URL
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [file_name, mime_type, file_size, upload_type]
          properties:
            file_name:
              type: string
            mime_type:
              type: string
            file_size:
              type: integer
            upload_type:
              type: string
    responses:
      201:
        description: Presigned URL generated
    """
    data = request.get_json(silent=True) or {}
    result = _upload_service.generate_presigned_url(
        room_id=room_id,
        user_id=g.current_user_id,
        file_name=data.get("file_name", ""),
        mime_type=data.get("mime_type", ""),
        file_size=int(data.get("file_size", 0)),
        upload_type=data.get("upload_type", ""),
        is_admin=_is_admin(),
    )
    result["message"] = "Use the upload_instructions to PUT your file to the provided URL."
    return success_response(result, status_code=201)


@rooms_bp.route("/<room_id>/uploads/confirm", methods=["POST"])
@require_auth
def confirm_upload(room_id: str):
    """Confirm a completed upload.
    ---
    tags:
      - Rooms
    summary: Confirm upload
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [upload_id, file_key]
          properties:
            upload_id:
              type: string
            file_key:
              type: string
    responses:
      200:
        description: Upload confirmed
    """
    data = request.get_json(silent=True) or {}
    upload = _upload_service.confirm_upload(
        upload_id=data.get("upload_id", ""),
        file_key=data.get("file_key", ""),
        user_id=g.current_user_id,
        is_admin=_is_admin(),
    )
    signed_url = _upload_service.get_signed_read_url(upload.id, g.current_user_id, _is_admin())
    resp_dict = upload.to_dict()
    resp_dict["signed_url"] = signed_url
    return success_response(resp_dict)


@rooms_bp.route("/<room_id>/uploads", methods=["GET"])
@require_auth
def list_uploads(room_id: str):
    """List confirmed uploads for a room.
    ---
    tags:
      - Rooms
    summary: List uploads
    responses:
      200:
        description: List of uploads
    """
    uploads = _upload_service.list_uploads_for_room(room_id, g.current_user_id, _is_admin())
    return success_response({"uploads": uploads, "count": len(uploads)})


@rooms_bp.route("/uploads/<upload_id>", methods=["DELETE"])
@require_auth
def delete_upload(upload_id: str):
    """Delete an upload.
    ---
    tags:
      - Rooms
    summary: Delete upload
    responses:
      200:
        description: Upload deleted
    """
    _upload_service.delete_upload(upload_id, g.current_user_id, _is_admin())
    return success_response({"message": "Upload deleted successfully."})


@rooms_bp.route("/uploads/<upload_id>/url", methods=["GET"])
@require_auth
def get_upload_url(upload_id: str):
    """Get a fresh signed read URL for an upload.
    ---
    tags:
      - Rooms
    summary: Get upload signed URL
    responses:
      200:
        description: Signed URL
    """
    url = _upload_service.get_signed_read_url(upload_id, g.current_user_id, _is_admin())
    return success_response({"signed_url": url, "expires_in_seconds": 86400})
