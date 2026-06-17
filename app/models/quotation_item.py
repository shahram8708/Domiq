"""QuotationItem model for DOMIQ platform."""

import enum
import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy import ForeignKey, Index, Integer, Numeric, String, Text

from app.extensions import db


class ItemType(enum.Enum):
    """Quotation item type enumeration."""

    base = "base"
    material = "material"
    labour = "labour"
    installation = "installation"
    addon = "addon"


class QuotationItem(db.Model):
    """SQLAlchemy model representing a single line item in a quotation."""

    __tablename__ = "quotation_items"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    quotation_id: str = db.Column(
        String(36), ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False
    )
    room_id: Optional[str] = db.Column(
        String(36), ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True
    )
    material_id: Optional[str] = db.Column(
        String(36), ForeignKey("materials.id", ondelete="SET NULL"), nullable=True
    )
    item_type: str = db.Column(String(30), nullable=False)
    description: str = db.Column(Text, nullable=False)
    quantity: Decimal = db.Column(Numeric(10, 3), nullable=False, default=Decimal("1.000"))
    unit: Optional[str] = db.Column(String(20), nullable=True)
    unit_price: Decimal = db.Column(Numeric(12, 2), nullable=False)
    line_total: Decimal = db.Column(Numeric(12, 2), nullable=False)
    admin_override_price: Optional[Decimal] = db.Column(Numeric(12, 2), nullable=True)
    admin_override_reason: Optional[str] = db.Column(Text, nullable=True)
    sort_order: int = db.Column(Integer, nullable=False, default=0)

    quotation = db.relationship("Quotation", back_populates="items", lazy="joined")
    room = db.relationship("Room", back_populates="quotation_items", lazy="joined")
    material = db.relationship("Material", back_populates="quotation_items", lazy="joined")

    __table_args__ = (
        Index("ix_quotation_items_quotation_id", "quotation_id"),
        Index("ix_quotation_items_room_id", "room_id"),
    )

    @property
    def effective_price(self) -> Decimal:
        """Get the effective price (override if set, otherwise original).

        Returns:
            The effective unit price as a Decimal.
        """
        if self.admin_override_price is not None:
            return self.admin_override_price
        return self.unit_price

    @property
    def computed_line_total(self) -> Decimal:
        """Compute line total from quantity and effective price.

        Returns:
            The computed line total as a Decimal.
        """
        return self.quantity * self.effective_price

    @property
    def has_admin_override(self) -> bool:
        """Check if an admin has overridden the price for this item.

        Returns:
            True if admin_override_price is set.
        """
        return self.admin_override_price is not None

    def to_dict(self, admin_view: bool = False) -> dict:
        """Serialize quotation item to dictionary.

        Args:
            admin_view: If True, include admin-only fields.

        Returns:
            Dictionary with item fields.
        """
        data: dict = {
            "id": self.id,
            "quotation_id": self.quotation_id,
            "room_id": self.room_id,
            "room_name": self.room.name if self.room else None,
            "room_type": self.room.room_type if self.room else None,
            "material_id": self.material_id,
            "material_name": self.material.name if self.material else None,
            "item_type": self.item_type,
            "description": self.description,
            "quantity": str(self.quantity),
            "unit": self.unit,
            "unit_price": str(self.unit_price),
            "line_total": str(self.line_total),
            "sort_order": self.sort_order,
        }
        if admin_view:
            data.update(
                {
                    "admin_override_price": str(self.admin_override_price) if self.admin_override_price else None,
                    "admin_override_reason": self.admin_override_reason,
                    "has_admin_override": self.has_admin_override,
                    "original_unit_price": str(self.unit_price),
                }
            )
        return data

    def __repr__(self) -> str:
        return f"<QuotationItem type={self.item_type} total={self.line_total}>"
