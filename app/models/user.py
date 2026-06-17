"""User model for DOMIQ platform."""

import enum
import uuid
from datetime import datetime
from typing import Optional

import bcrypt
from flask import current_app
from sqlalchemy import Boolean, DateTime, Index, String, UniqueConstraint

from app.extensions import db


class UserRole(enum.Enum):
    """User role enumeration."""

    user = "user"
    admin = "admin"


class User(db.Model):
    """SQLAlchemy model representing a DOMIQ platform user."""

    __tablename__ = "users"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: str = db.Column(String(254), unique=True, nullable=False, index=True)
    password_hash: str = db.Column(String(255), nullable=False)
    full_name: str = db.Column(String(200), nullable=False)
    phone: Optional[str] = db.Column(String(20), nullable=True)
    role: str = db.Column(String(20), nullable=False, default=UserRole.user.value)
    email_verified: bool = db.Column(Boolean, nullable=False, default=False)
    is_active: bool = db.Column(Boolean, nullable=False, default=True)
    privacy_policy_accepted_at: Optional[datetime] = db.Column(DateTime(timezone=True), nullable=True)
    last_login_at: Optional[datetime] = db.Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at: datetime = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    refresh_tokens = db.relationship(
        "RefreshToken", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    projects = db.relationship("Project", back_populates="user", lazy="dynamic")
    admin_logs = db.relationship("AdminLog", back_populates="admin", lazy="dynamic")

    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        Index("ix_users_email", "email"),
    )

    def set_password(self, password: str) -> None:
        """Hash and store a password.

        Args:
            password: The plaintext password to hash and store.
        """
        rounds = 12
        try:
            rounds = int(current_app.config.get("BCRYPT_ROUNDS", 12))
        except RuntimeError:
            pass
        salt = bcrypt.gensalt(rounds=rounds)
        self.password_hash = bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    def check_password(self, password: str) -> bool:
        """Verify a plaintext password against the stored hash.

        Args:
            password: The plaintext password to verify.

        Returns:
            True if the password matches, False otherwise.
        """
        try:
            return bcrypt.checkpw(password.encode("utf-8"), self.password_hash.encode("utf-8"))
        except Exception:
            return False

    def is_admin(self) -> bool:
        """Check if the user has admin role.

        Returns:
            True if the user is an admin, False otherwise.
        """
        return self.role == UserRole.admin.value

    def to_dict(self) -> dict:
        """Serialize user to a safe dictionary representation.

        Returns:
            Dictionary with public user fields (excludes sensitive data).
        """
        return {
            "id": self.id,
            "email": self.email,
            "full_name": self.full_name,
            "phone": self.phone,
            "role": self.role,
            "email_verified": self.email_verified,
            "is_active": self.is_active,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<User {self.email}>"
