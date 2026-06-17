"""Unit tests for ProjectService."""

import pytest
from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, patch


class TestProjectService:
    """Tests for ProjectService."""

    def test_create_project_invalid_property_type(self, app):
        """create_project raises ValidationError for invalid property type."""
        from app.exceptions import ValidationError
        from app.services.project_service import ProjectService

        with app.app_context():
            service = ProjectService()
            with pytest.raises(ValidationError, match="property_type"):
                service.create_project("user-1", "My Project", "mansion")

    def test_create_project_empty_name(self, app):
        """create_project raises ValidationError for empty name."""
        from app.exceptions import ValidationError
        from app.services.project_service import ProjectService

        with app.app_context():
            service = ProjectService()
            with pytest.raises(ValidationError, match="name"):
                service.create_project("user-1", "   ", "hdb")

    def test_create_project_email_not_verified(self, app):
        """create_project raises EmailNotVerifiedError when email not verified."""
        from app.exceptions import EmailNotVerifiedError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._user_repo") as mock_repo:
                mock_user = MagicMock()
                mock_user.email_verified = False
                mock_repo.get_by_id.return_value = mock_user

                service = ProjectService()
                with pytest.raises(EmailNotVerifiedError):
                    service.create_project("user-1", "My Project", "hdb")

    def test_create_project_past_start_date(self, app):
        """create_project raises ValidationError for past estimated_start."""
        from app.exceptions import ValidationError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._user_repo") as mock_repo:
                mock_user = MagicMock()
                mock_user.email_verified = True
                mock_repo.get_by_id.return_value = mock_user

                service = ProjectService()
                past_date = date.today() - timedelta(days=1)
                with pytest.raises(ValidationError, match="past"):
                    service.create_project("user-1", "My Project", "hdb", estimated_start=past_date)

    def test_get_project_not_found(self, app):
        """get_project raises NotFoundError for non-existent project."""
        from app.exceptions import NotFoundError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._project_repo") as mock_repo:
                mock_repo.get_by_id_for_user.return_value = None
                service = ProjectService()
                with pytest.raises(NotFoundError):
                    service.get_project("user-1", "nonexistent-id")

    def test_get_project_wrong_user(self, app):
        """get_project raises NotFoundError for wrong user (prevents enumeration)."""
        from app.exceptions import NotFoundError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._project_repo") as mock_repo:
                mock_repo.get_by_id_for_user.return_value = None
                service = ProjectService()
                with pytest.raises(NotFoundError):
                    service.get_project("wrong-user", "project-id")

    def test_get_project_admin_bypass(self, app):
        """Admin can get any project regardless of ownership."""
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._project_repo") as mock_repo:
                mock_project = MagicMock()
                mock_repo.get_by_id.return_value = mock_project
                service = ProjectService()
                result = service.get_project("admin-id", "project-id", is_admin=True)
                assert result == mock_project

    def test_delete_project_finalised_by_user(self, app):
        """Non-admin cannot delete finalised project."""
        from app.exceptions import ValidationError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._project_repo") as mock_repo:
                mock_project = MagicMock()
                mock_project.status = "finalised"
                mock_repo.get_by_id_for_user.return_value = mock_project
                service = ProjectService()
                with pytest.raises(ValidationError):
                    service.delete_project("user-1", "project-id", is_admin=False)

    def test_transition_status_invalid_skip(self, app):
        """Direct transition from draft to finalised raises ValidationError."""
        from app.exceptions import ValidationError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._project_repo") as mock_repo:
                mock_project = MagicMock()
                mock_project.status = "draft"
                mock_project.can_transition_to.return_value = False
                mock_repo.get_by_id_for_user.return_value = mock_project
                service = ProjectService()
                with pytest.raises(ValidationError):
                    service.transition_status("project-1", "finalised", "user-1")

    def test_update_project_no_fields(self, app):
        """update_project raises ValidationError when no fields provided."""
        from app.exceptions import ValidationError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._project_repo") as mock_repo:
                mock_project = MagicMock()
                mock_project.status = "draft"
                mock_repo.get_by_id_for_user.return_value = mock_project
                service = ProjectService()
                with pytest.raises(ValidationError, match="No valid fields"):
                    service.update_project("user-1", "project-1")

    def test_transition_status_closed_is_terminal(self, app):
        """No transitions allowed from closed status."""
        from app.exceptions import ValidationError
        from app.services.project_service import ProjectService

        with app.app_context():
            with patch("app.services.project_service._project_repo") as mock_repo:
                mock_project = MagicMock()
                mock_project.status = "closed"
                mock_project.can_transition_to.return_value = False
                mock_repo.get_by_id_for_user.return_value = mock_project
                service = ProjectService()
                with pytest.raises(ValidationError):
                    service.transition_status("project-1", "draft", "user-1")
