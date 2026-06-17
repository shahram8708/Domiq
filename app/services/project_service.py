"""Project service for DOMIQ platform."""

from datetime import date, datetime
from typing import List, Optional, Tuple

import structlog
from flask import current_app

from app.exceptions import (
    EmailNotVerifiedError,
    NotFoundError,
    ValidationError,
)
from app.extensions import db
from app.models.project import ALLOWED_TRANSITIONS, Project, ProjectStatus, PropertyType
from app.repositories.project_repository import ProjectRepository
from app.repositories.room_repository import RoomRepository
from app.repositories.user_repository import UserRepository

logger = structlog.get_logger(__name__)

_project_repo = ProjectRepository()
_room_repo = RoomRepository()
_user_repo = UserRepository()


class ProjectService:
    """Service handling renovation project business logic."""

    def create_project(
        self,
        user_id: str,
        name: str,
        property_type: str,
        estimated_start: Optional[date] = None,
        notes: Optional[str] = None,
    ) -> Project:
        """Create a new renovation project.

        Args:
            user_id: The owning user's ID.
            name: Project name.
            property_type: Property type string.
            estimated_start: Optional start date.
            notes: Optional notes.

        Returns:
            The created Project instance.

        Raises:
            ValidationError: If validation fails.
            EmailNotVerifiedError: If user email is not verified.
            NotFoundError: If user not found.
        """
        valid_types = [e.value for e in PropertyType]
        if property_type not in valid_types:
            raise ValidationError(f"Invalid property_type. Must be one of: {valid_types}")

        if not name or not name.strip():
            raise ValidationError("Project name cannot be empty.")
        if len(name) > 200:
            raise ValidationError("Project name cannot exceed 200 characters.")

        if estimated_start and estimated_start < date.today():
            raise ValidationError("Estimated start date cannot be in the past.")

        user = _user_repo.get_by_id(user_id)
        if not user:
            raise NotFoundError("User not found.")
        if not user.email_verified:
            raise EmailNotVerifiedError(
                "Please verify your email address before creating a project."
            )

        try:
            project = _project_repo.create(
                user_id=user_id,
                name=name.strip(),
                property_type=property_type,
                estimated_start=estimated_start,
                notes=notes,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info("Project created", project_id=project.id, user_id=user_id, name=name)
        return project

    def get_project(
        self, user_id: str, project_id: str, is_admin: bool = False
    ) -> Project:
        """Get a project with ownership check.

        Args:
            user_id: The requesting user's ID.
            project_id: The project's ID.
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

    def list_projects(
        self,
        user_id: str,
        status: Optional[str] = None,
        page: int = 1,
        per_page: int = 20,
    ) -> Tuple[List[Project], int]:
        """List projects for a user with optional filters.

        Args:
            user_id: The user's ID.
            status: Optional status filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (projects list, total count).

        Raises:
            ValidationError: If status is invalid.
        """
        if status:
            valid_statuses = [e.value for e in ProjectStatus]
            if status not in valid_statuses:
                raise ValidationError(f"Invalid status. Must be one of: {valid_statuses}")
        per_page = min(per_page, 100)
        return _project_repo.list_for_user(user_id, status, page, per_page)

    def update_project(
        self,
        user_id: str,
        project_id: str,
        name: Optional[str] = None,
        property_type: Optional[str] = None,
        estimated_start: Optional[date] = None,
        notes: Optional[str] = None,
        is_admin: bool = False,
    ) -> Project:
        """Update a project's metadata.

        Args:
            user_id: The requesting user's ID.
            project_id: The project's ID.
            name: Optional new name.
            property_type: Optional new property type.
            estimated_start: Optional new start date.
            notes: Optional new notes.
            is_admin: If True, skip ownership check.

        Returns:
            The updated Project instance.

        Raises:
            ValidationError: If validation fails.
            NotFoundError: If project not found.
        """
        project = self.get_project(user_id, project_id, is_admin)

        if project.status in (ProjectStatus.finalised.value, ProjectStatus.closed.value):
            raise ValidationError("Finalised or closed projects cannot be modified.")

        update_dict = {}
        if name is not None:
            if not name.strip():
                raise ValidationError("Project name cannot be empty.")
            if len(name) > 200:
                raise ValidationError("Project name cannot exceed 200 characters.")
            update_dict["name"] = name.strip()

        if property_type is not None:
            valid_types = [e.value for e in PropertyType]
            if property_type not in valid_types:
                raise ValidationError(f"Invalid property_type. Must be one of: {valid_types}")
            update_dict["property_type"] = property_type

        if estimated_start is not None:
            if estimated_start < date.today():
                raise ValidationError("Estimated start date cannot be in the past.")
            update_dict["estimated_start"] = estimated_start

        if notes is not None:
            update_dict["notes"] = notes

        if not update_dict:
            raise ValidationError("No valid fields provided for update.")

        try:
            project = _project_repo.update(project, **update_dict)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info("Project updated", project_id=project_id, user_id=user_id)
        return project

    def delete_project(self, user_id: str, project_id: str, is_admin: bool = False) -> None:
        """Soft-delete a project.

        Args:
            user_id: The requesting user's ID.
            project_id: The project's ID.
            is_admin: If True, skip ownership check.

        Raises:
            ValidationError: If the project cannot be deleted.
            NotFoundError: If project not found.
        """
        project = self.get_project(user_id, project_id, is_admin)

        if not is_admin and project.status in (
            ProjectStatus.finalised.value,
            ProjectStatus.closed.value,
        ):
            raise ValidationError(
                "Finalised or closed projects cannot be deleted by users. Contact support."
            )

        try:
            _project_repo.soft_delete(project)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info("Project soft-deleted", project_id=project_id, user_id=user_id)

    def transition_status(
        self,
        project_id: str,
        target_status: str,
        user_id: str,
        is_admin: bool = False,
    ) -> Project:
        """Transition a project to a new status using the state machine.

        Args:
            project_id: The project's ID.
            target_status: The target status string.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            The updated Project instance.

        Raises:
            ValidationError: If the transition is not allowed.
            NotFoundError: If project not found.
        """
        project = self.get_project(user_id, project_id, is_admin)

        valid_statuses = [e.value for e in ProjectStatus]
        if target_status not in valid_statuses:
            raise ValidationError(f"Invalid status: {target_status}")

        if not project.can_transition_to(target_status):
            allowed = ALLOWED_TRANSITIONS.get(project.status, [])
            raise ValidationError(
                f"Cannot transition project from '{project.status}' to '{target_status}'. "
                f"Allowed transitions from '{project.status}': {allowed}"
            )

        if target_status == ProjectStatus.pending_review.value:
            if not _room_repo.all_rooms_configured(project_id):
                raise ValidationError(
                    "All rooms must be configured before submitting for review. "
                    "Ensure each room has at least one design style selected."
                )

        try:
            project = _project_repo.update_status(project, target_status)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info(
            "Project status transitioned",
            project_id=project_id,
            from_status=project.status,
            to_status=target_status,
        )
        return project

    def get_all_projects_admin(
        self,
        status: Optional[str] = None,
        user_id_filter: Optional[str] = None,
        property_type: Optional[str] = None,
        page: int = 1,
        per_page: int = 20,
    ) -> Tuple[List[Project], int]:
        """List all projects for admin use.

        Args:
            status: Optional status filter.
            user_id_filter: Optional user ID filter.
            property_type: Optional property type filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (projects list, total count).
        """
        per_page = min(per_page, 100)
        return _project_repo.list_all(status, user_id_filter, property_type, page, per_page)
