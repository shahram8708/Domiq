"""User repository for DOMIQ platform."""

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import func

from app.extensions import db
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserRole


class UserRepository:
    """Repository for User and RefreshToken database operations."""

    def create(
        self,
        email: str,
        password_hash: str,
        full_name: str,
        phone: Optional[str],
        role: str,
        privacy_policy_accepted_at: Optional[datetime],
    ) -> User:
        """Create and flush a new user record.

        Args:
            email: The user's email address.
            password_hash: The hashed password.
            full_name: The user's full name.
            phone: Optional phone number.
            role: The user's role string.
            privacy_policy_accepted_at: Timestamp of privacy policy acceptance.

        Returns:
            The created User instance.
        """
        user = User(
            email=email.lower().strip(),
            password_hash=password_hash,
            full_name=full_name,
            phone=phone,
            role=role,
            privacy_policy_accepted_at=privacy_policy_accepted_at,
        )
        db.session.add(user)
        db.session.flush()
        return user

    def get_by_id(self, user_id: str) -> Optional[User]:
        """Get an active user by ID.

        Args:
            user_id: The user's unique identifier.

        Returns:
            The User instance or None if not found.
        """
        return User.query.filter_by(id=user_id, is_active=True).first()

    def get_by_id_any_status(self, user_id: str) -> Optional[User]:
        """Get a user by ID regardless of active status.

        Args:
            user_id: The user's unique identifier.

        Returns:
            The User instance or None if not found.
        """
        return User.query.filter_by(id=user_id).first()

    def get_by_email(self, email: str) -> Optional[User]:
        """Get a user by email address (case-insensitive).

        Args:
            email: The email address to look up.

        Returns:
            The User instance or None if not found.
        """
        return User.query.filter(func.lower(User.email) == email.lower().strip()).first()

    def email_exists(self, email: str) -> bool:
        """Check if an email address is already registered.

        Args:
            email: The email address to check.

        Returns:
            True if the email exists, False otherwise.
        """
        return User.query.filter(func.lower(User.email) == email.lower().strip()).count() > 0

    def update(self, user: User, **kwargs) -> User:
        """Update user attributes.

        Args:
            user: The User instance to update.
            **kwargs: Attribute key-value pairs to update.

        Returns:
            The updated User instance.
        """
        for key, value in kwargs.items():
            setattr(user, key, value)
        user.updated_at = datetime.utcnow()
        db.session.flush()
        return user

    def list_all(
        self,
        page: int,
        per_page: int,
        role: Optional[str] = None,
        is_active: Optional[bool] = None,
        email_verified: Optional[bool] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[User], int]:
        """List all users with optional filters and pagination.

        Args:
            page: Page number.
            per_page: Items per page.
            role: Optional role filter.
            is_active: Optional active status filter.
            email_verified: Optional email verification filter.
            search: Optional search string for email or full_name.

        Returns:
            Tuple of (users list, total count).
        """
        query = User.query
        if role is not None:
            query = query.filter_by(role=role)
        if is_active is not None:
            query = query.filter_by(is_active=is_active)
        if email_verified is not None:
            query = query.filter_by(email_verified=email_verified)
        if search:
            search_term = f"%{search}%"
            query = query.filter(
                (User.email.ilike(search_term)) | (User.full_name.ilike(search_term))
            )
        total = query.count()
        users = query.offset((page - 1) * per_page).limit(per_page).all()
        return users, total

    def create_refresh_token(
        self,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        device_info: Optional[str],
        ip_address: Optional[str],
    ) -> RefreshToken:
        """Create and flush a new refresh token record.

        Args:
            user_id: The user's ID.
            token_hash: The SHA-256 hash of the raw token.
            expires_at: Token expiry datetime.
            device_info: Optional device information string.
            ip_address: Optional IP address string.

        Returns:
            The created RefreshToken instance.
        """
        token = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            device_info=device_info,
            ip_address=ip_address,
        )
        db.session.add(token)
        db.session.flush()
        return token

    def get_refresh_token_by_hash(self, token_hash: str) -> Optional[RefreshToken]:
        """Get a refresh token by its hash value.

        Args:
            token_hash: The SHA-256 hash to look up.

        Returns:
            The RefreshToken instance or None.
        """
        return RefreshToken.query.filter_by(token_hash=token_hash).first()

    def revoke_refresh_token(self, refresh_token: RefreshToken) -> None:
        """Revoke a refresh token by setting revoked_at.

        Args:
            refresh_token: The RefreshToken instance to revoke.
        """
        refresh_token.revoked_at = datetime.utcnow()
        db.session.flush()

    def revoke_all_user_refresh_tokens(self, user_id: str) -> int:
        """Revoke all active refresh tokens for a user.

        Args:
            user_id: The user's ID.

        Returns:
            Count of revoked tokens.
        """
        now = datetime.utcnow()
        active_tokens = RefreshToken.query.filter(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        ).all()
        count = 0
        for token in active_tokens:
            token.revoked_at = now
            count += 1
        db.session.flush()
        return count

    def get_active_refresh_tokens_count(self, user_id: str) -> int:
        """Count active refresh tokens for a user.

        Args:
            user_id: The user's ID.

        Returns:
            Count of active tokens.
        """
        now = datetime.utcnow()
        return RefreshToken.query.filter(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        ).count()

    def admin_exists(self) -> bool:
        """Check if any admin user exists.

        Returns:
            True if at least one admin user exists.
        """
        return User.query.filter_by(role=UserRole.admin.value).count() > 0

    def get_all_admins(self) -> List[User]:
        """Get all active admin users.

        Returns:
            List of active admin User instances.
        """
        return User.query.filter_by(role=UserRole.admin.value, is_active=True).all()

    def get_user_by_id_admin(self, user_id: str) -> Optional[User]:
        """Get a user by ID without active status filter (admin use).

        Args:
            user_id: The user's ID.

        Returns:
            The User instance or None.
        """
        return User.query.filter_by(id=user_id).first()
