"""Authentication service for DOMIQ platform."""

import re
from datetime import datetime, timedelta
from typing import Optional

import bcrypt
import structlog
from flask import current_app

from app.exceptions import (
    AccountLockedError,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    TokenExpiredError,
    TokenInvalidError,
    ValidationError,
)
from app.extensions import db, redis_client
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.utils.crypto_utils import generate_secure_token, hash_token, verify_token_hash
from app.utils.jwt_utils import generate_access_token, generate_refresh_token_value

logger = structlog.get_logger(__name__)

_user_repo = UserRepository()


class AuthService:
    """Service handling all authentication and authorization operations."""

    def register(
        self,
        email: str,
        password: str,
        full_name: str,
        phone: Optional[str] = None,
        privacy_policy_accepted: bool = False,
    ) -> User:
        """Register a new user account.

        Args:
            email: The user's email address.
            password: The plaintext password.
            full_name: The user's full name.
            phone: Optional phone number.
            privacy_policy_accepted: Must be True to register.

        Returns:
            The created User instance.

        Raises:
            ValidationError: If validation fails.
            ConflictError: If email already exists.
        """
        if not privacy_policy_accepted:
            raise ValidationError("You must accept the privacy policy to register.")

        errors = []
        if len(password) < 8:
            errors.append("Password must be at least 8 characters.")
        if not re.search(r"[A-Z]", password):
            errors.append("Password must contain at least one uppercase letter.")
        if not re.search(r"\d", password):
            errors.append("Password must contain at least one digit.")
        if errors:
            raise ValidationError(" ".join(errors))

        email_pattern = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
        if not re.match(email_pattern, email):
            raise ValidationError("Invalid email format.")

        if _user_repo.email_exists(email):
            raise ConflictError("An account with this email address already exists.")

        rounds = int(current_app.config.get("BCRYPT_ROUNDS", 12))
        salt = bcrypt.gensalt(rounds=rounds)
        password_hash = bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

        try:
            user = _user_repo.create(
                email=email.lower().strip(),
                password_hash=password_hash,
                full_name=full_name,
                phone=phone,
                role=UserRole.user.value,
                privacy_policy_accepted_at=datetime.utcnow(),
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        verify_token = generate_secure_token(32)
        token_hash_val = hash_token(verify_token)
        ttl = int(current_app.config.get("EMAIL_VERIFY_TTL_SECONDS", 86400))
        redis_client.set(f"email_verify:{user.id}", token_hash_val, ex=ttl)

        try:
            from app.tasks.notification_tasks import send_verification_email
            send_verification_email.apply_async(args=[user.id, verify_token], queue="default")
        except Exception as exc:
            logger.warning("Failed to queue verification email", error=str(exc))

        logger.info("User registered", user_id=user.id, email=user.email)
        return user

    def login(
        self,
        email: str,
        password: str,
        device_info: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> dict:
        """Authenticate a user and issue tokens.

        Args:
            email: The user's email address.
            password: The plaintext password.
            device_info: Optional device information string.
            ip_address: Optional IP address string.

        Returns:
            Dict with access_token, refresh_token, and user data.

        Raises:
            AuthenticationError: If credentials are invalid.
            AccountLockedError: If account is locked.
        """
        user = _user_repo.get_by_email(email)
        if not user:
            raise AuthenticationError("Invalid email or password.")

        lockout_key = f"login_lockout:{email}"
        if redis_client.get(lockout_key):
            raise AccountLockedError(
                "Account temporarily locked due to too many failed login attempts. Try again in 15 minutes."
            )

        if not user.is_active:
            raise AuthenticationError("This account has been deactivated.")

        if not user.check_password(password):
            attempts_key = f"login_attempts:{email}"
            lockout_ttl = int(current_app.config.get("LOGIN_LOCKOUT_TTL_SECONDS", 900))
            count = redis_client.incr(attempts_key)
            redis_client.expire(attempts_key, lockout_ttl)
            max_attempts = int(current_app.config.get("LOGIN_MAX_ATTEMPTS", 10))
            if int(count) >= max_attempts:
                redis_client.set(lockout_key, "1", ex=lockout_ttl)
                try:
                    from app.tasks.notification_tasks import send_account_locked_email
                    send_account_locked_email.apply_async(args=[user.id], queue="default")
                except Exception:
                    pass
            raise AuthenticationError("Invalid email or password.")

        redis_client.delete(f"login_attempts:{email}")
        redis_client.delete(lockout_key)

        access_token = generate_access_token(user.id, user.role)
        raw_refresh = generate_refresh_token_value()
        token_hash_val = hash_token(raw_refresh)
        ttl_days = int(current_app.config.get("REFRESH_TOKEN_TTL_DAYS", 7))
        expires_at = datetime.utcnow() + timedelta(days=ttl_days)

        try:
            _user_repo.create_refresh_token(
                user_id=user.id,
                token_hash=token_hash_val,
                expires_at=expires_at,
                device_info=device_info,
                ip_address=ip_address,
            )
            user.last_login_at = datetime.utcnow()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        if user.is_admin():
            redis_client.set(f"admin:session:{user.id}", "1", ex=1800)
            try:
                from app.models.admin_log import AdminActionType
                from app.repositories.admin_repository import AdminRepository
                AdminRepository().create_log(
                    admin_id=user.id,
                    action_type=AdminActionType.ADMIN_SESSION_STARTED,
                    entity_type="user",
                    entity_id=user.id,
                    changes_snapshot=None,
                    ip_address=ip_address,
                )
            except Exception as exc:
                logger.warning("Failed to write admin session log", error=str(exc))

        logger.info("User logged in", user_id=user.id, ip_address=ip_address)
        ttl_seconds = ttl_days * 86400
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": int(current_app.config.get("ACCESS_TOKEN_TTL_MINUTES", 15)) * 60,
            "refresh_token": raw_refresh,
            "user": user.to_dict(),
        }

    def refresh_tokens(self, refresh_token_value: str) -> dict:
        """Rotate refresh tokens and issue new access token.

        Args:
            refresh_token_value: The raw refresh token value from the cookie.

        Returns:
            Dict with new access_token and refresh_token.

        Raises:
            TokenInvalidError: If token not found.
            TokenExpiredError: If token is expired or revoked.
        """
        token_hash_val = hash_token(refresh_token_value)
        refresh_token = _user_repo.get_refresh_token_by_hash(token_hash_val)
        if not refresh_token:
            raise TokenInvalidError("Refresh token not found.")
        if not refresh_token.is_valid:
            raise TokenExpiredError("Refresh token has expired or been revoked.")

        user = _user_repo.get_by_id(refresh_token.user_id)
        if not user or not user.is_active:
            raise AuthorizationError("Account is inactive.")

        new_access = generate_access_token(user.id, user.role)
        new_raw_refresh = generate_refresh_token_value()
        new_hash = hash_token(new_raw_refresh)
        ttl_days = int(current_app.config.get("REFRESH_TOKEN_TTL_DAYS", 7))
        expires_at = datetime.utcnow() + timedelta(days=ttl_days)

        try:
            _user_repo.revoke_refresh_token(refresh_token)
            _user_repo.create_refresh_token(
                user_id=user.id,
                token_hash=new_hash,
                expires_at=expires_at,
                device_info=refresh_token.device_info,
                ip_address=refresh_token.ip_address,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info("Refresh token rotated", user_id=user.id)
        return {
            "access_token": new_access,
            "token_type": "Bearer",
            "expires_in": int(current_app.config.get("ACCESS_TOKEN_TTL_MINUTES", 15)) * 60,
            "refresh_token": new_raw_refresh,
        }

    def revoke_token(self, refresh_token_value: str) -> None:
        """Revoke a refresh token.

        Args:
            refresh_token_value: The raw refresh token value.
        """
        token_hash_val = hash_token(refresh_token_value)
        refresh_token = _user_repo.get_refresh_token_by_hash(token_hash_val)
        if not refresh_token or refresh_token.is_revoked:
            return
        try:
            _user_repo.revoke_refresh_token(refresh_token)
            db.session.commit()
        except Exception:
            db.session.rollback()
        logger.info("Refresh token revoked", user_id=refresh_token.user_id)

    def verify_email(self, token: str, user_id: str) -> User:
        """Verify a user's email address.

        Args:
            token: The verification token from the email link.
            user_id: The user's ID.

        Returns:
            The updated User instance.

        Raises:
            NotFoundError: If user not found.
            TokenExpiredError: If token has expired.
            TokenInvalidError: If token is invalid.
        """
        user = _user_repo.get_by_id_any_status(user_id)
        if not user:
            raise NotFoundError("User not found.")
        if user.email_verified:
            return user

        stored_hash = redis_client.get(f"email_verify:{user_id}")
        if not stored_hash:
            raise TokenExpiredError("Email verification link has expired. Please request a new one.")

        if not verify_token_hash(token, stored_hash):
            raise TokenInvalidError("Invalid verification token.")

        try:
            user.email_verified = True
            user.updated_at = datetime.utcnow()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        redis_client.delete(f"email_verify:{user_id}")
        logger.info("Email verified", user_id=user_id)
        return user

    def initiate_password_reset(self, email: str) -> None:
        """Initiate a password reset flow.

        Args:
            email: The user's email address.
        """
        user = _user_repo.get_by_email(email)
        if not user or not user.is_active:
            return

        reset_token = generate_secure_token(32)
        token_hash_val = hash_token(reset_token)
        ttl = int(current_app.config.get("PASSWORD_RESET_TTL_SECONDS", 3600))
        redis_client.set(f"password_reset:{user.id}", token_hash_val, ex=ttl)

        try:
            from app.tasks.notification_tasks import send_password_reset_email
            send_password_reset_email.apply_async(args=[user.id, reset_token], queue="default")
        except Exception as exc:
            logger.warning("Failed to queue password reset email", error=str(exc))

        logger.info("Password reset initiated", user_id=user.id)

    def complete_password_reset(self, user_id: str, token: str, new_password: str) -> None:
        """Complete a password reset.

        Args:
            user_id: The user's ID.
            token: The reset token.
            new_password: The new plaintext password.

        Raises:
            ValidationError: If password is too weak.
            TokenExpiredError: If token has expired.
            TokenInvalidError: If token is invalid.
            NotFoundError: If user not found.
        """
        errors = []
        if len(new_password) < 8:
            errors.append("Password must be at least 8 characters.")
        if not re.search(r"[A-Z]", new_password):
            errors.append("Password must contain at least one uppercase letter.")
        if not re.search(r"\d", new_password):
            errors.append("Password must contain at least one digit.")
        if errors:
            raise ValidationError(" ".join(errors))

        stored_hash = redis_client.get(f"password_reset:{user_id}")
        if not stored_hash:
            raise TokenExpiredError("Password reset link has expired.")
        if not verify_token_hash(token, stored_hash):
            raise TokenInvalidError("Invalid reset token.")

        user = _user_repo.get_by_id_any_status(user_id)
        if not user:
            raise NotFoundError("User not found.")

        rounds = int(current_app.config.get("BCRYPT_ROUNDS", 12))
        salt = bcrypt.gensalt(rounds=rounds)
        new_hash = bcrypt.hashpw(new_password.encode("utf-8"), salt).decode("utf-8")

        try:
            user.password_hash = new_hash
            user.updated_at = datetime.utcnow()
            _user_repo.revoke_all_user_refresh_tokens(user_id)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        redis_client.delete(f"password_reset:{user_id}")
        logger.info("Password reset completed", user_id=user_id)

    def resend_verification_email(self, email: str) -> None:
        """Resend the email verification link.

        Args:
            email: The user's email address.

        Raises:
            ConflictError: If email is already verified.
        """
        user = _user_repo.get_by_email(email)
        if not user:
            return
        if user.email_verified:
            raise ConflictError("Email address is already verified.")

        verify_token = generate_secure_token(32)
        token_hash_val = hash_token(verify_token)
        ttl = int(current_app.config.get("EMAIL_VERIFY_TTL_SECONDS", 86400))
        redis_client.set(f"email_verify:{user.id}", token_hash_val, ex=ttl)

        try:
            from app.tasks.notification_tasks import send_verification_email
            send_verification_email.apply_async(args=[user.id, verify_token], queue="default")
        except Exception as exc:
            logger.warning("Failed to queue verification email", error=str(exc))

        logger.info("Verification email resent", user_id=user.id)

    def get_current_user(self, user_id: str) -> User:
        """Get the currently authenticated user.

        Args:
            user_id: The user's ID.

        Returns:
            The User instance.

        Raises:
            NotFoundError: If user not found or inactive.
        """
        user = _user_repo.get_by_id(user_id)
        if not user:
            raise NotFoundError("User not found.")
        return user
