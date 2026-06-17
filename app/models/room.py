"""Room model for DOMIQ platform."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String

from app.extensions import db


class RoomType(enum.Enum):
    """Room type enumeration."""

    kitchen = "kitchen"
    bedroom = "bedroom"
    living_room = "living_room"
    wardrobe = "wardrobe"
    vanity = "vanity"


class RoomStatus(enum.Enum):
    """Room status enumeration."""

    draft = "draft"
    configured = "configured"
    ai_generated = "ai_generated"


class Room(db.Model):
    """SQLAlchemy model representing a room in a renovation project."""

    __tablename__ = "rooms"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: str = db.Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    room_type: str = db.Column(String(30), nullable=False)
    name: str = db.Column(String(100), nullable=False)
    size_sqm: Optional[Decimal] = db.Column(Numeric(6, 2), nullable=True)
    status: str = db.Column(String(30), nullable=False, default=RoomStatus.draft.value)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at: datetime = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    project = db.relationship("Project", back_populates="rooms", lazy="joined")
    style_selections = db.relationship(
        "RoomStyleSelection",
        back_populates="room",
        cascade="all, delete-orphan",
        lazy="joined",
    )
    uploads = db.relationship("Upload", back_populates="room", lazy="dynamic")
    ai_outputs = db.relationship("AIOutput", back_populates="room", lazy="dynamic")
    quotation_items = db.relationship("QuotationItem", back_populates="room", lazy="dynamic")

    __table_args__ = (Index("ix_rooms_project_id", "project_id"),)

    def get_styles(self) -> List[str]:
        """Get list of style string values selected for this room.

        Returns:
            List of style value strings.
        """
        return [sel.style for sel in self.style_selections]

    def is_configured(self) -> bool:
        """Check if the room has been configured with styles.

        Returns:
            True if the room status is not draft, False otherwise.
        """
        return self.status != RoomStatus.draft.value

    def to_dict(self, include_styles: bool = True) -> dict:
        """Serialize room to a dictionary.

        Args:
            include_styles: If True, include style selections in the output.

        Returns:
            Dictionary with room fields.
        """
        data: dict = {
            "id": self.id,
            "project_id": self.project_id,
            "room_type": self.room_type,
            "name": self.name,
            "size_sqm": str(self.size_sqm) if self.size_sqm is not None else None,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_styles:
            data["styles"] = self.get_styles()
        return data

    def __repr__(self) -> str:
        return f"<Room {self.name} type={self.room_type}>"
