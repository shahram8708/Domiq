"""Quotation model for DOMIQ platform."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import CHAR, DateTime, ForeignKey, Index, Numeric, String, Text

from app.extensions import db


class QuotationStatus(enum.Enum):
    """Quotation status enumeration."""

    pending_review = "pending_review"
    under_review = "under_review"
    finalised = "finalised"


class Quotation(db.Model):
    """SQLAlchemy model representing a renovation quotation."""

    __tablename__ = "quotations"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: str = db.Column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    package_tier_id: str = db.Column(
        String(36), ForeignKey("package_tiers.id", ondelete="RESTRICT"), nullable=False
    )
    status: str = db.Column(String(30), nullable=False, default=QuotationStatus.pending_review.value)
    subtotal: Decimal = db.Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    discount_amount: Decimal = db.Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    discount_reason: Optional[str] = db.Column(Text, nullable=True)
    labour_total: Decimal = db.Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    installation_total: Decimal = db.Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    addons_total: Decimal = db.Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    grand_total: Decimal = db.Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    currency: str = db.Column(CHAR(3), nullable=False, default="SGD")
    admin_notes: Optional[str] = db.Column(Text, nullable=True)
    pdf_key: Optional[str] = db.Column(String(512), nullable=True)
    reviewed_by: Optional[str] = db.Column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Optional[datetime] = db.Column(DateTime(timezone=True), nullable=True)
    finalised_at: Optional[datetime] = db.Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at: datetime = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    project = db.relationship("Project", back_populates="quotations", lazy="joined")
    package_tier = db.relationship("PackageTier", back_populates="quotations", lazy="joined")
    items = db.relationship(
        "QuotationItem",
        back_populates="quotation",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="QuotationItem.sort_order",
    )
    reviewer = db.relationship("User", lazy="joined", foreign_keys=[reviewed_by])

    __table_args__ = (
        Index("ix_quotations_project_id", "project_id"),
        Index("ix_quotations_status", "status"),
        Index("ix_quotations_reviewed_by", "reviewed_by"),
    )

    @property
    def computed_grand_total(self) -> Decimal:
        """Recompute grand total from component totals.

        Returns:
            The computed grand total as a Decimal.
        """
        subtotal = self.subtotal or Decimal("0.00")
        labour = self.labour_total or Decimal("0.00")
        installation = self.installation_total or Decimal("0.00")
        addons = self.addons_total or Decimal("0.00")
        discount = self.discount_amount or Decimal("0.00")
        return subtotal + labour + installation + addons - discount

    @property
    def is_finalised(self) -> bool:
        """Check if this quotation has been finalised.

        Returns:
            True if status is finalised.
        """
        return self.status == QuotationStatus.finalised.value

    @property
    def is_pending_review(self) -> bool:
        """Check if this quotation is pending review.

        Returns:
            True if status is pending_review.
        """
        return self.status == QuotationStatus.pending_review.value

    def items_by_room(self, room_id: str) -> list:
        """Get items for a specific room sorted by sort_order.

        Args:
            room_id: The room ID to filter items by.

        Returns:
            List of QuotationItem objects for the room.
        """
        return sorted(
            [item for item in self.items if item.room_id == room_id],
            key=lambda i: i.sort_order,
        )

    def base_items(self) -> list:
        """Get all base cost line items.

        Returns:
            List of base item QuotationItem objects.
        """
        return [item for item in self.items if item.item_type == "base"]

    def to_dict(self, admin_view: bool = False) -> dict:
        """Serialize quotation to dictionary.

        Args:
            admin_view: If True, include admin-only fields.

        Returns:
            Dictionary with quotation fields.
        """
        data: dict = {
            "id": self.id,
            "project_id": self.project_id,
            "project_name": self.project.name if self.project else None,
            "package_tier_id": self.package_tier_id,
            "package_tier_name": self.package_tier.name if self.package_tier else None,
            "status": self.status,
            "subtotal": str(self.subtotal),
            "discount_amount": str(self.discount_amount),
            "labour_total": str(self.labour_total),
            "installation_total": str(self.installation_total),
            "addons_total": str(self.addons_total),
            "grand_total": str(self.grand_total),
            "currency": self.currency,
            "finalised_at": self.finalised_at.isoformat() if self.finalised_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "items": [item.to_dict(admin_view=admin_view) for item in self.items],
            "has_pdf": bool(self.pdf_key),
        }
        if admin_view:
            data.update(
                {
                    "admin_notes": self.admin_notes,
                    "discount_reason": self.discount_reason,
                    "reviewed_by": self.reviewed_by,
                    "reviewed_by_name": self.reviewer.full_name if self.reviewer else None,
                    "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
                    "pdf_key": self.pdf_key,
                }
            )
        return data

    def __repr__(self) -> str:
        return f"<Quotation project_id={self.project_id} status={self.status}>"
