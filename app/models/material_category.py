"""MaterialCategory model for DOMIQ platform."""

import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text

from app.extensions import db


class MaterialCategory(db.Model):
    """SQLAlchemy model for material categories with hierarchical structure."""

    __tablename__ = "material_categories"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: str = db.Column(String(100), nullable=False)
    description: Optional[str] = db.Column(Text, nullable=True)
    parent_id: Optional[str] = db.Column(
        String(36), ForeignKey("material_categories.id", ondelete="SET NULL"), nullable=True
    )
    sort_order: int = db.Column(Integer, nullable=False, default=0)
    is_active: bool = db.Column(Boolean, nullable=False, default=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    parent = db.relationship(
        "MaterialCategory",
        remote_side="MaterialCategory.id",
        back_populates="children",
        lazy="joined",
    )
    children = db.relationship(
        "MaterialCategory",
        back_populates="parent",
        cascade="all, delete-orphan",
        lazy="joined",
        foreign_keys="MaterialCategory.parent_id",
    )
    materials = db.relationship("Material", back_populates="category", lazy="dynamic")

    __table_args__ = (
        Index("ix_material_categories_parent_id", "parent_id"),
        Index("ix_material_categories_is_active", "is_active"),
    )

    def is_parent_category(self) -> bool:
        """Check if this is a top-level category.

        Returns:
            True if parent_id is None.
        """
        return self.parent_id is None

    def is_child_category(self) -> bool:
        """Check if this is a child category.

        Returns:
            True if parent_id is set.
        """
        return self.parent_id is not None

    def active_materials_count(self) -> int:
        """Count active materials in this category.

        Returns:
            Count of active materials.
        """
        return self.materials.filter_by(is_active=True).count()

    def to_dict(self, include_children: bool = True, include_material_count: bool = True) -> dict:
        """Serialize category to dictionary.

        Args:
            include_children: If True, include child categories.
            include_material_count: If True, include count of active materials.

        Returns:
            Dictionary with category fields.
        """
        data: dict = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "parent_id": self.parent_id,
            "sort_order": self.sort_order,
            "is_active": self.is_active,
        }
        if include_material_count:
            data["active_materials_count"] = self.active_materials_count()
        if include_children:
            data["children"] = [
                child.to_dict(include_children=False, include_material_count=include_material_count)
                for child in sorted(self.children, key=lambda c: c.sort_order)
            ]
        return data

    def __repr__(self) -> str:
        return f"<MaterialCategory {self.name}>"
