"""Room service for DOMIQ platform."""

from decimal import Decimal
from typing import List, Optional

import structlog

from app.exceptions import NotFoundError, ValidationError
from app.extensions import db
from app.models.project import ProjectStatus
from app.models.room import Room, RoomStatus, RoomType
from app.models.room_style_selection import DesignStyle
from app.repositories.project_repository import ProjectRepository
from app.repositories.room_repository import RoomRepository

logger = structlog.get_logger(__name__)

_project_repo = ProjectRepository()
_room_repo = RoomRepository()


class RoomService:
    """Service handling room business logic."""

    def _verify_project_ownership(
        self, project_id: str, user_id: str, is_admin: bool = False
    ):
        """Verify ownership of a project.

        Args:
            project_id: The project's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            The Project instance.

        Raises:
            NotFoundError: If project not found or not owned by user.
        """
        if is_admin:
            project = _project_repo.get_by_id(project_id)
        else:
            project = _project_repo.get_by_id_for_user(project_id, user_id)
        if not project:
            raise NotFoundError("Project not found.")
        return project

    def add_room(
        self,
        project_id: str,
        user_id: str,
        room_type: str,
        name: str,
        size_sqm: Optional[Decimal] = None,
        is_admin: bool = False,
    ) -> Room:
        """Add a room to a project.

        Args:
            project_id: The project's ID.
            user_id: The requesting user's ID.
            room_type: The room type string.
            name: The room name.
            size_sqm: Optional room size.
            is_admin: If True, skip ownership check.

        Returns:
            The created Room instance.

        Raises:
            ValidationError: If validation fails.
            NotFoundError: If project not found.
        """
        valid_types = [e.value for e in RoomType]
        if room_type not in valid_types:
            raise ValidationError(f"Invalid room_type. Must be one of: {valid_types}")

        if not name or not name.strip():
            raise ValidationError("Room name cannot be empty.")
        if len(name) > 100:
            raise ValidationError("Room name cannot exceed 100 characters.")

        if size_sqm is not None:
            if size_sqm <= 0:
                raise ValidationError("Room size must be positive.")
            if size_sqm > Decimal("9999.99"):
                raise ValidationError("Room size cannot exceed 9999.99 sqm.")

        project = self._verify_project_ownership(project_id, user_id, is_admin)

        allowed_statuses = [ProjectStatus.draft.value, ProjectStatus.in_progress.value]
        if project.status not in allowed_statuses:
            raise ValidationError(
                "Rooms can only be added to projects in Draft or In Progress status."
            )

        try:
            if project.status == ProjectStatus.draft.value:
                _project_repo.update_status(project, ProjectStatus.in_progress.value)
            room = _room_repo.create(project_id, room_type, name.strip(), size_sqm)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info(
            "Room added to project",
            room_id=room.id,
            project_id=project_id,
            user_id=user_id,
            room_type=room_type,
        )
        return room

    def get_room(self, room_id: str, user_id: str, is_admin: bool = False) -> Room:
        """Get a room with ownership chain verification.

        Args:
            room_id: The room's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            The Room instance.

        Raises:
            NotFoundError: If room not found or not accessible.
        """
        room = _room_repo.get_by_id(room_id)
        if not room:
            raise NotFoundError("Room not found.")

        if not is_admin:
            try:
                self._verify_project_ownership(room.project_id, user_id, is_admin=False)
            except NotFoundError:
                raise NotFoundError("Room not found.")

        return room

    def update_room(
        self,
        room_id: str,
        user_id: str,
        name: Optional[str] = None,
        size_sqm: Optional[Decimal] = None,
        is_admin: bool = False,
    ) -> Room:
        """Update room metadata.

        Args:
            room_id: The room's ID.
            user_id: The requesting user's ID.
            name: Optional new name.
            size_sqm: Optional new size.
            is_admin: If True, skip ownership check.

        Returns:
            The updated Room instance.

        Raises:
            ValidationError: If validation fails.
            NotFoundError: If room not found.
        """
        room = self.get_room(room_id, user_id, is_admin)
        update_dict = {}

        if name is not None:
            if not name.strip():
                raise ValidationError("Room name cannot be empty.")
            if len(name) > 100:
                raise ValidationError("Room name cannot exceed 100 characters.")
            update_dict["name"] = name.strip()

        if size_sqm is not None:
            if size_sqm <= 0:
                raise ValidationError("Room size must be positive.")
            if size_sqm > Decimal("9999.99"):
                raise ValidationError("Room size cannot exceed 9999.99 sqm.")
            update_dict["size_sqm"] = size_sqm

        if not update_dict:
            raise ValidationError("No valid fields provided for update.")

        try:
            room = _room_repo.update(room, **update_dict)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info("Room updated", room_id=room_id, project_id=room.project_id, user_id=user_id)
        return room

    def delete_room(self, room_id: str, user_id: str, is_admin: bool = False) -> None:
        """Delete a room.

        Args:
            room_id: The room's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Raises:
            ValidationError: If the project status prevents deletion.
            NotFoundError: If room not found.
        """
        room = self.get_room(room_id, user_id, is_admin)
        project = _project_repo.get_by_id(room.project_id)
        if project:
            blocked = [
                ProjectStatus.pending_review.value,
                ProjectStatus.under_review.value,
                ProjectStatus.finalised.value,
                ProjectStatus.closed.value,
            ]
            if project.status in blocked:
                raise ValidationError(
                    "Rooms cannot be deleted from projects that are under review, finalised, or closed."
                )

        try:
            _room_repo.delete(room)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info("Room deleted", room_id=room_id, user_id=user_id)

    def set_style_selections(
        self,
        room_id: str,
        user_id: str,
        styles: List[str],
        is_admin: bool = False,
    ) -> Room:
        """Set style selections for a room, replacing existing ones.

        Args:
            room_id: The room's ID.
            user_id: The requesting user's ID.
            styles: List of design style strings to set.
            is_admin: If True, skip ownership check.

        Returns:
            The updated Room instance.

        Raises:
            ValidationError: If validation fails.
            NotFoundError: If room not found.
        """
        if not styles:
            raise ValidationError("At least one design style must be provided.")
        if len(styles) != len(set(styles)):
            raise ValidationError("Duplicate styles provided.")
        valid_styles = [e.value for e in DesignStyle]
        invalid = [s for s in styles if s not in valid_styles]
        if invalid:
            raise ValidationError(
                f"Invalid styles: {invalid}. Must be one of: {valid_styles}"
            )
        if len(styles) > 4:
            raise ValidationError("Cannot select more than 4 styles.")

        room = self.get_room(room_id, user_id, is_admin)
        project = _project_repo.get_by_id(room.project_id)
        if project:
            blocked = [
                ProjectStatus.pending_review.value,
                ProjectStatus.under_review.value,
                ProjectStatus.finalised.value,
                ProjectStatus.closed.value,
            ]
            if project.status in blocked:
                raise ValidationError(
                    "Style selection is not allowed for projects that are under review, finalised, or closed."
                )

        try:
            _room_repo.clear_style_selections(room_id)
            for style in styles:
                _room_repo.add_style_selection(room_id, style)
            if room.status == RoomStatus.draft.value:
                _room_repo.update_status(room, RoomStatus.configured.value)
            db.session.flush()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        db.session.refresh(room)
        logger.info(
            "Style selections updated",
            room_id=room_id,
            user_id=user_id,
            styles=styles,
        )
        return room

    def list_rooms_for_project(
        self, project_id: str, user_id: str, is_admin: bool = False
    ) -> List[Room]:
        """List all rooms for a project.

        Args:
            project_id: The project's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            List of Room instances.

        Raises:
            NotFoundError: If project not found.
        """
        self._verify_project_ownership(project_id, user_id, is_admin)
        return _room_repo.list_for_project(project_id)
