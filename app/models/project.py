"""Project model for DOMIQ platform."""

import enum
import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Index, String, Text

from app.extensions import db


class PropertyType(enum.Enum):
    """Property type enumeration."""

    hdb = "hdb"
    condo = "condo"
    landed = "landed"


class ProjectStatus(enum.Enum):
    """Project status enumeration."""

    draft = "draft"
    in_progress = "in_progress"
    pending_review = "pending_review"
    under_review = "under_review"
    finalised = "finalised"
    closed = "closed"


ALLOWED_TRANSITIONS: dict = {
    "draft": ["in_progress"],
    "in_progress": ["pending_review"],
    "pending_review": ["under_review"],
    "under_review": ["finalised"],
    "finalised": ["closed"],
    "closed": [],
}


class Project(db.Model):
    """SQLAlchemy model representing a renovation project."""

    __tablename__ = "projects"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: str = db.Column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    name: str = db.Column(String(200), nullable=False)
    property_type: str = db.Column(String(20), nullable=False)
    status: str = db.Column(String(30), nullable=False, default=ProjectStatus.draft.value)
    estimated_start: Optional[date] = db.Column(Date, nullable=True)
    notes: Optional[str] = db.Column(Text, nullable=True)
    deleted_at: Optional[datetime] = db.Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at: datetime = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    user = db.relationship("User", back_populates="projects", lazy="joined")
    rooms = db.relationship(
        "Room", back_populates="project", cascade="all, delete-orphan", lazy="dynamic"
    )
    quotations = db.relationship(
        "Quotation", back_populates="project", cascade="all, delete-orphan", lazy="dynamic"
    )

    __table_args__ = (
        Index("ix_projects_user_id", "user_id"),
        Index("ix_projects_status", "status"),
        Index("ix_projects_deleted_at", "deleted_at"),
    )

    def is_deleted(self) -> bool:
        """Check if the project has been soft-deleted.

        Returns:
            True if the project has been deleted, False otherwise.
        """
        return self.deleted_at is not None

    def can_transition_to(self, target_status: str) -> bool:
        """Check if a status transition is allowed.

        Args:
            target_status: The target status to transition to.

        Returns:
            True if the transition is allowed, False otherwise.
        """
        allowed = ALLOWED_TRANSITIONS.get(self.status, [])
        return target_status in allowed

    def room_count(self) -> int:
        """Count the active rooms in this project.

        Returns:
            The number of rooms in the project.
        """
        return self.rooms.count()

    def to_dict(self, include_rooms: bool = False) -> dict:
        """Serialize project to a safe dictionary representation.

        Args:
            include_rooms: If True, include room data in the output.

        Returns:
            Dictionary with project fields.
        """
        data: dict = {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "property_type": self.property_type,
            "status": self.status,
            "estimated_start": self.estimated_start.isoformat() if self.estimated_start else None,
            "notes": self.notes,
            "room_count": self.room_count(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_rooms:
            data["rooms"] = [room.to_dict() for room in self.rooms.all()]
        return data

    def __repr__(self) -> str:
        return f"<Project {self.name} status={self.status}>"
