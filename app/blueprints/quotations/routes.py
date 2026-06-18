"""Quotations blueprint routes for DOMIQ platform."""

from flask import Blueprint, g, make_response, request

from app.middleware.auth_middleware import require_auth
from app.services.quotation_service import QuotationService
from app.utils.pagination import get_pagination_params
from app.utils.response_utils import paginated_response, success_response

quotations_bp = Blueprint("quotations", __name__)
_quotation_service = QuotationService()


def _is_admin() -> bool:
    return getattr(g, "current_user_role", "") == "admin"


@quotations_bp.route("/", methods=["POST"])
@require_auth
def generate_quotation():
    """Generate a quotation for a project.
    ---
    tags:
      - Quotations
    summary: Generate quotation
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [project_id, package_tier_id]
          properties:
            project_id:
              type: string
            package_tier_id:
              type: string
    responses:
      201:
        description: Quotation generated
      200:
        description: Existing pending quotation returned
      422:
        description: Project not ready or rooms unconfigured
    """
    data = request.get_json(silent=True) or {}
    project_id = data.get("project_id", "")
    package_tier_id = data.get("package_tier_id", "")

    quotation = _quotation_service.generate_quotation(
        user_id=g.current_user_id,
        project_id=project_id,
        package_tier_id=package_tier_id,
        is_admin=_is_admin(),
    )

    was_existing = quotation.status != "pending_review" or True
    status_code = 201

    if _is_admin():
        payload = quotation.to_dict(admin_view=True)
    else:
        payload = quotation.to_dict()

    return success_response(payload, status_code=status_code)


@quotations_bp.route("/", methods=["GET"])
@require_auth
def list_quotations():
    """List quotations for the current user.
    ---
    tags:
      - Quotations
    summary: List quotations
    responses:
      200:
        description: Paginated list of quotations
    """
    params = get_pagination_params(request)

    if _is_admin():
        from app.repositories.quotation_repository import QuotationRepository
        status = request.args.get("status")
        package_tier_id = request.args.get("package_tier_id")
        quotations, total = QuotationRepository().list_all_admin(
            status=status,
            package_tier_id=package_tier_id,
            reviewed_by=None,
            date_from=None,
            date_to=None,
            page=params.page,
            per_page=params.per_page,
        )
    else:
        quotations, total = _quotation_service.get_quotation_list_for_user(
            g.current_user_id, params.page, params.per_page
        )

    items = [q.to_dict(admin_view=_is_admin()) for q in quotations]
    return paginated_response(items, params.page, params.per_page, total)


@quotations_bp.route("/<quotation_id>", methods=["GET"])
@require_auth
def get_quotation(quotation_id: str):
    """Get quotation detail.
    ---
    tags:
      - Quotations
    summary: Get quotation
    responses:
      200:
        description: Quotation detail
      404:
        description: Not found
    """
    quotation = _quotation_service.get_quotation(
        user_id=g.current_user_id,
        quotation_id=quotation_id,
        is_admin=_is_admin(),
    )
    if _is_admin():
        return success_response(quotation.to_dict(admin_view=True))
    return success_response(quotation.to_dict())


@quotations_bp.route("/<quotation_id>/export", methods=["GET"])
@require_auth
def export_quotation(quotation_id: str):
    """Get signed URL for PDF export or trigger generation.
    ---
    tags:
      - Quotations
    summary: Export quotation PDF
    responses:
      200:
        description: Signed URL ready
      202:
        description: PDF generation queued
      422:
        description: Quotation not finalised
    """
    result = _quotation_service.request_export(
        user_id=g.current_user_id,
        quotation_id=quotation_id,
        is_admin=_is_admin(),
    )

    if result.get("status") == "ready":
        return success_response(result)

    resp_data, status_code = success_response(result)
    resp = make_response(resp_data, 202)
    resp.headers["Retry-After"] = "30"
    return resp
