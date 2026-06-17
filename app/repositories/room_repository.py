"""Room repository for DOMIQ platform."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy.exc import IntegrityError

from app.exceptions import ConflictError
from app.extensions import db
from app.models.room import Room, RoomStatus
from app.models.room_style_selection import RoomStyleSelection


class RoomRepository:
    """Repository for Room and RoomStyleSelection database operations."""

    def create(
        self,
        project_id: str,
        room_type: str,
        name: str,
        size_sqm: Optional[Decimal],
    ) -> Room:
        """Create and flush a new room.

        Args:
            project_id: The owning project's ID.
            room_type: The room type string.
            name: The room name.
            size_sqm: Optional room size in square metres.

        Returns:
            The created Room instance.
        """
        room = Room(
            project_id=project_id,
            room_type=room_type,
            name=name,
            size_sqm=size_sqm,
            status=RoomStatus.draft.value,
        )
        db.session.add(room)
        db.session.flush()
        return room

    def get_by_id(self, room_id: str) -> Optional[Room]:
        """Get a room by ID with eagerly loaded style selections.

        Args:
            room_id: The room's unique identifier.

        Returns:
            The Room instance or None.
        """
        return Room.query.filter_by(id=room_id).first()

    def get_by_id_for_project(self, room_id: str, project_id: str) -> Optional[Room]:
        """Get a room by ID and project ID.

        Args:
            room_id: The room's ID.
            project_id: The project's ID.

        Returns:
            The Room instance or None.
        """
        return Room.query.filter_by(id=room_id, project_id=project_id).first()

    def list_for_project(self, project_id: str) -> List[Room]:
        """List all rooms for a project ordered by creation time.

        Args:
            project_id: The project's ID.

        Returns:
            List of Room instances.
        """
        return Room.query.filter_by(project_id=project_id).order_by(Room.created_at.asc()).all()

    def update(self, room: Room, **kwargs) -> Room:
        """Update room attributes.

        Args:
            room: The Room instance to update.
            **kwargs: Attribute key-value pairs to update.

        Returns:
            The updated Room instance.
        """
        for key, value in kwargs.items():
            setattr(room, key, value)
        room.updated_at = datetime.utcnow()
        db.session.flush()
        return room

    def delete(self, room: Room) -> None:
        """Hard-delete a room.

        Args:
            room: The Room instance to delete.
        """
        db.session.delete(room)
        db.session.flush()

    def update_status(self, room: Room, new_status: str) -> Room:
        """Update the room status.

        Args:
            room: The Room instance.
            new_status: The new status string.

        Returns:
            The updated Room instance.
        """
        room.status = new_status
        room.updated_at = datetime.utcnow()
        db.session.flush()
        return room

    def clear_style_selections(self, room_id: str) -> int:
        """Delete all style selections for a room.

        Args:
            room_id: The room's ID.

        Returns:
            Count of deleted style selections.
        """
        count = RoomStyleSelection.query.filter_by(room_id=room_id).delete()
        db.session.flush()
        return count

    def add_style_selection(self, room_id: str, style: str) -> RoomStyleSelection:
        """Add a style selection to a room.

        Args:
            room_id: The room's ID.
            style: The design style string.

        Returns:
            The created RoomStyleSelection instance.

        Raises:
            ConflictError: If the style is already selected for this room.
        """
        selection = RoomStyleSelection(room_id=room_id, style=style)
        db.session.add(selection)
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            raise ConflictError(f"Style '{style}' is already selected for this room.")
        return selection

    def get_style_selections(self, room_id: str) -> List[RoomStyleSelection]:
        """Get all style selections for a room.

        Args:
            room_id: The room's ID.

        Returns:
            List of RoomStyleSelection instances ordered by creation time.
        """
        return (
            RoomStyleSelection.query.filter_by(room_id=room_id)
            .order_by(RoomStyleSelection.created_at.asc())
            .all()
        )

    def count_configured_rooms(self, project_id: str) -> int:
        """Count configured rooms for a project.

        Args:
            project_id: The project's ID.

        Returns:
            Count of rooms with status not equal to draft.
        """
        return Room.query.filter(
            Room.project_id == project_id,
            Room.status != RoomStatus.draft.value,
        ).count()

    def all_rooms_configured(self, project_id: str) -> bool:
        """Check if all rooms in a project are configured.

        Args:
            project_id: The project's ID.

        Returns:
            True if the project has at least one room and all rooms are configured.
        """
        total = Room.query.filter_by(project_id=project_id).count()
        if total == 0:
            return False
        configured = self.count_configured_rooms(project_id)
        return configured == total
