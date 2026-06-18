"""AI blueprint routes for DOMIQ platform."""

from flask import Blueprint, g, make_response, request

from app.middleware.auth_middleware import require_auth
from app.services.ai_service import AIService
from app.utils.response_utils import error_response, success_response

ai_bp = Blueprint("ai", __name__)
_ai_service = AIService()


def _is_admin() -> bool:
    return getattr(g, "current_user_role", "") == "admin"


@ai_bp.route("/rooms/<room_id>/ai/generate", methods=["POST"])
@require_auth
def generate_ai_image(room_id: str):
    """Queue AI image generation for a room.
    ---
    tags:
      - AI
    summary: Generate AI room image
    description: Queues an AI image generation task for the room's current style selections.
    parameters:
      - in: path
        name: room_id
        required: true
        type: string
    responses:
      202:
        description: Generation queued
      422:
        description: No styles selected
      429:
        description: Daily limit reached
    """
    data = request.get_json(silent=True) or {}
    force_regenerate = data.get("force_regenerate", False)

    if force_regenerate:
        try:
            from app.extensions import redis_client
            from app.repositories.room_repository import RoomRepository
            room = RoomRepository().get_by_id(room_id)
            if room:
                styles = room.get_styles()
                if styles:
                    import hashlib
                    sorted_styles = sorted(styles)
                    style_hash = hashlib.sha256("|".join(sorted_styles).encode()).hexdigest()
                    cache_key = f"ai:output:{room_id}:{style_hash}"
                    redis_client.delete(cache_key)
        except Exception:
            pass

    result = _ai_service.request_generation(
        room_id=room_id,
        user_id=g.current_user_id,
        is_admin=_is_admin(),
    )
    return success_response(result, status_code=202)


@ai_bp.route("/rooms/<room_id>/ai/status/<task_id>", methods=["GET"])
@require_auth
def get_ai_status(room_id: str, task_id: str):
    """Poll AI generation status.
    ---
    tags:
      - AI
    summary: Get AI generation status
    parameters:
      - in: path
        name: room_id
        required: true
        type: string
      - in: path
        name: task_id
        required: true
        type: string
    responses:
      200:
        description: Current status and signed URL if completed
      404:
        description: Task not found
    """
    status_dict = _ai_service.get_generation_status(
        room_id=room_id,
        task_id=task_id,
        user_id=g.current_user_id,
        is_admin=_is_admin(),
    )
    resp_data, status_code = success_response(status_dict)
    resp = make_response(resp_data, status_code)
    if status_dict.get("status") in ("pending", "processing"):
        resp.headers["Retry-After"] = "5"
    return resp


@ai_bp.route("/rooms/<room_id>/ai/outputs", methods=["GET"])
@require_auth
def list_ai_outputs(room_id: str):
    """List all AI outputs for a room.
    ---
    tags:
      - AI
    summary: List AI outputs
    responses:
      200:
        description: List of AI outputs
    """
    outputs = _ai_service.list_outputs(
        room_id=room_id,
        user_id=g.current_user_id,
        is_admin=_is_admin(),
    )
    return success_response({"outputs": outputs, "count": len(outputs)})


@ai_bp.route("/rooms/<room_id>/ai/usage", methods=["GET"])
@require_auth
def get_ai_usage(room_id: str):
    """Get daily AI generation usage for the current user.
    ---
    tags:
      - AI
    summary: Get daily AI usage
    responses:
      200:
        description: Daily usage statistics
    """
    usage = _ai_service.get_user_daily_usage(g.current_user_id)
    return success_response(usage)
