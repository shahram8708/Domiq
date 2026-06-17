"""Material model for DOMIQ platform."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.sqlite import JSON

from app.extensions import db


class Material(db.Model):
    """SQLAlchemy model representing a renovation material in the catalogue."""

    __tablename__ = "materials"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    category_id: str = db.Column(
        String(36), ForeignKey("material_categories.id", ondelete="RESTRICT"), nullable=False
    )
    name: str = db.Column(String(200), nullable=False)
    code: str = db.Column(String(50), unique=True, nullable=False)
    description: Optional[str] = db.Column(Text, nullable=True)
    unit: str = db.Column(String(20), nullable=False)
    attributes: dict = db.Column(JSON, nullable=False, default=dict)
    is_active: bool = db.Column(Boolean, nullable=False, default=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at: datetime = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    category = db.relationship("MaterialCategory", back_populates="materials", lazy="joined")
    pricing_rules = db.relationship("PricingRule", back_populates="material", lazy="dynamic")
    quotation_items = db.relationship("QuotationItem", back_populates="material", lazy="dynamic")

    __table_args__ = (
        UniqueConstraint("code", name="uq_materials_code"),
        Index("ix_materials_category_id", "category_id"),
        Index("ix_materials_is_active", "is_active"),
    )

    def to_dict(self) -> dict:
        """Serialize material to dictionary.

        Returns:
            Dictionary with material fields including category name.
        """
        return {
            "id": self.id,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else None,
            "name": self.name,
            "code": self.code,
            "description": self.description,
            "unit": self.unit,
            "attributes": self.attributes or {},
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<Material {self.code} - {self.name}>"
