"""AIOutput model for DOMIQ platform."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.sqlite import JSON

from app.extensions import db


class AIStatus(enum.Enum):
    """AI generation status enumeration."""

    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class AIOutput(db.Model):
    """SQLAlchemy model representing an AI-generated image output."""

    __tablename__ = "ai_outputs"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    room_id: str = db.Column(
        String(36), ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False
    )
    prompt_text: str = db.Column(Text, nullable=False)
    prompt_metadata: Optional[dict] = db.Column(JSON, nullable=True)
    provider: str = db.Column(String(50), nullable=False)
    model_version: Optional[str] = db.Column(String(100), nullable=True)
    output_image_key: Optional[str] = db.Column(String(512), nullable=True)
    is_fallback: bool = db.Column(Boolean, nullable=False, default=False)
    is_flagged: bool = db.Column(Boolean, nullable=False, default=False)
    status: str = db.Column(String(20), nullable=False, default=AIStatus.pending.value)
    generation_cost: Optional[Decimal] = db.Column(Numeric(10, 6), nullable=True)
    error_message: Optional[str] = db.Column(Text, nullable=True)
    celery_task_id: Optional[str] = db.Column(String(64), nullable=True)
    style_set_hash: Optional[str] = db.Column(String(64), nullable=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at: datetime = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    room = db.relationship("Room", back_populates="ai_outputs", lazy="joined")

    __table_args__ = (
        Index("ix_ai_outputs_room_id", "room_id"),
        Index("ix_ai_outputs_status", "status"),
        Index("ix_ai_outputs_celery_task_id", "celery_task_id"),
    )

    @property
    def is_completed(self) -> bool:
        """Check if generation is completed.

        Returns:
            True if status is completed.
        """
        return self.status == AIStatus.completed.value

    @property
    def is_failed(self) -> bool:
        """Check if generation has failed.

        Returns:
            True if status is failed.
        """
        return self.status == AIStatus.failed.value

    @property
    def is_pending_or_processing(self) -> bool:
        """Check if generation is in progress.

        Returns:
            True if status is pending or processing.
        """
        return self.status in (AIStatus.pending.value, AIStatus.processing.value)

    def to_dict(self) -> dict:
        """Serialize AIOutput to a safe dictionary (excludes internal image key).

        Returns:
            Dictionary with public fields.
        """
        return {
            "id": self.id,
            "room_id": self.room_id,
            "provider": self.provider,
            "model_version": self.model_version,
            "is_fallback": self.is_fallback,
            "is_flagged": self.is_flagged,
            "status": self.status,
            "generation_cost": str(self.generation_cost) if self.generation_cost is not None else None,
            "error_message": self.error_message,
            "celery_task_id": self.celery_task_id,
            "style_set_hash": self.style_set_hash,
            "prompt_metadata": self.prompt_metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<AIOutput room_id={self.room_id} status={self.status}>"
