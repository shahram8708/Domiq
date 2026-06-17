"""Unit tests for AuthService."""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime


class TestAuthService:
    """Tests for AuthService."""

    def test_register_privacy_policy_not_accepted(self, app):
        """Register raises ValidationError when privacy policy not accepted."""
        from app.exceptions import ValidationError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo:
                mock_repo.email_exists.return_value = False
                service = AuthService()
                with pytest.raises(ValidationError, match="privacy policy"):
                    service.register("test@example.com", "Pass@1234", "Test User", privacy_policy_accepted=False)

    def test_register_weak_password(self, app):
        """Register raises ValidationError for weak password."""
        from app.exceptions import ValidationError
        from app.services.auth_service import AuthService

        with app.app_context():
            service = AuthService()
            with pytest.raises(ValidationError):
                service.register("test@example.com", "weak", "Test User", privacy_policy_accepted=True)

    def test_register_duplicate_email(self, app):
        """Register raises ConflictError for duplicate email."""
        from app.exceptions import ConflictError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo:
                mock_repo.email_exists.return_value = True
                service = AuthService()
                with pytest.raises(ConflictError):
                    service.register("existing@example.com", "Pass@1234A", "Test", privacy_policy_accepted=True)

    def test_login_wrong_password(self, app):
        """Login raises AuthenticationError for wrong password."""
        from app.exceptions import AuthenticationError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo, \
                 patch("app.services.auth_service.redis_client") as mock_redis:
                mock_user = MagicMock()
                mock_user.is_active = True
                mock_user.check_password.return_value = False
                mock_repo.get_by_email.return_value = mock_user
                mock_redis.get.return_value = None
                mock_redis.incr.return_value = 1

                service = AuthService()
                with pytest.raises(AuthenticationError):
                    service.login("test@example.com", "wrongpass")

    def test_login_nonexistent_email(self, app):
        """Login raises AuthenticationError for nonexistent email."""
        from app.exceptions import AuthenticationError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo:
                mock_repo.get_by_email.return_value = None
                service = AuthService()
                with pytest.raises(AuthenticationError):
                    service.login("nobody@example.com", "Pass@1234")

    def test_login_inactive_account(self, app):
        """Login raises AuthenticationError for inactive account."""
        from app.exceptions import AuthenticationError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo, \
                 patch("app.services.auth_service.redis_client") as mock_redis:
                mock_user = MagicMock()
                mock_user.is_active = False
                mock_repo.get_by_email.return_value = mock_user
                mock_redis.get.return_value = None

                service = AuthService()
                with pytest.raises(AuthenticationError, match="deactivated"):
                    service.login("test@example.com", "Pass@1234")

    def test_login_locked_account(self, app):
        """Login raises AccountLockedError for locked account."""
        from app.exceptions import AccountLockedError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo, \
                 patch("app.services.auth_service.redis_client") as mock_redis:
                mock_user = MagicMock()
                mock_repo.get_by_email.return_value = mock_user
                mock_redis.get.return_value = "1"

                service = AuthService()
                with pytest.raises(AccountLockedError):
                    service.login("test@example.com", "Pass@1234")

    def test_verify_email_expired_token(self, app):
        """verify_email raises TokenExpiredError when Redis key missing."""
        from app.exceptions import TokenExpiredError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo, \
                 patch("app.services.auth_service.redis_client") as mock_redis:
                mock_user = MagicMock()
                mock_user.email_verified = False
                mock_repo.get_by_id_any_status.return_value = mock_user
                mock_redis.get.return_value = None

                service = AuthService()
                with pytest.raises(TokenExpiredError):
                    service.verify_email("some-token", "user-id-123")

    def test_forgot_password_always_returns_none(self, app):
        """initiate_password_reset never raises for nonexistent email."""
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo:
                mock_repo.get_by_email.return_value = None
                service = AuthService()
                result = service.initiate_password_reset("nobody@example.com")
                assert result is None

    def test_refresh_tokens_revoked(self, app):
        """refresh_tokens raises TokenExpiredError for revoked token."""
        from app.exceptions import TokenExpiredError
        from app.services.auth_service import AuthService

        with app.app_context():
            with patch("app.services.auth_service._user_repo") as mock_repo:
                mock_token = MagicMock()
                mock_token.is_valid = False
                mock_repo.get_refresh_token_by_hash.return_value = mock_token

                service = AuthService()
                with pytest.raises(TokenExpiredError):
                    service.refresh_tokens("some-raw-token")
