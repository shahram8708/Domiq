"""Admin blueprint routes for DOMIQ platform."""

from decimal import Decimal
from typing import Optional

from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_admin
from app.services.admin_service import AdminService
from app.services.catalogue_service import CatalogueService
from app.utils.pagination import get_pagination_params
from app.utils.response_utils import paginated_response, success_response

admin_bp = Blueprint("admin", __name__)
_admin_service = AdminService()
_catalogue_service = CatalogueService()


@admin_bp.route("/quotations", methods=["GET"])
@require_admin
def list_quotations():
    """List all quotations for admin review.
    ---
    tags:
      - Admin
    summary: List all quotations
    description: Requires admin role. Admin session must be active (30-min inactivity TTL).
    responses:
      200:
        description: Paginated quotations list
    """
    params = get_pagination_params(request)
    status = request.args.get("status")
    package_tier_id = request.args.get("package_tier_id")
    reviewed_by = request.args.get("reviewed_by")
    date_from = None
    date_to = None
    if request.args.get("date_from"):
        from datetime import datetime
        try:
            date_from = datetime.strptime(request.args["date_from"], "%Y-%m-%d").date()
        except ValueError:
            pass
    if request.args.get("date_to"):
        from datetime import datetime
        try:
            date_to = datetime.strptime(request.args["date_to"], "%Y-%m-%d").date()
        except ValueError:
            pass

    quotations, total = _admin_service.list_quotations_for_review(
        status=status,
        package_tier_id=package_tier_id,
        reviewed_by=reviewed_by,
        date_from=date_from,
        date_to=date_to,
        page=params.page,
        per_page=params.per_page,
    )
    return paginated_response([q.to_dict(admin_view=True) for q in quotations], params.page, params.per_page, total)


@admin_bp.route("/quotations/<quotation_id>", methods=["GET"])
@require_admin
def get_quotation(quotation_id: str):
    """Get quotation detail for review — auto-transitions to under_review.
    ---
    tags:
      - Admin
    summary: Get quotation for review
    description: Requires admin role. Auto-transitions pending_review to under_review.
    responses:
      200:
        description: Quotation detail
      404:
        description: Not found
    """
    quotation = _admin_service.get_quotation_for_review(g.current_user_id, quotation_id)
    return success_response(quotation.to_dict(admin_view=True))


@admin_bp.route("/quotations/<quotation_id>", methods=["PATCH"])
@require_admin
def update_quotation(quotation_id: str):
    """Update quotation — override items, apply discount, set notes.
    ---
    tags:
      - Admin
    summary: Update quotation
    description: Requires admin role. Can override line item prices, apply discounts, set notes.
    responses:
      200:
        description: Quotation updated
    """
    data = request.get_json(silent=True) or {}

    for override in data.get("item_overrides", []):
        _admin_service.update_quotation_item(
            admin_id=g.current_user_id,
            quotation_id=quotation_id,
            item_id=override.get("item_id", ""),
            override_price=Decimal(str(override.get("override_price", 0))),
            override_reason=override.get("override_reason", ""),
        )

    if data.get("discount_amount") is not None:
        _admin_service.apply_discount(
            admin_id=g.current_user_id,
            quotation_id=quotation_id,
            discount_amount=Decimal(str(data["discount_amount"])),
            discount_reason=data.get("discount_reason", ""),
        )

    if data.get("admin_notes") is not None:
        _admin_service.update_admin_notes(
            admin_id=g.current_user_id,
            quotation_id=quotation_id,
            notes=data["admin_notes"],
        )

    from app.repositories.quotation_repository import QuotationRepository
    quotation = QuotationRepository().get_by_id_with_full_detail(quotation_id)
    return success_response(quotation.to_dict(admin_view=True))


@admin_bp.route("/quotations/<quotation_id>/finalise", methods=["POST"])
@require_admin
def finalise_quotation(quotation_id: str):
    """Finalise a quotation.
    ---
    tags:
      - Admin
    summary: Finalise quotation
    description: Requires admin role. Transitions quotation to finalised, queues PDF and notification.
    responses:
      200:
        description: Quotation finalised
      422:
        description: Guards failed
    """
    quotation = _admin_service.finalise_quotation(g.current_user_id, quotation_id)
    return success_response(
        {"message": "Quotation finalised successfully. PDF generation has been queued.", "quotation": quotation.to_dict(admin_view=True)}
    )


@admin_bp.route("/projects", methods=["GET"])
@require_admin
def list_projects():
    """List all projects across all users.
    ---
    tags:
      - Admin
    summary: List all projects
    description: Requires admin role.
    responses:
      200:
        description: Paginated projects list
    """
    params = get_pagination_params(request)
    from app.services.project_service import ProjectService
    projects, total = ProjectService().get_all_projects_admin(
        status=request.args.get("status"),
        user_id_filter=request.args.get("user_id"),
        property_type=request.args.get("property_type"),
        page=params.page,
        per_page=params.per_page,
    )
    return paginated_response([p.to_dict(include_rooms=True) for p in projects], params.page, params.per_page, total)


@admin_bp.route("/users", methods=["GET"])
@require_admin
def list_users():
    """List all users with filters.
    ---
    tags:
      - Admin
    summary: List users
    description: Requires admin role.
    responses:
      200:
        description: Paginated users list
    """
    params = get_pagination_params(request)
    is_active_raw = request.args.get("is_active")
    is_active = None
    if is_active_raw is not None:
        is_active = is_active_raw.lower() == "true"
    email_verified_raw = request.args.get("email_verified")
    email_verified = None
    if email_verified_raw is not None:
        email_verified = email_verified_raw.lower() == "true"

    users, total = _admin_service.list_users(
        page=params.page,
        per_page=params.per_page,
        role=request.args.get("role"),
        is_active=is_active,
        email_verified=email_verified,
        search=request.args.get("search"),
    )
    return paginated_response([u.to_dict() for u in users], params.page, params.per_page, total)


@admin_bp.route("/users/<user_id>", methods=["GET"])
@require_admin
def get_user(user_id: str):
    """Get user detail.
    ---
    tags:
      - Admin
    summary: Get user detail
    description: Requires admin role.
    responses:
      200:
        description: User detail
    """
    user = _admin_service.get_user_detail(user_id)
    d = user.to_dict()
    d["project_count"] = user.projects.count() if hasattr(user, "projects") else 0
    return success_response(d)


@admin_bp.route("/users/<user_id>", methods=["PATCH"])
@require_admin
def update_user(user_id: str):
    """Update a user account.
    ---
    tags:
      - Admin
    summary: Update user
    description: Requires admin role. Can verify email, deactivate/activate, force password reset.
    responses:
      200:
        description: User updated
    """
    data = request.get_json(silent=True) or {}
    if data.get("email_verified") is True:
        _admin_service.verify_user_email(g.current_user_id, user_id)
    if data.get("is_active") is False:
        _admin_service.deactivate_user(g.current_user_id, user_id)
    elif data.get("is_active") is True:
        _admin_service.activate_user(g.current_user_id, user_id)
    if data.get("force_password_reset") is True:
        _admin_service.force_password_reset(g.current_user_id, user_id)

    user = _admin_service.get_user_detail(user_id)
    return success_response(user.to_dict())


@admin_bp.route("/materials", methods=["GET"])
@require_admin
def list_materials():
    """List all materials including inactive.
    ---
    tags:
      - Admin
    summary: List all materials
    description: Requires admin role.
    responses:
      200:
        description: Paginated materials list
    """
    params = get_pagination_params(request)
    category_id = request.args.get("category_id")
    is_active_raw = request.args.get("is_active")
    is_active = True
    if is_active_raw is not None:
        is_active = is_active_raw.lower() == "true"

    from app.repositories.catalogue_repository import CatalogueRepository
    materials, total = CatalogueRepository().get_all_active_materials(
        category_id=category_id, is_active=is_active, page=params.page, per_page=params.per_page
    )
    return paginated_response([m.to_dict() for m in materials], params.page, params.per_page, total)


@admin_bp.route("/materials", methods=["POST"])
@require_admin
def create_material():
    """Create a new material.
    ---
    tags:
      - Admin
    summary: Create material
    description: Requires admin role.
    responses:
      201:
        description: Material created
    """
    data = request.get_json(silent=True) or {}
    material = _admin_service.create_material(
        admin_id=g.current_user_id,
        category_id=data.get("category_id", ""),
        name=data.get("name", ""),
        code=data.get("code", ""),
        description=data.get("description"),
        unit=data.get("unit", ""),
        attributes=data.get("attributes", {}),
    )
    return success_response(material.to_dict(), status_code=201)


@admin_bp.route("/materials/<material_id>", methods=["PATCH"])
@require_admin
def update_material(material_id: str):
    """Update a material.
    ---
    tags:
      - Admin
    summary: Update material
    description: Requires admin role.
    responses:
      200:
        description: Material updated
    """
    data = request.get_json(silent=True) or {}
    update_fields = {k: v for k, v in data.items() if k in ("name", "description", "unit", "attributes", "is_active", "code", "category_id")}
    material = _admin_service.update_material(
        admin_id=g.current_user_id, material_id=material_id, **update_fields
    )
    return success_response(material.to_dict())


@admin_bp.route("/pricing-rules", methods=["GET"])
@require_admin
def list_pricing_rules():
    """List pricing rules with filters.
    ---
    tags:
      - Admin
    summary: List pricing rules
    description: Requires admin role.
    responses:
      200:
        description: Paginated pricing rules
    """
    params = get_pagination_params(request)
    is_active_raw = request.args.get("is_active_today")
    is_active_today = is_active_raw.lower() == "true" if is_active_raw else False

    from app.repositories.catalogue_repository import CatalogueRepository
    rules, total = CatalogueRepository().get_all_pricing_rules(
        package_tier_id=request.args.get("package_tier_id"),
        room_type=request.args.get("room_type"),
        cost_type=request.args.get("cost_type"),
        is_active_today=is_active_today,
        page=params.page,
        per_page=params.per_page,
    )
    return paginated_response([r.to_dict() for r in rules], params.page, params.per_page, total)


@admin_bp.route("/pricing-rules", methods=["POST"])
@require_admin
def create_pricing_rule():
    """Create a new pricing rule.
    ---
    tags:
      - Admin
    summary: Create pricing rule
    description: Requires admin role.
    responses:
      201:
        description: Pricing rule created
    """
    data = request.get_json(silent=True) or {}
    from datetime import datetime
    effective_from = datetime.strptime(data.get("effective_from", ""), "%Y-%m-%d").date()
    effective_until = None
    if data.get("effective_until"):
        effective_until = datetime.strptime(data["effective_until"], "%Y-%m-%d").date()

    rule = _admin_service.create_pricing_rule(
        admin_id=g.current_user_id,
        package_tier_id=data.get("package_tier_id", ""),
        room_type=data.get("room_type"),
        material_id=data.get("material_id"),
        cost_type=data.get("cost_type", ""),
        unit_price=Decimal(str(data.get("unit_price", 0))),
        effective_from=effective_from,
        effective_until=effective_until,
    )
    return success_response(rule.to_dict(), status_code=201)


@admin_bp.route("/pricing-rules/<rule_id>", methods=["PATCH"])
@require_admin
def update_pricing_rule(rule_id: str):
    """Update a pricing rule.
    ---
    tags:
      - Admin
    summary: Update pricing rule
    description: Requires admin role.
    responses:
      200:
        description: Pricing rule updated
    """
    data = request.get_json(silent=True) or {}
    update_fields = {}
    if "unit_price" in data:
        update_fields["unit_price"] = Decimal(str(data["unit_price"]))
    if "room_type" in data:
        update_fields["room_type"] = data["room_type"]
    if "cost_type" in data:
        update_fields["cost_type"] = data["cost_type"]

    rule = _admin_service.update_pricing_rule(admin_id=g.current_user_id, rule_id=rule_id, **update_fields)
    return success_response(rule.to_dict())


@admin_bp.route("/categories", methods=["GET"])
@require_admin
def list_categories():
    """List all categories including inactive.
    ---
    tags:
      - Admin
    summary: List categories
    description: Requires admin role.
    responses:
      200:
        description: All categories
    """
    from app.repositories.catalogue_repository import CatalogueRepository
    categories = CatalogueRepository().get_all_active_categories(include_inactive=True)
    return success_response({"categories": [c.to_dict() for c in categories], "count": len(categories)})


@admin_bp.route("/categories", methods=["POST"])
@require_admin
def create_category():
    """Create a new material category.
    ---
    tags:
      - Admin
    summary: Create category
    description: Requires admin role.
    responses:
      201:
        description: Category created
    """
    data = request.get_json(silent=True) or {}
    category = _admin_service.create_category(
        admin_id=g.current_user_id,
        name=data.get("name", ""),
        description=data.get("description"),
        parent_id=data.get("parent_id"),
        sort_order=int(data.get("sort_order", 0)),
    )
    return success_response(category.to_dict(), status_code=201)


@admin_bp.route("/categories/<category_id>", methods=["PATCH"])
@require_admin
def update_category(category_id: str):
    """Update a category.
    ---
    tags:
      - Admin
    summary: Update category
    description: Requires admin role.
    responses:
      200:
        description: Category updated
    """
    data = request.get_json(silent=True) or {}
    update_fields = {k: v for k, v in data.items() if k in ("name", "description", "sort_order", "is_active", "parent_id")}
    category = _admin_service.update_category(admin_id=g.current_user_id, category_id=category_id, **update_fields)
    return success_response(category.to_dict())


@admin_bp.route("/ai-outputs", methods=["GET"])
@require_admin
def list_ai_outputs():
    """List all AI outputs for admin review.
    ---
    tags:
      - Admin
    summary: List AI outputs
    description: Requires admin role.
    responses:
      200:
        description: Paginated AI outputs
    """
    params = get_pagination_params(request)
    is_flagged_raw = request.args.get("is_flagged")
    is_flagged = None
    if is_flagged_raw is not None:
        is_flagged = is_flagged_raw.lower() == "true"

    outputs, total = _admin_service.list_ai_outputs_admin(
        is_flagged=is_flagged,
        status=request.args.get("status"),
        provider=request.args.get("provider"),
        room_type=request.args.get("room_type"),
        page=params.page,
        per_page=params.per_page,
    )

    from app.services.storage import get_storage_provider
    provider = get_storage_provider()
    results = []
    for output in outputs:
        d = output.to_dict()
        if output.output_image_key:
            try:
                d["signed_url"] = provider.get_signed_read_url(output.output_image_key, 86400)
            except Exception:
                d["signed_url"] = None
        else:
            d["signed_url"] = None
        results.append(d)
    return paginated_response(results, params.page, params.per_page, total)


@admin_bp.route("/ai-outputs/<output_id>/flag", methods=["PATCH"])
@require_admin
def flag_ai_output(output_id: str):
    """Flag or unflag an AI output.
    ---
    tags:
      - Admin
    summary: Flag AI output
    description: Requires admin role.
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [is_flagged]
          properties:
            is_flagged:
              type: boolean
            flag_reason:
              type: string
    responses:
      200:
        description: AI output flagged/unflagged
    """
    data = request.get_json(silent=True) or {}
    ai_output = _admin_service.flag_ai_output(
        admin_id=g.current_user_id,
        output_id=output_id,
        is_flagged=data.get("is_flagged", False),
        flag_reason=data.get("flag_reason"),
    )
    return success_response(ai_output.to_dict())


@admin_bp.route("/logs", methods=["GET"])
@require_admin
def list_logs():
    """List audit log entries with filters.
    ---
    tags:
      - Admin
    summary: List audit logs
    description: Requires admin role.
    responses:
      200:
        description: Paginated audit logs
    """
    params = get_pagination_params(request)
    date_from = None
    date_to = None
    if request.args.get("date_from"):
        from datetime import datetime
        try:
            date_from = datetime.fromisoformat(request.args["date_from"])
        except ValueError:
            pass
    if request.args.get("date_to"):
        from datetime import datetime
        try:
            date_to = datetime.fromisoformat(request.args["date_to"])
        except ValueError:
            pass

    logs, total = _admin_service.list_audit_logs(
        admin_id=request.args.get("admin_id"),
        action_type=request.args.get("action_type"),
        entity_type=request.args.get("entity_type"),
        entity_id=request.args.get("entity_id"),
        date_from=date_from,
        date_to=date_to,
        page=params.page,
        per_page=params.per_page,
    )
    return paginated_response([log.to_dict() for log in logs], params.page, params.per_page, total)


@admin_bp.route("/dashboard", methods=["GET"])
@require_admin
def dashboard_overview():
    """Get platform overview metrics.
    ---
    tags:
      - Admin
    summary: Dashboard overview
    description: Requires admin role.
    responses:
      200:
        description: Dashboard statistics
    """
    overview = _admin_service.get_dashboard_overview()
    return success_response(overview)


@admin_bp.route("/dashboard/quotation-volume", methods=["GET"])
@require_admin
def quotation_volume():
    """Get quotation volume by week.
    ---
    tags:
      - Admin
    summary: Quotation volume by week
    description: Requires admin role.
    responses:
      200:
        description: Weekly quotation volume
    """
    weeks = min(int(request.args.get("weeks", 8)), 52)
    data = _admin_service.get_quotation_volume_by_week(weeks=weeks)
    return success_response({"data": data, "period_weeks": weeks})


@admin_bp.route("/dashboard/ai-costs", methods=["GET"])
@require_admin
def ai_costs():
    """Get AI generation cost by day.
    ---
    tags:
      - Admin
    summary: AI costs by day
    description: Requires admin role.
    responses:
      200:
        description: Daily AI costs
    """
    days = min(int(request.args.get("days", 30)), 90)
    data = _admin_service.get_ai_cost_by_day(days=days)
    return success_response({"data": data, "period_days": days})


@admin_bp.route("/dashboard/ai-usage", methods=["GET"])
@require_admin
def ai_usage():
    """Get top users by AI generation usage.
    ---
    tags:
      - Admin
    summary: Top users by AI usage
    description: Requires admin role.
    responses:
      200:
        description: Top users
    """
    limit = min(int(request.args.get("limit", 10)), 50)
    data = _admin_service.get_top_users_by_ai_usage(limit=limit)
    return success_response({"data": data, "limit": limit})
