"""Quotation repository for DOMIQ platform."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import or_

from app.extensions import db
from app.models.quotation import Quotation, QuotationStatus
from app.models.quotation_item import QuotationItem


class QuotationRepository:
    """Repository for Quotation and QuotationItem database operations."""

    def create(
        self,
        project_id: str,
        package_tier_id: str,
        subtotal: Decimal,
        labour_total: Decimal,
        installation_total: Decimal,
        addons_total: Decimal,
        grand_total: Decimal,
    ) -> Quotation:
        """Create and flush a new quotation.

        Args:
            project_id: The project's ID.
            package_tier_id: The package tier's ID.
            subtotal: Base items subtotal.
            labour_total: Labour total.
            installation_total: Installation total.
            addons_total: Add-ons total.
            grand_total: Grand total.

        Returns:
            The created Quotation instance.
        """
        quotation = Quotation(
            project_id=project_id,
            package_tier_id=package_tier_id,
            status=QuotationStatus.pending_review.value,
            subtotal=subtotal,
            labour_total=labour_total,
            installation_total=installation_total,
            addons_total=addons_total,
            grand_total=grand_total,
            discount_amount=Decimal("0.00"),
        )
        db.session.add(quotation)
        db.session.flush()
        return quotation

    def get_by_id(self, quotation_id: str) -> Optional[Quotation]:
        """Get a quotation by ID with eagerly loaded items.

        Args:
            quotation_id: The quotation's ID.

        Returns:
            The Quotation instance or None.
        """
        return Quotation.query.filter_by(id=quotation_id).first()

    def get_by_id_with_full_detail(self, quotation_id: str) -> Optional[Quotation]:
        """Get a quotation by ID with all relationships loaded.

        Args:
            quotation_id: The quotation's ID.

        Returns:
            The Quotation instance with full detail or None.
        """
        return Quotation.query.filter_by(id=quotation_id).first()

    def get_by_project_id(self, project_id: str) -> List[Quotation]:
        """Get all quotations for a project ordered by creation time descending.

        Args:
            project_id: The project's ID.

        Returns:
            List of Quotation instances.
        """
        return Quotation.query.filter_by(project_id=project_id).order_by(Quotation.created_at.desc()).all()

    def get_active_quotation_for_project(self, project_id: str) -> Optional[Quotation]:
        """Get the most recent active (non-finalised) quotation for a project.

        Args:
            project_id: The project's ID.

        Returns:
            The active Quotation instance or None.
        """
        return Quotation.query.filter(
            Quotation.project_id == project_id,
            Quotation.status.in_([QuotationStatus.pending_review.value, QuotationStatus.under_review.value]),
        ).order_by(Quotation.created_at.desc()).first()

    def create_item(
        self,
        quotation_id: str,
        room_id: Optional[str],
        material_id: Optional[str],
        item_type: str,
        description: str,
        quantity: Decimal,
        unit: Optional[str],
        unit_price: Decimal,
        line_total: Decimal,
        sort_order: int,
    ) -> QuotationItem:
        """Create and flush a single quotation line item.

        Args:
            quotation_id: The quotation's ID.
            room_id: Optional room ID.
            material_id: Optional material ID.
            item_type: Item type string.
            description: Human-readable description.
            quantity: Item quantity.
            unit: Optional measurement unit.
            unit_price: Snapshotted unit price (IMMUTABLE after creation).
            line_total: Computed line total.
            sort_order: Display sort order.

        Returns:
            The created QuotationItem instance.
        """
        item = QuotationItem(
            quotation_id=quotation_id,
            room_id=room_id,
            material_id=material_id,
            item_type=item_type,
            description=description,
            quantity=quantity,
            unit=unit,
            unit_price=unit_price,
            line_total=line_total,
            sort_order=sort_order,
        )
        db.session.add(item)
        db.session.flush()
        return item

    def bulk_create_items(self, items_data: List[dict]) -> List[QuotationItem]:
        """Create multiple quotation items in a single flush.

        Args:
            items_data: List of dicts with QuotationItem fields.

        Returns:
            List of created QuotationItem instances.
        """
        items = []
        for data in items_data:
            item = QuotationItem(**data)
            db.session.add(item)
            items.append(item)
        db.session.flush()
        return items

    def update_quotation_totals(
        self,
        quotation: Quotation,
        subtotal: Decimal,
        labour_total: Decimal,
        installation_total: Decimal,
        addons_total: Decimal,
        grand_total: Decimal,
    ) -> Quotation:
        """Update all total fields on a quotation.

        Args:
            quotation: The Quotation instance.
            subtotal: New subtotal.
            labour_total: New labour total.
            installation_total: New installation total.
            addons_total: New add-ons total.
            grand_total: New grand total.

        Returns:
            The updated Quotation instance.
        """
        quotation.subtotal = subtotal
        quotation.labour_total = labour_total
        quotation.installation_total = installation_total
        quotation.addons_total = addons_total
        quotation.grand_total = grand_total
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation

    def update_item_override(
        self,
        item: QuotationItem,
        admin_override_price: Decimal,
        admin_override_reason: str,
    ) -> QuotationItem:
        """Set admin override price on a quotation item.

        Args:
            item: The QuotationItem instance.
            admin_override_price: The overridden price.
            admin_override_reason: The reason for the override.

        Returns:
            The updated QuotationItem instance.
        """
        item.admin_override_price = admin_override_price
        item.admin_override_reason = admin_override_reason
        item.line_total = item.quantity * admin_override_price
        db.session.flush()
        return item

    def apply_discount(
        self, quotation: Quotation, discount_amount: Decimal, discount_reason: str
    ) -> Quotation:
        """Apply a discount to a quotation and recalculate grand total.

        Args:
            quotation: The Quotation instance.
            discount_amount: The discount amount.
            discount_reason: The reason for the discount.

        Returns:
            The updated Quotation instance.
        """
        quotation.discount_amount = discount_amount
        quotation.discount_reason = discount_reason
        quotation.grand_total = quotation.computed_grand_total
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation

    def update_admin_notes(self, quotation: Quotation, admin_notes: str) -> Quotation:
        """Update admin notes on a quotation.

        Args:
            quotation: The Quotation instance.
            admin_notes: The admin notes text.

        Returns:
            The updated Quotation instance.
        """
        quotation.admin_notes = admin_notes
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation

    def update_status(self, quotation: Quotation, new_status: str) -> Quotation:
        """Update the quotation status.

        Args:
            quotation: The Quotation instance.
            new_status: The new status string.

        Returns:
            The updated Quotation instance.
        """
        quotation.status = new_status
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation

    def mark_under_review(self, quotation: Quotation, admin_id: str) -> Quotation:
        """Transition quotation to under_review and record the reviewer.

        Args:
            quotation: The Quotation instance.
            admin_id: The reviewing admin's ID.

        Returns:
            The updated Quotation instance.
        """
        quotation.status = QuotationStatus.under_review.value
        quotation.reviewed_by = admin_id
        quotation.reviewed_at = datetime.utcnow()
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation

    def mark_finalised(self, quotation: Quotation) -> Quotation:
        """Mark a quotation as finalised.

        Args:
            quotation: The Quotation instance.

        Returns:
            The updated Quotation instance.
        """
        quotation.status = QuotationStatus.finalised.value
        quotation.finalised_at = datetime.utcnow()
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation

    def set_pdf_key(self, quotation: Quotation, pdf_key: str) -> Quotation:
        """Set the PDF storage key on a quotation.

        Args:
            quotation: The Quotation instance.
            pdf_key: The storage key of the generated PDF.

        Returns:
            The updated Quotation instance.
        """
        quotation.pdf_key = pdf_key
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation

    def get_item_by_id(self, item_id: str) -> Optional[QuotationItem]:
        """Get a quotation item by ID.

        Args:
            item_id: The item's ID.

        Returns:
            The QuotationItem instance or None.
        """
        return QuotationItem.query.filter_by(id=item_id).first()

    def list_all_admin(
        self,
        status: Optional[str],
        package_tier_id: Optional[str],
        reviewed_by: Optional[str],
        date_from: Optional[date],
        date_to: Optional[date],
        page: int,
        per_page: int,
    ) -> Tuple[List[Quotation], int]:
        """List all quotations for admin review with filters.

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
        query = Quotation.query
        if status:
            query = query.filter_by(status=status)
        if package_tier_id:
            query = query.filter_by(package_tier_id=package_tier_id)
        if reviewed_by:
            query = query.filter_by(reviewed_by=reviewed_by)
        if date_from:
            query = query.filter(Quotation.created_at >= datetime.combine(date_from, datetime.min.time()))
        if date_to:
            query = query.filter(Quotation.created_at <= datetime.combine(date_to, datetime.max.time()))
        query = query.order_by(Quotation.created_at.desc())
        total = query.count()
        quotations = query.offset((page - 1) * per_page).limit(per_page).all()
        return quotations, total

    def recalculate_and_save_totals(self, quotation: Quotation) -> Quotation:
        """Recalculate all totals from current item prices and save.

        Args:
            quotation: The Quotation instance.

        Returns:
            The updated Quotation instance with recalculated totals.
        """
        subtotal = Decimal("0.00")
        labour_total = Decimal("0.00")
        installation_total = Decimal("0.00")
        addons_total = Decimal("0.00")

        for item in quotation.items:
            effective = item.effective_price
            line = item.quantity * effective
            item.line_total = line

            if item.item_type == "base":
                subtotal += line
            elif item.item_type == "labour":
                labour_total += line
            elif item.item_type == "installation":
                installation_total += line
            elif item.item_type == "addon":
                addons_total += line

        grand_total = subtotal + labour_total + installation_total + addons_total - (quotation.discount_amount or Decimal("0.00"))

        quotation.subtotal = subtotal
        quotation.labour_total = labour_total
        quotation.installation_total = installation_total
        quotation.addons_total = addons_total
        quotation.grand_total = grand_total
        quotation.updated_at = datetime.utcnow()
        db.session.flush()
        return quotation
