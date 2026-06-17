"""PackageTier model for DOMIQ platform."""

import uuid
from typing import Optional

from sqlalchemy import Boolean, Integer, String, Text, UniqueConstraint

from app.extensions import db


class PackageTier(db.Model):
    """SQLAlchemy model representing a renovation package tier."""

    __tablename__ = "package_tiers"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: str = db.Column(String(50), unique=True, nullable=False)
    slug: str = db.Column(String(30), unique=True, nullable=False)
    description: Optional[str] = db.Column(Text, nullable=True)
    sort_order: int = db.Column(Integer, nullable=False, default=0)
    is_active: bool = db.Column(Boolean, nullable=False, default=True)

    pricing_rules = db.relationship("PricingRule", back_populates="package_tier", lazy="dynamic")
    quotations = db.relationship("Quotation", back_populates="package_tier", lazy="dynamic")

    __table_args__ = (
        UniqueConstraint("name", name="uq_package_tiers_name"),
        UniqueConstraint("slug", name="uq_package_tiers_slug"),
    )

    def to_dict(self) -> dict:
        """Serialize package tier to dictionary.

        Returns:
            Dictionary with package tier fields.
        """
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "description": self.description,
            "sort_order": self.sort_order,
            "is_active": self.is_active,
        }

    def __repr__(self) -> str:
        return f"<PackageTier {self.name}>"
