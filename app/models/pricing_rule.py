"""PricingRule model for DOMIQ platform."""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import CHAR, Date, DateTime, ForeignKey, Index, Numeric, String

from app.extensions import db


class CostType(enum.Enum):
    """Cost type enumeration."""

    base = "base"
    labour = "labour"
    installation = "installation"
    addon = "addon"


class PricingRule(db.Model):
    """SQLAlchemy model representing a pricing rule for a package tier."""

    __tablename__ = "pricing_rules"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    package_tier_id: str = db.Column(
        String(36), ForeignKey("package_tiers.id", ondelete="RESTRICT"), nullable=False
    )
    room_type: Optional[str] = db.Column(String(30), nullable=True)
    material_id: Optional[str] = db.Column(
        String(36), ForeignKey("materials.id", ondelete="SET NULL"), nullable=True
    )
    cost_type: str = db.Column(String(30), nullable=False)
    unit_price: Decimal = db.Column(Numeric(12, 2), nullable=False)
    currency: str = db.Column(CHAR(3), nullable=False, default="SGD")
    effective_from: date = db.Column(Date, nullable=False)
    effective_until: Optional[date] = db.Column(Date, nullable=True)
    created_by: Optional[str] = db.Column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: datetime = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    package_tier = db.relationship("PackageTier", back_populates="pricing_rules", lazy="joined")
    material = db.relationship("Material", back_populates="pricing_rules", lazy="joined")
    created_by_user = db.relationship("User", lazy="joined", foreign_keys=[created_by])

    __table_args__ = (
        Index("ix_pricing_rules_engine_query", "package_tier_id", "room_type", "cost_type", "effective_from"),
        Index("ix_pricing_rules_effective_from", "effective_from"),
        Index("ix_pricing_rules_effective_until", "effective_until"),
        Index("ix_pricing_rules_package_tier_id", "package_tier_id"),
    )

    def is_active_on(self, check_date: date) -> bool:
        """Check if this rule is active on a given date.

        Args:
            check_date: The date to check against.

        Returns:
            True if the rule is active on the given date.
        """
        if self.effective_from > check_date:
            return False
        if self.effective_until is not None and self.effective_until < check_date:
            return False
        return True

    def to_dict(self) -> dict:
        """Serialize pricing rule to dictionary.

        Returns:
            Dictionary with pricing rule fields.
        """
        return {
            "id": self.id,
            "package_tier_id": self.package_tier_id,
            "package_tier_name": self.package_tier.name if self.package_tier else None,
            "room_type": self.room_type,
            "material_id": self.material_id,
            "material_name": self.material.name if self.material else None,
            "cost_type": self.cost_type,
            "unit_price": str(self.unit_price),
            "currency": self.currency,
            "effective_from": self.effective_from.isoformat() if self.effective_from else None,
            "effective_until": self.effective_until.isoformat() if self.effective_until else None,
            "created_by": self.created_by,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<PricingRule tier={self.package_tier_id} room={self.room_type} cost={self.cost_type}>"
