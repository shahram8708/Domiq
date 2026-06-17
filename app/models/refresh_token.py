"""RefreshToken model for DOMIQ platform."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint

from app.extensions import db


class RefreshToken(db.Model):
    """SQLAlchemy model for JWT refresh tokens."""

    __tablename__ = "refresh_tokens"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: str = db.Column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: str = db.Column(String(64), unique=True, nullable=False)
    device_info: Optional[str] = db.Column(String(500), nullable=True)
    ip_address: Optional[str] = db.Column(String(45), nullable=True)
    expires_at: datetime = db.Column(DateTime(timezone=True), nullable=False)
    revoked_at: Optional[datetime] = db.Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    user = db.relationship("User", back_populates="refresh_tokens")

    __table_args__ = (
        Index("ix_refresh_tokens_user_revoked", "user_id", "revoked_at"),
        UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )

    @property
    def is_expired(self) -> bool:
        """Check if the token has expired.

        Returns:
            True if the token has expired, False otherwise.
        """
        now = datetime.now(timezone.utc)
        expires = self.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        return expires < now

    @property
    def is_revoked(self) -> bool:
        """Check if the token has been revoked.

        Returns:
            True if the token has been revoked, False otherwise.
        """
        return self.revoked_at is not None

    @property
    def is_valid(self) -> bool:
        """Check if the token is valid (not expired and not revoked).

        Returns:
            True if the token is valid, False otherwise.
        """
        return not self.is_expired and not self.is_revoked

    def __repr__(self) -> str:
        return f"<RefreshToken user_id={self.user_id} revoked={self.is_revoked}>"
