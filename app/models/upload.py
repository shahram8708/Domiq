"""Upload model for DOMIQ platform."""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, UniqueConstraint

from app.extensions import db


class UploadType(enum.Enum):
    """Upload type enumeration."""

    floor_plan = "floor_plan"
    room_image = "room_image"


class Upload(db.Model):
    """SQLAlchemy model representing a file upload."""

    __tablename__ = "uploads"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    room_id: str = db.Column(
        String(36), ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False
    )
    user_id: str = db.Column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    file_key: str = db.Column(String(512), unique=True, nullable=False)
    file_name: str = db.Column(String(255), nullable=False)
    file_size: int = db.Column(BigInteger, nullable=False)
    mime_type: str = db.Column(String(100), nullable=False)
    storage_bucket: str = db.Column(String(100), nullable=False)
    storage_path: str = db.Column(String(1024), nullable=False)
    upload_type: str = db.Column(String(30), nullable=False)
    confirmed_at: Optional[datetime] = db.Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    room = db.relationship("Room", back_populates="uploads", lazy="joined")
    user = db.relationship("User", lazy="joined")

    __table_args__ = (
        UniqueConstraint("file_key", name="uq_uploads_file_key"),
        Index("ix_uploads_room_id", "room_id"),
        Index("ix_uploads_user_id", "user_id"),
        Index("ix_uploads_confirmed_at", "confirmed_at"),
    )

    @property
    def is_confirmed(self) -> bool:
        """Check if the upload has been confirmed.

        Returns:
            True if the upload has been confirmed, False otherwise.
        """
        return self.confirmed_at is not None

    @property
    def is_pending(self) -> bool:
        """Check if the upload is pending confirmation.

        Returns:
            True if the upload is pending, False otherwise.
        """
        return self.confirmed_at is None

    def to_dict(self) -> dict:
        """Serialize upload to a safe dictionary (excludes internal paths).

        Returns:
            Dictionary with safe upload fields.
        """
        return {
            "id": self.id,
            "room_id": self.room_id,
            "user_id": self.user_id,
            "file_name": self.file_name,
            "file_size": self.file_size,
            "mime_type": self.mime_type,
            "upload_type": self.upload_type,
            "confirmed_at": self.confirmed_at.isoformat() if self.confirmed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<Upload {self.file_name} confirmed={self.is_confirmed}>"
