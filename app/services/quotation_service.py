"""Quotation service for DOMIQ platform."""

from decimal import Decimal
from typing import List, Optional, Tuple

import structlog

from app.exceptions import NotFoundError, ValidationError
from app.extensions import db
from app.models.project import ProjectStatus
from app.models.quotation import QuotationStatus
from app.repositories.project_repository import ProjectRepository
from app.repositories.quotation_repository import QuotationRepository
from app.repositories.room_repository import RoomRepository
from app.services.catalogue_service import CatalogueService
from app.services.quotation_engine import QuotationEngine
from app.utils.metrics import quotation_grand_total_sgd, quotations_generated_total

logger = structlog.get_logger(__name__)

_project_repo = ProjectRepository()
_room_repo = RoomRepository()
_quotation_repo = QuotationRepository()


class QuotationService:
    """Service handling quotation generation and management."""

    def generate_quotation(
        self,
        user_id: str,
        project_id: str,
        package_tier_id: str,
        is_admin: bool = False,
    ):
        """Generate a quotation for a project.

        Args:
            user_id: The requesting user's ID.
            project_id: The project's ID.
            package_tier_id: The package tier's ID.
            is_admin: If True, skip ownership check.

        Returns:
            The created or existing Quotation instance.

        Raises:
            NotFoundError: If project or tier not found.
            ValidationError: If project status is invalid or rooms unconfigured.
            QuotationAssemblyError: If engine fails to assemble.
        """
        if is_admin:
            project = _project_repo.get_by_id(project_id)
        else:
            project = _project_repo.get_by_id_for_user(project_id, user_id)

        if not project:
            raise NotFoundError("Project not found.")

        if project.status != ProjectStatus.in_progress.value:
            raise ValidationError(
                f"Quotations can only be generated for projects in 'In Progress' status. "
                f"Current status: '{project.status}'."
            )

        package_tier = CatalogueService().get_package_tier_by_id(package_tier_id)

        existing = _quotation_repo.get_active_quotation_for_project(project_id)
        if existing and existing.status == QuotationStatus.pending_review.value:
            logger.info("Returning existing pending quotation", quotation_id=existing.id)
            return existing

        rooms = _room_repo.list_for_project(project_id)
        unconfigured = [r for r in rooms if r.status == "draft"]
        if unconfigured:
            names = [r.name for r in unconfigured]
            raise ValidationError(
                f"All rooms must be configured before generating a quotation. "
                f"Unconfigured rooms: {names}"
            )

        engine = QuotationEngine()
        assembly = engine.assemble(project_id=project_id, rooms=rooms, package_tier=package_tier)

        try:
            quotation = _quotation_repo.create(
                project_id=project_id,
                package_tier_id=package_tier_id,
                subtotal=assembly.subtotal,
                labour_total=assembly.labour_total,
                installation_total=assembly.installation_total,
                addons_total=assembly.addons_total,
                grand_total=assembly.grand_total,
            )

            items_data = []
            for line in assembly.all_line_items:
                items_data.append(
                    {
                        "quotation_id": quotation.id,
                        "room_id": line.room_id,
                        "material_id": line.material_id,
                        "item_type": line.item_type,
                        "description": line.description,
                        "quantity": line.quantity,
                        "unit": line.unit,
                        "unit_price": line.unit_price,
                        "line_total": line.line_total,
                        "sort_order": line.sort_order,
                    }
                )
            _quotation_repo.bulk_create_items(items_data)
            _project_repo.update_status(project, ProjectStatus.pending_review.value)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        try:
            from app.tasks.notification_tasks import notify_admin_new_quotation
            notify_admin_new_quotation.apply_async(args=[quotation.id], queue="default")
        except Exception as exc:
            logger.warning("Failed to enqueue admin notification", error=str(exc))

        try:
            quotations_generated_total.labels(package_tier=package_tier.name).inc()
            quotation_grand_total_sgd.labels(package_tier=package_tier.name).observe(
                float(assembly.grand_total)
            )
        except Exception:
            pass

        logger.info(
            "Quotation generated",
            quotation_id=quotation.id,
            project_id=project_id,
            user_id=user_id,
            package_tier_id=package_tier_id,
            grand_total=str(assembly.grand_total),
            room_count=assembly.room_count,
            line_item_count=assembly.line_item_count,
        )

        db.session.refresh(quotation)
        return quotation

    def get_quotation(self, user_id: str, quotation_id: str, is_admin: bool = False):
        """Get a quotation with ownership verification.

        Args:
            user_id: The requesting user's ID.
            quotation_id: The quotation's ID.
            is_admin: If True, skip ownership check.

        Returns:
            The Quotation instance.

        Raises:
            NotFoundError: If quotation not found or not accessible.
        """
        quotation = _quotation_repo.get_by_id_with_full_detail(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")

        if not is_admin:
            if not quotation.project or quotation.project.user_id != user_id:
                raise NotFoundError("Quotation not found.")

        return quotation

    def request_export(self, user_id: str, quotation_id: str, is_admin: bool = False) -> dict:
        """Request PDF export of a quotation.

        Args:
            user_id: The requesting user's ID.
            quotation_id: The quotation's ID.
            is_admin: If True, skip ownership check.

        Returns:
            Dict with status and signed_url (if ready).

        Raises:
            ValidationError: If quotation is not finalised.
        """
        from app.services.export_service import ExportService

        quotation = self.get_quotation(user_id, quotation_id, is_admin)

        if not quotation.is_finalised:
            raise ValidationError(
                "PDF export is only available for finalised quotations. "
                "The quotation is currently under review."
            )

        if quotation.pdf_key:
            url = ExportService().get_export_url(quotation_id)
            return {"status": "ready", "signed_url": url, "expires_in_seconds": 900}

        try:
            from app.tasks.export_tasks import generate_quotation_pdf
            generate_quotation_pdf.apply_async(args=[quotation_id], queue="exports")
        except Exception as exc:
            logger.warning("Failed to enqueue PDF generation", error=str(exc))

        return {
            "status": "generating",
            "message": "PDF is being generated. Please retry in 30 seconds.",
            "signed_url": None,
        }

    def get_quotation_list_for_user(
        self, user_id: str, page: int, per_page: int
    ) -> Tuple[list, int]:
        """Get all quotations for a user's projects.

        Args:
            user_id: The user's ID.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (quotations list, total count).
        """
        projects, _ = _project_repo.list_for_user(user_id, None, 1, 1000)
        project_ids = [p.id for p in projects]
        if not project_ids:
            return [], 0

        from app.models.quotation import Quotation
        query = Quotation.query.filter(Quotation.project_id.in_(project_ids))
        query = query.order_by(Quotation.created_at.desc())
        total = query.count()
        quotations = query.offset((page - 1) * per_page).limit(per_page).all()
        return quotations, total
