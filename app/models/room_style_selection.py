"""RoomStyleSelection model for DOMIQ platform."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint

from app.extensions import db


class DesignStyle(enum.Enum):
    """Design style enumeration."""

    modern = "modern"
    minimalist = "minimalist"
    luxury = "luxury"
    scandinavian = "scandinavian"


class RoomStyleSelection(db.Model):
    """SQLAlchemy model representing a design style selection for a room."""

    __tablename__ = "room_style_selections"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    room_id: str = db.Column(
        String(36), ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False
    )
    style: str = db.Column(String(30), nullable=False)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    room = db.relationship("Room", back_populates="style_selections")

    __table_args__ = (
        Index("ix_room_style_selections_room_id", "room_id"),
        UniqueConstraint("room_id", "style", name="uq_room_style_selections_room_style"),
    )

    def __repr__(self) -> str:
        return f"<RoomStyleSelection room_id={self.room_id} style={self.style}>"
