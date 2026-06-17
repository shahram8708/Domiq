"""Project repository for DOMIQ platform."""

from datetime import date, datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.project import Project, ProjectStatus


class ProjectRepository:
    """Repository for Project database operations."""

    def create(
        self,
        user_id: str,
        name: str,
        property_type: str,
        estimated_start: Optional[date],
        notes: Optional[str],
    ) -> Project:
        """Create and flush a new project.

        Args:
            user_id: The owning user's ID.
            name: Project name.
            property_type: Property type string.
            estimated_start: Optional start date.
            notes: Optional notes.

        Returns:
            The created Project instance.
        """
        project = Project(
            user_id=user_id,
            name=name,
            property_type=property_type,
            estimated_start=estimated_start,
            notes=notes,
            status=ProjectStatus.draft.value,
        )
        db.session.add(project)
        db.session.flush()
        return project

    def get_by_id(self, project_id: str) -> Optional[Project]:
        """Get a non-deleted project by ID.

        Args:
            project_id: The project's unique identifier.

        Returns:
            The Project instance or None.
        """
        return Project.query.filter_by(id=project_id).filter(Project.deleted_at.is_(None)).first()

    def get_by_id_for_user(self, project_id: str, user_id: str) -> Optional[Project]:
        """Get a non-deleted project by ID for a specific user.

        Args:
            project_id: The project's ID.
            user_id: The owning user's ID.

        Returns:
            The Project instance or None.
        """
        return (
            Project.query.filter_by(id=project_id, user_id=user_id)
            .filter(Project.deleted_at.is_(None))
            .first()
        )

    def get_by_id_including_deleted(self, project_id: str) -> Optional[Project]:
        """Get a project by ID including soft-deleted records.

        Args:
            project_id: The project's ID.

        Returns:
            The Project instance or None.
        """
        return Project.query.filter_by(id=project_id).first()

    def list_for_user(
        self,
        user_id: str,
        status: Optional[str],
        page: int,
        per_page: int,
    ) -> Tuple[List[Project], int]:
        """List non-deleted projects for a user with optional status filter.

        Args:
            user_id: The user's ID.
            status: Optional status filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (projects list, total count).
        """
        query = Project.query.filter_by(user_id=user_id).filter(Project.deleted_at.is_(None))
        if status:
            query = query.filter_by(status=status)
        query = query.order_by(Project.created_at.desc())
        total = query.count()
        projects = query.offset((page - 1) * per_page).limit(per_page).all()
        return projects, total

    def list_all(
        self,
        status: Optional[str],
        user_id: Optional[str],
        property_type: Optional[str],
        page: int,
        per_page: int,
    ) -> Tuple[List[Project], int]:
        """List all non-deleted projects (admin-level) with optional filters.

        Args:
            status: Optional status filter.
            user_id: Optional user ID filter.
            property_type: Optional property type filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (projects list, total count).
        """
        query = Project.query.filter(Project.deleted_at.is_(None))
        if status:
            query = query.filter_by(status=status)
        if user_id:
            query = query.filter_by(user_id=user_id)
        if property_type:
            query = query.filter_by(property_type=property_type)
        query = query.order_by(Project.created_at.desc())
        total = query.count()
        projects = query.offset((page - 1) * per_page).limit(per_page).all()
        return projects, total

    def update(self, project: Project, **kwargs) -> Project:
        """Update project attributes.

        Args:
            project: The Project instance to update.
            **kwargs: Attribute key-value pairs to update.

        Returns:
            The updated Project instance.
        """
        for key, value in kwargs.items():
            setattr(project, key, value)
        project.updated_at = datetime.utcnow()
        db.session.flush()
        return project

    def soft_delete(self, project: Project) -> Project:
        """Soft-delete a project by setting deleted_at.

        Args:
            project: The Project instance to soft-delete.

        Returns:
            The updated Project instance.
        """
        project.deleted_at = datetime.utcnow()
        project.updated_at = datetime.utcnow()
        db.session.flush()
        return project

    def update_status(self, project: Project, new_status: str) -> Project:
        """Update the project status.

        Args:
            project: The Project instance.
            new_status: The new status string.

        Returns:
            The updated Project instance.
        """
        project.status = new_status
        project.updated_at = datetime.utcnow()
        db.session.flush()
        return project

    def exists_for_user(self, project_id: str, user_id: str) -> bool:
        """Check if a non-deleted project exists for a user.

        Args:
            project_id: The project ID.
            user_id: The user ID.

        Returns:
            True if the project exists and belongs to the user.
        """
        return (
            Project.query.filter_by(id=project_id, user_id=user_id)
            .filter(Project.deleted_at.is_(None))
            .count()
            > 0
        )

    def count_active_for_user(self, user_id: str) -> int:
        """Count non-deleted projects for a user.

        Args:
            user_id: The user's ID.

        Returns:
            Count of active projects.
        """
        return (
            Project.query.filter_by(user_id=user_id).filter(Project.deleted_at.is_(None)).count()
        )
