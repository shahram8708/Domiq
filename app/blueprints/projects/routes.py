"""Projects blueprint routes for DOMIQ platform."""

from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_auth
from app.services.project_service import ProjectService
from app.services.room_service import RoomService
from app.utils.pagination import get_pagination_params
from app.utils.response_utils import error_response, paginated_response, success_response

projects_bp = Blueprint("projects", __name__)
_project_service = ProjectService()
_room_service = RoomService()


def _is_admin() -> bool:
    return getattr(g, "current_user_role", "") == "admin"


@projects_bp.route("/", methods=["POST"])
@require_auth
def create_project():
    """Create a new renovation project.
    ---
    tags:
      - Projects
    summary: Create project
    responses:
      201:
        description: Project created
      403:
        description: Email not verified
      422:
        description: Validation error
    """
    data = request.get_json(silent=True) or {}
    from datetime import date
    estimated_start_raw = data.get("estimated_start")
    estimated_start = None
    if estimated_start_raw:
        try:
            from datetime import datetime
            estimated_start = datetime.strptime(estimated_start_raw, "%Y-%m-%d").date()
        except ValueError:
            pass

    project = _project_service.create_project(
        user_id=g.current_user_id,
        name=data.get("name", ""),
        property_type=data.get("property_type", ""),
        estimated_start=estimated_start,
        notes=data.get("notes"),
    )
    return success_response(project.to_dict(include_rooms=True), status_code=201)


@projects_bp.route("/", methods=["GET"])
@require_auth
def list_projects():
    """List projects for the current user.
    ---
    tags:
      - Projects
    summary: List projects
    responses:
      200:
        description: Paginated list of projects
    """
    params = get_pagination_params(request)
    status = request.args.get("status")

    if _is_admin():
        user_id_filter = request.args.get("user_id")
        property_type = request.args.get("property_type")
        projects, total = _project_service.get_all_projects_admin(
            status=status,
            user_id_filter=user_id_filter,
            property_type=property_type,
            page=params.page,
            per_page=params.per_page,
        )
    else:
        projects, total = _project_service.list_projects(
            user_id=g.current_user_id,
            status=status,
            page=params.page,
            per_page=params.per_page,
        )

    return paginated_response([p.to_dict() for p in projects], params.page, params.per_page, total)


@projects_bp.route("/<project_id>", methods=["GET"])
@require_auth
def get_project(project_id: str):
    """Get project detail.
    ---
    tags:
      - Projects
    summary: Get project
    responses:
      200:
        description: Project detail
      404:
        description: Not found
    """
    project = _project_service.get_project(g.current_user_id, project_id, _is_admin())
    return success_response(project.to_dict(include_rooms=True))


@projects_bp.route("/<project_id>", methods=["PATCH"])
@require_auth
def update_project(project_id: str):
    """Update project metadata.
    ---
    tags:
      - Projects
    summary: Update project
    responses:
      200:
        description: Project updated
    """
    data = request.get_json(silent=True) or {}
    from datetime import datetime
    estimated_start = None
    if data.get("estimated_start"):
        try:
            estimated_start = datetime.strptime(data["estimated_start"], "%Y-%m-%d").date()
        except ValueError:
            pass

    project = _project_service.update_project(
        user_id=g.current_user_id,
        project_id=project_id,
        name=data.get("name"),
        property_type=data.get("property_type"),
        estimated_start=estimated_start,
        notes=data.get("notes"),
        is_admin=_is_admin(),
    )
    return success_response(project.to_dict(include_rooms=True))


@projects_bp.route("/<project_id>", methods=["DELETE"])
@require_auth
def delete_project(project_id: str):
    """Soft-delete a project.
    ---
    tags:
      - Projects
    summary: Delete project
    responses:
      200:
        description: Project deleted
    """
    _project_service.delete_project(g.current_user_id, project_id, _is_admin())
    return success_response({"message": "Project deleted successfully."})


@projects_bp.route("/<project_id>/rooms", methods=["POST"])
@require_auth
def add_room(project_id: str):
    """Add a room to a project.
    ---
    tags:
      - Projects
    summary: Add room to project
    responses:
      201:
        description: Room created
    """
    data = request.get_json(silent=True) or {}
    size_sqm = None
    if data.get("size_sqm") is not None:
        from decimal import Decimal
        try:
            size_sqm = Decimal(str(data["size_sqm"]))
        except Exception:
            pass

    room = _room_service.add_room(
        project_id=project_id,
        user_id=g.current_user_id,
        room_type=data.get("room_type", ""),
        name=data.get("name", ""),
        size_sqm=size_sqm,
        is_admin=_is_admin(),
    )
    return success_response(room.to_dict(include_styles=True), status_code=201)


@projects_bp.route("/<project_id>/submit", methods=["POST"])
@require_auth
def submit_project(project_id: str):
    """Submit a project for review.
    ---
    tags:
      - Projects
    summary: Submit project for review
    responses:
      200:
        description: Project submitted
    """
    project = _project_service.transition_status(
        project_id=project_id,
        target_status="pending_review",
        user_id=g.current_user_id,
        is_admin=_is_admin(),
    )
    return success_response(
        {"message": "Project submitted for review successfully.", "project": project.to_dict()}
    )
