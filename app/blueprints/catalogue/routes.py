"""Catalogue blueprint routes for DOMIQ platform."""

from flask import Blueprint, g, make_response, request

from app.middleware.auth_middleware import require_auth
from app.services.catalogue_service import CatalogueService
from app.utils.pagination import get_pagination_params
from app.utils.response_utils import paginated_response, success_response

catalogue_bp = Blueprint("catalogue", __name__)
_catalogue_service = CatalogueService()


@catalogue_bp.route("/packages", methods=["GET"])
@require_auth
def list_packages():
    """List active package tiers.
    ---
    tags:
      - Catalogue
    summary: List package tiers
    responses:
      200:
        description: List of package tiers
    """
    tiers = _catalogue_service.get_package_tiers()
    resp_data, status_code = success_response(
        {"packages": [t.to_dict() for t in tiers], "count": len(tiers)}
    )
    resp = make_response(resp_data, status_code)
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@catalogue_bp.route("/materials", methods=["GET"])
@require_auth
def list_materials():
    """List active materials with optional filters.
    ---
    tags:
      - Catalogue
    summary: List materials
    parameters:
      - in: query
        name: category_id
        type: string
      - in: query
        name: tier_id
        type: string
      - in: query
        name: page
        type: integer
      - in: query
        name: per_page
        type: integer
    responses:
      200:
        description: Paginated materials list
    """
    params = get_pagination_params(request)
    category_id = request.args.get("category_id")
    tier_id = request.args.get("tier_id")

    materials, total = _catalogue_service.get_materials(
        category_id=category_id,
        tier_id=tier_id,
        page=params.page,
        per_page=params.per_page,
    )
    return paginated_response([m.to_dict() for m in materials], params.page, params.per_page, total)


@catalogue_bp.route("/materials/categories", methods=["GET"])
@require_auth
def list_categories():
    """Get the full material category hierarchy.
    ---
    tags:
      - Catalogue
    summary: Get category tree
    responses:
      200:
        description: Hierarchical category tree
    """
    tree = _catalogue_service.get_category_tree()
    return success_response({"categories": tree, "count": len(tree)})


@catalogue_bp.route("/materials/<material_id>", methods=["GET"])
@require_auth
def get_material(material_id: str):
    """Get a single material by ID.
    ---
    tags:
      - Catalogue
    summary: Get material
    responses:
      200:
        description: Material detail
      404:
        description: Not found
    """
    material = _catalogue_service.get_material_by_id(material_id)
    return success_response(material.to_dict())
