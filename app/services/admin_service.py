"""Admin service for DOMIQ platform."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List, Optional, Tuple

import structlog
from flask import current_app, request

from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.extensions import db, redis_client
from app.models.admin_log import AdminActionType
from app.models.quotation import QuotationStatus
from app.models.user import UserRole
from app.repositories.admin_repository import AdminRepository
from app.repositories.ai_repository import AIRepository
from app.repositories.catalogue_repository import CatalogueRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.quotation_repository import QuotationRepository
from app.repositories.user_repository import UserRepository
from app.services.catalogue_service import CatalogueService
from app.utils.crypto_utils import generate_secure_token, hash_token

logger = structlog.get_logger(__name__)

_admin_repo = AdminRepository()
_quotation_repo = QuotationRepository()
_user_repo = UserRepository()
_project_repo = ProjectRepository()
_ai_repo = AIRepository()
_catalogue_repo = CatalogueRepository()


class AdminService:
    """Service handling all administrative operations with audit logging."""

    @staticmethod
    def _get_ip() -> Optional[str]:
        """Get the current request IP address.

        Returns:
            The remote address string or None.
        """
        try:
            return request.remote_addr
        except RuntimeError:
            return None

    def list_quotations_for_review(
        self,
        status: Optional[str],
        package_tier_id: Optional[str],
        reviewed_by: Optional[str],
        date_from: Optional[date],
        date_to: Optional[date],
        page: int,
        per_page: int,
    ) -> Tuple[list, int]:
        """List all quotations for admin review.

        Args:
            status: Optional status filter.
            package_tier_id: Optional tier filter.
            reviewed_by: Optional reviewer filter.
            date_from: Optional start date filter.
            date_to: Optional end date filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (quotations list, total count).
        """
        return _quotation_repo.list_all_admin(
            status=status,
            package_tier_id=package_tier_id,
            reviewed_by=reviewed_by,
            date_from=date_from,
            date_to=date_to,
            page=page,
            per_page=per_page,
        )

    def get_quotation_for_review(self, admin_id: str, quotation_id: str):
        """Get a quotation for review and auto-transition to under_review.

        Args:
            admin_id: The reviewing admin's ID.
            quotation_id: The quotation's ID.

        Returns:
            The Quotation instance.

        Raises:
            NotFoundError: If quotation not found.
        """
        quotation = _quotation_repo.get_by_id_with_full_detail(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")

        if quotation.status == QuotationStatus.pending_review.value:
            try:
                _quotation_repo.mark_under_review(quotation, admin_id)
                db.session.commit()
            except Exception:
                db.session.rollback()
                raise
            _admin_repo.create_log(
                admin_id=admin_id,
                action_type=AdminActionType.QUOTATION_REVIEWED,
                entity_type="quotation",
                entity_id=quotation_id,
                changes_snapshot={
                    "before": {"status": "pending_review"},
                    "after": {"status": "under_review", "reviewed_by": admin_id},
                },
                ip_address=self._get_ip(),
            )

        return quotation

    def update_quotation_item(
        self,
        admin_id: str,
        quotation_id: str,
        item_id: str,
        override_price: Decimal,
        override_reason: str,
    ):
        """Override the price for a quotation line item.

        Args:
            admin_id: The admin's ID.
            quotation_id: The quotation's ID.
            item_id: The item's ID.
            override_price: The new price.
            override_reason: The reason for the override.

        Returns:
            The updated Quotation instance.

        Raises:
            NotFoundError: If quotation or item not found.
            ValidationError: If validation fails.
        """
        quotation = _quotation_repo.get_by_id_with_full_detail(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")

        if quotation.status != QuotationStatus.under_review.value:
            raise ValidationError("Quotation must be in 'Under Review' status to modify line items.")

        item = _quotation_repo.get_item_by_id(item_id)
        if not item:
            raise NotFoundError("Quotation item not found.")

        if item.quotation_id != quotation_id:
            raise ValidationError("Item does not belong to this quotation.")

        if override_price <= 0:
            raise ValidationError("Override price must be greater than 0.")

        if not override_reason or len(override_reason.strip()) < 5:
            raise ValidationError("Override reason must be provided and at least 5 characters.")

        before = {
            "item_id": item_id,
            "unit_price": str(item.unit_price),
            "admin_override_price": str(item.admin_override_price) if item.admin_override_price else None,
            "line_total": str(item.line_total),
        }

        try:
            _quotation_repo.update_item_override(item, override_price, override_reason)
            _quotation_repo.recalculate_and_save_totals(quotation)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        after = {
            "admin_override_price": str(override_price),
            "override_reason": override_reason,
            "new_line_total": str(item.computed_line_total),
        }
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.QUOTATION_ITEM_OVERRIDDEN,
            entity_type="quotation_item",
            entity_id=item_id,
            changes_snapshot={"before": before, "after": after},
            ip_address=self._get_ip(),
        )

        logger.info("Quotation item overridden", item_id=item_id, admin_id=admin_id, new_price=str(override_price))
        db.session.refresh(quotation)
        return quotation

    def apply_discount(
        self,
        admin_id: str,
        quotation_id: str,
        discount_amount: Decimal,
        discount_reason: str,
    ):
        """Apply a discount to a quotation.

        Args:
            admin_id: The admin's ID.
            quotation_id: The quotation's ID.
            discount_amount: The discount amount.
            discount_reason: The reason for the discount.

        Returns:
            The updated Quotation instance.

        Raises:
            NotFoundError: If quotation not found.
            ValidationError: If validation fails.
        """
        quotation = _quotation_repo.get_by_id_with_full_detail(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")

        if quotation.status != QuotationStatus.under_review.value:
            raise ValidationError("Quotation must be in 'Under Review' status to apply discounts.")

        if discount_amount < 0:
            raise ValidationError("Discount amount cannot be negative.")

        if discount_amount > quotation.subtotal:
            raise ValidationError(
                f"Discount amount SGD {discount_amount:.2f} cannot exceed the subtotal SGD {quotation.subtotal:.2f}."
            )

        if discount_amount > 0 and not discount_reason:
            raise ValidationError("A reason is required when applying a discount.")

        before = {"discount_amount": str(quotation.discount_amount), "grand_total": str(quotation.grand_total)}

        try:
            _quotation_repo.apply_discount(quotation, discount_amount, discount_reason)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.QUOTATION_DISCOUNT_APPLIED,
            entity_type="quotation",
            entity_id=quotation_id,
            changes_snapshot={"before": before, "after": {"discount_amount": str(discount_amount), "grand_total": str(quotation.grand_total)}},
            ip_address=self._get_ip(),
        )
        db.session.refresh(quotation)
        return quotation

    def update_admin_notes(self, admin_id: str, quotation_id: str, notes: str):
        """Update admin notes on a quotation.

        Args:
            admin_id: The admin's ID.
            quotation_id: The quotation's ID.
            notes: The admin notes text.

        Returns:
            The updated Quotation instance.

        Raises:
            NotFoundError: If quotation not found.
            ValidationError: If quotation is finalised.
        """
        quotation = _quotation_repo.get_by_id(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")

        if quotation.status == QuotationStatus.finalised.value:
            raise ValidationError("Cannot update notes on a finalised quotation.")

        before_notes = quotation.admin_notes
        try:
            _quotation_repo.update_admin_notes(quotation, notes)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.QUOTATION_NOTES_UPDATED,
            entity_type="quotation",
            entity_id=quotation_id,
            changes_snapshot={"before": {"admin_notes": before_notes}, "after": {"admin_notes": notes}},
            ip_address=self._get_ip(),
        )
        db.session.refresh(quotation)
        return quotation

    def finalise_quotation(self, admin_id: str, quotation_id: str):
        """Finalise a quotation after review.

        Args:
            admin_id: The admin's ID.
            quotation_id: The quotation's ID.

        Returns:
            The finalised Quotation instance.

        Raises:
            NotFoundError: If quotation not found.
            ValidationError: If finalisation guards fail.
        """
        from app.models.project import ProjectStatus
        quotation = _quotation_repo.get_by_id_with_full_detail(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")

        if quotation.status != QuotationStatus.under_review.value:
            raise ValidationError(
                f"Quotation must be in 'Under Review' status to finalise. Current status: '{quotation.status}'."
            )
        if not quotation.reviewed_by:
            raise ValidationError("Quotation has not been reviewed. Open it for review first.")
        if not quotation.grand_total or quotation.grand_total <= 0:
            raise ValidationError("Cannot finalise a quotation with zero grand total.")

        before = {"status": "under_review", "grand_total": str(quotation.grand_total)}

        try:
            _quotation_repo.mark_finalised(quotation)
            project = _project_repo.get_by_id(quotation.project_id)
            if project:
                _project_repo.update_status(project, ProjectStatus.finalised.value)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        try:
            from app.tasks.export_tasks import generate_quotation_pdf
            generate_quotation_pdf.apply_async(args=[quotation_id], queue="exports")
        except Exception as exc:
            logger.warning("Failed to enqueue PDF generation", error=str(exc))

        try:
            from app.tasks.notification_tasks import send_quotation_ready_email
            if quotation.project:
                send_quotation_ready_email.apply_async(
                    args=[quotation.project.user_id, quotation_id], queue="default"
                )
        except Exception as exc:
            logger.warning("Failed to enqueue quotation ready email", error=str(exc))

        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.QUOTATION_FINALISED,
            entity_type="quotation",
            entity_id=quotation_id,
            changes_snapshot={
                "before": before,
                "after": {
                    "status": "finalised",
                    "finalised_at": quotation.finalised_at.isoformat() if quotation.finalised_at else None,
                    "grand_total": str(quotation.grand_total),
                },
            },
            ip_address=self._get_ip(),
        )
        logger.info("Quotation finalised", quotation_id=quotation_id, admin_id=admin_id, grand_total=str(quotation.grand_total))
        db.session.refresh(quotation)
        return quotation

    def list_users(self, page: int, per_page: int, role: Optional[str], is_active: Optional[bool], email_verified: Optional[bool], search: Optional[str]) -> Tuple[list, int]:
        """List users with filters.

        Args:
            page: Page number.
            per_page: Items per page.
            role: Optional role filter.
            is_active: Optional active filter.
            email_verified: Optional email verified filter.
            search: Optional search string.

        Returns:
            Tuple of (users list, total count).
        """
        return _user_repo.list_all(page=page, per_page=per_page, role=role, is_active=is_active, email_verified=email_verified, search=search)

    def get_user_detail(self, user_id: str):
        """Get user detail including related counts.

        Args:
            user_id: The user's ID.

        Returns:
            The User instance.

        Raises:
            NotFoundError: If user not found.
        """
        user = _user_repo.get_user_by_id_admin(user_id)
        if not user:
            raise NotFoundError("User not found.")
        return user

    def verify_user_email(self, admin_id: str, target_user_id: str):
        """Manually verify a user's email.

        Args:
            admin_id: The admin's ID.
            target_user_id: The target user's ID.

        Returns:
            The updated User instance.

        Raises:
            NotFoundError: If user not found.
            ConflictError: If email already verified.
        """
        user = _user_repo.get_user_by_id_admin(target_user_id)
        if not user:
            raise NotFoundError("User not found.")
        if user.email_verified:
            raise ConflictError("Email is already verified.")

        try:
            user.email_verified = True
            user.updated_at = datetime.utcnow()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.USER_EMAIL_VERIFIED,
            entity_type="user",
            entity_id=target_user_id,
            changes_snapshot={"before": {"email_verified": False}, "after": {"email_verified": True}},
            ip_address=self._get_ip(),
        )
        return user

    def deactivate_user(self, admin_id: str, target_user_id: str):
        """Deactivate a user account.

        Args:
            admin_id: The admin's ID.
            target_user_id: The target user's ID.

        Returns:
            The updated User instance.

        Raises:
            ValidationError: If trying to deactivate self.
            NotFoundError: If user not found.
            ConflictError: If already inactive.
        """
        if target_user_id == admin_id:
            raise ValidationError("You cannot deactivate your own admin account.")

        user = _user_repo.get_user_by_id_admin(target_user_id)
        if not user:
            raise NotFoundError("User not found.")
        if not user.is_active:
            raise ConflictError("User account is already deactivated.")

        try:
            user.is_active = False
            user.updated_at = datetime.utcnow()
            _user_repo.revoke_all_user_refresh_tokens(target_user_id)
            if user.is_admin():
                redis_client.delete(f"admin:session:{target_user_id}")
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.USER_DEACTIVATED,
            entity_type="user",
            entity_id=target_user_id,
            changes_snapshot={"before": {"is_active": True}, "after": {"is_active": False}},
            ip_address=self._get_ip(),
        )
        return user

    def activate_user(self, admin_id: str, target_user_id: str):
        """Activate a user account.

        Args:
            admin_id: The admin's ID.
            target_user_id: The target user's ID.

        Returns:
            The updated User instance.

        Raises:
            NotFoundError: If user not found.
            ConflictError: If already active.
        """
        user = _user_repo.get_user_by_id_admin(target_user_id)
        if not user:
            raise NotFoundError("User not found.")
        if user.is_active:
            raise ConflictError("User account is already active.")

        try:
            user.is_active = True
            user.updated_at = datetime.utcnow()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.USER_ACTIVATED,
            entity_type="user",
            entity_id=target_user_id,
            changes_snapshot={"before": {"is_active": False}, "after": {"is_active": True}},
            ip_address=self._get_ip(),
        )
        return user

    def force_password_reset(self, admin_id: str, target_user_id: str) -> None:
        """Force a password reset for a user.

        Args:
            admin_id: The admin's ID.
            target_user_id: The target user's ID.

        Raises:
            NotFoundError: If user not found.
        """
        user = _user_repo.get_user_by_id_admin(target_user_id)
        if not user:
            raise NotFoundError("User not found.")

        reset_token = generate_secure_token(32)
        token_hash_val = hash_token(reset_token)
        ttl = int(current_app.config.get("PASSWORD_RESET_TTL_SECONDS", 3600))
        redis_client.set(f"password_reset:{target_user_id}", token_hash_val, ex=ttl)
        _user_repo.revoke_all_user_refresh_tokens(target_user_id)
        db.session.commit()

        try:
            from app.tasks.notification_tasks import send_password_reset_email
            send_password_reset_email.apply_async(args=[target_user_id, reset_token], queue="default")
        except Exception as exc:
            logger.warning("Failed to queue force password reset email", error=str(exc))

        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.USER_PASSWORD_RESET_FORCED,
            entity_type="user",
            entity_id=target_user_id,
            changes_snapshot=None,
            ip_address=self._get_ip(),
        )
        logger.info("Force password reset triggered", target_user_id=target_user_id, admin_id=admin_id)

    def create_material(self, admin_id: str, **material_data):
        """Create a new material and write audit log.

        Args:
            admin_id: The admin's ID.
            **material_data: Material field data.

        Returns:
            The created Material instance.
        """
        from app.services.catalogue_service import CatalogueService
        material = CatalogueService().create_material(admin_id=admin_id, **material_data)
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.MATERIAL_CREATED,
            entity_type="material",
            entity_id=material.id,
            changes_snapshot={"before": None, "after": material.to_dict()},
            ip_address=self._get_ip(),
        )
        return material

    def update_material(self, admin_id: str, material_id: str, **update_data):
        """Update a material and write audit log.

        Args:
            admin_id: The admin's ID.
            material_id: The material's ID.
            **update_data: Fields to update.

        Returns:
            The updated Material instance.
        """
        from app.services.catalogue_service import CatalogueService
        before_material = _catalogue_repo.get_material_by_id(material_id)
        before = before_material.to_dict() if before_material else None
        material = CatalogueService().update_material(material_id=material_id, admin_id=admin_id, **update_data)
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.MATERIAL_UPDATED,
            entity_type="material",
            entity_id=material_id,
            changes_snapshot={"before": before, "after": material.to_dict()},
            ip_address=self._get_ip(),
        )
        return material

    def create_pricing_rule(self, admin_id: str, **rule_data):
        """Create a new pricing rule and write audit log.

        Args:
            admin_id: The admin's ID.
            **rule_data: Pricing rule field data.

        Returns:
            The created PricingRule instance.
        """
        from app.services.catalogue_service import CatalogueService
        rule = CatalogueService().create_pricing_rule(admin_id=admin_id, **rule_data)
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.PRICING_RULE_CREATED,
            entity_type="pricing_rule",
            entity_id=rule.id,
            changes_snapshot={"before": None, "after": rule.to_dict()},
            ip_address=self._get_ip(),
        )
        return rule

    def update_pricing_rule(self, admin_id: str, rule_id: str, **update_data):
        """Update a pricing rule and write audit log.

        Args:
            admin_id: The admin's ID.
            rule_id: The rule's ID.
            **update_data: Fields to update.

        Returns:
            The updated PricingRule instance.
        """
        from app.services.catalogue_service import CatalogueService
        rule = CatalogueService().update_pricing_rule(rule_id=rule_id, admin_id=admin_id, **update_data)
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.PRICING_RULE_UPDATED,
            entity_type="pricing_rule",
            entity_id=rule_id,
            changes_snapshot={"before": None, "after": rule.to_dict()},
            ip_address=self._get_ip(),
        )
        return rule

    def create_category(self, admin_id: str, **category_data):
        """Create a new material category and write audit log.

        Args:
            admin_id: The admin's ID.
            **category_data: Category field data.

        Returns:
            The created MaterialCategory instance.
        """
        from app.services.catalogue_service import CatalogueService
        category = CatalogueService().create_category(admin_id=admin_id, **category_data)
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.CATEGORY_CREATED,
            entity_type="category",
            entity_id=category.id,
            changes_snapshot={"before": None, "after": category.to_dict()},
            ip_address=self._get_ip(),
        )
        return category

    def update_category(self, admin_id: str, category_id: str, **update_data):
        """Update a material category and write audit log.

        Args:
            admin_id: The admin's ID.
            category_id: The category's ID.
            **update_data: Fields to update.

        Returns:
            The updated MaterialCategory instance.
        """
        from app.services.catalogue_service import CatalogueService
        category = CatalogueService().update_category(category_id=category_id, admin_id=admin_id, **update_data)
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=AdminActionType.CATEGORY_UPDATED,
            entity_type="category",
            entity_id=category_id,
            changes_snapshot={"before": None, "after": category.to_dict()},
            ip_address=self._get_ip(),
        )
        return category

    def list_ai_outputs_admin(self, is_flagged, status, provider, room_type, page, per_page):
        """List AI outputs for admin review.

        Args:
            is_flagged: Optional flagged filter.
            status: Optional status filter.
            provider: Optional provider filter.
            room_type: Optional room type filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (outputs list, total count).
        """
        return _ai_repo.list_all_admin(is_flagged=is_flagged, status=status, provider=provider, room_type=room_type, page=page, per_page=per_page)

    def flag_ai_output(self, admin_id: str, output_id: str, is_flagged: bool, flag_reason: Optional[str] = None):
        """Toggle the flagged status of an AI output.

        Args:
            admin_id: The admin's ID.
            output_id: The AI output's ID.
            is_flagged: The new flagged status.
            flag_reason: Optional reason for flagging.

        Returns:
            The updated AIOutput instance.

        Raises:
            NotFoundError: If output not found.
            ConflictError: If already in target state.
        """
        ai_output = _ai_repo.get_by_id(output_id)
        if not ai_output:
            raise NotFoundError("AI output not found.")

        if ai_output.is_flagged == is_flagged:
            state = "flagged" if is_flagged else "unflagged"
            raise ConflictError(f"AI output is already {state}.")

        before = {"is_flagged": not is_flagged}
        try:
            _ai_repo.update_flagged(ai_output, is_flagged)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        action = AdminActionType.AI_OUTPUT_FLAGGED if is_flagged else AdminActionType.AI_OUTPUT_UNFLAGGED
        _admin_repo.create_log(
            admin_id=admin_id,
            action_type=action,
            entity_type="ai_output",
            entity_id=output_id,
            changes_snapshot={"before": before, "after": {"is_flagged": is_flagged, "reason": flag_reason}},
            ip_address=self._get_ip(),
        )
        db.session.refresh(ai_output)
        return ai_output

    def list_audit_logs(self, admin_id, action_type, entity_type, entity_id, date_from, date_to, page, per_page):
        """List audit log entries with filters.

        Args:
            admin_id: Optional admin filter.
            action_type: Optional action type filter.
            entity_type: Optional entity type filter.
            entity_id: Optional entity ID filter.
            date_from: Optional start datetime.
            date_to: Optional end datetime.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (logs list, total count).
        """
        return _admin_repo.list_all(
            admin_id=admin_id,
            action_type=action_type,
            entity_type=entity_type,
            entity_id=entity_id,
            date_from=date_from,
            date_to=date_to,
            page=page,
            per_page=per_page,
        )

    def get_dashboard_overview(self) -> dict:
        """Get high-level dashboard statistics.

        Returns:
            Dict with aggregated platform statistics.
        """
        from app.models.quotation import Quotation
        from app.models.user import User

        total_users = User.query.filter_by(is_active=True).count()
        from app.models.project import Project
        total_projects = Project.query.filter(Project.deleted_at.is_(None)).count()

        qbystatus = {}
        for status in ["pending_review", "under_review", "finalised"]:
            qbystatus[status] = Quotation.query.filter_by(status=status).count()

        try:
            cost_data = _ai_repo.get_total_cost_all_providers(date(2020, 1, 1), date.today())
            total_ai_cost = sum(cost_data.values())
        except Exception:
            total_ai_cost = Decimal("0.00")

        return {
            "total_users": total_users,
            "total_projects": total_projects,
            "quotations_by_status": qbystatus,
            "total_ai_cost_sgd": str(total_ai_cost),
            "generated_at": datetime.utcnow().isoformat(),
        }

    def get_quotation_volume_by_week(self, weeks: int = 8) -> List[dict]:
        """Get quotation volume per week.

        Args:
            weeks: Number of weeks to look back.

        Returns:
            List of weekly volume dicts.
        """
        from app.models.quotation import Quotation
        from sqlalchemy import func

        results = []
        today = date.today()
        for i in range(weeks - 1, -1, -1):
            week_end = today - timedelta(days=today.weekday() + 7 * i)
            week_start = week_end - timedelta(days=6)
            start_dt = datetime.combine(week_start, datetime.min.time())
            end_dt = datetime.combine(week_end, datetime.max.time())
            count = Quotation.query.filter(
                Quotation.created_at >= start_dt,
                Quotation.created_at <= end_dt,
            ).count()
            total_val = db.session.query(func.sum(Quotation.grand_total)).filter(
                Quotation.created_at >= start_dt,
                Quotation.created_at <= end_dt,
            ).scalar() or Decimal("0.00")
            results.append({
                "week_start": week_start.isoformat(),
                "week_end": week_end.isoformat(),
                "count": count,
                "total_value_sgd": str(total_val),
            })
        return results

    def get_ai_cost_by_day(self, days: int = 30) -> List[dict]:
        """Get AI generation cost per day.

        Args:
            days: Number of days to look back.

        Returns:
            List of daily cost dicts.
        """
        from app.models.ai_output import AIOutput, AIStatus
        from sqlalchemy import func, cast
        from sqlalchemy.types import Date

        results = []
        today = date.today()
        for i in range(days - 1, -1, -1):
            target_date = today - timedelta(days=i)
            start_dt = datetime.combine(target_date, datetime.min.time())
            end_dt = datetime.combine(target_date, datetime.max.time())
            count = AIOutput.query.filter(
                AIOutput.created_at >= start_dt,
                AIOutput.created_at <= end_dt,
                AIOutput.status == AIStatus.completed.value,
            ).count()
            cost = db.session.query(func.sum(AIOutput.generation_cost)).filter(
                AIOutput.created_at >= start_dt,
                AIOutput.created_at <= end_dt,
                AIOutput.status == AIStatus.completed.value,
                AIOutput.is_fallback.is_(False),
            ).scalar() or Decimal("0.00")
            results.append({
                "date": target_date.isoformat(),
                "cost_sgd": str(cost),
                "generation_count": count,
            })
        return results

    def get_top_users_by_ai_usage(self, limit: int = 10) -> List[dict]:
        """Get top users by AI generation count.

        Args:
            limit: Maximum number of users to return.

        Returns:
            List of user usage dicts.
        """
        from app.models.ai_output import AIOutput, AIStatus
        from app.models.project import Project
        from app.models.room import Room
        from app.models.user import User
        from sqlalchemy import func

        results = (
            db.session.query(
                User.id,
                User.email,
                User.full_name,
                func.count(AIOutput.id).label("generation_count"),
                func.sum(AIOutput.generation_cost).label("total_cost"),
            )
            .join(Project, Project.user_id == User.id)
            .join(Room, Room.project_id == Project.id)
            .join(AIOutput, AIOutput.room_id == Room.id)
            .filter(AIOutput.status == AIStatus.completed.value)
            .group_by(User.id, User.email, User.full_name)
            .order_by(func.count(AIOutput.id).desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "user_id": row[0],
                "user_email": row[1],
                "user_name": row[2],
                "generation_count": row[3],
                "total_cost_sgd": str(row[4] or Decimal("0.00")),
            }
            for row in results
        ]
