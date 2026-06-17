"""AdminLog model for DOMIQ platform - append-only audit log."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.sqlite import JSON

from app.extensions import db


class AdminActionType:
    """Constants for admin action types used in audit logs."""

    QUOTATION_REVIEWED = "QUOTATION_REVIEWED"
    QUOTATION_ITEM_OVERRIDDEN = "QUOTATION_ITEM_OVERRIDDEN"
    QUOTATION_ITEM_OVERRIDE_REMOVED = "QUOTATION_ITEM_OVERRIDE_REMOVED"
    QUOTATION_DISCOUNT_APPLIED = "QUOTATION_DISCOUNT_APPLIED"
    QUOTATION_DISCOUNT_REMOVED = "QUOTATION_DISCOUNT_REMOVED"
    QUOTATION_NOTES_UPDATED = "QUOTATION_NOTES_UPDATED"
    QUOTATION_FINALISED = "QUOTATION_FINALISED"
    USER_EMAIL_VERIFIED = "USER_EMAIL_VERIFIED"
    USER_DEACTIVATED = "USER_DEACTIVATED"
    USER_ACTIVATED = "USER_ACTIVATED"
    USER_PASSWORD_RESET_FORCED = "USER_PASSWORD_RESET_FORCED"
    USER_ROLE_CHANGED = "USER_ROLE_CHANGED"
    MATERIAL_CREATED = "MATERIAL_CREATED"
    MATERIAL_UPDATED = "MATERIAL_UPDATED"
    MATERIAL_DEACTIVATED = "MATERIAL_DEACTIVATED"
    MATERIAL_ACTIVATED = "MATERIAL_ACTIVATED"
    PRICING_RULE_CREATED = "PRICING_RULE_CREATED"
    PRICING_RULE_UPDATED = "PRICING_RULE_UPDATED"
    PRICING_RULE_DEACTIVATED = "PRICING_RULE_DEACTIVATED"
    CATEGORY_CREATED = "CATEGORY_CREATED"
    CATEGORY_UPDATED = "CATEGORY_UPDATED"
    AI_OUTPUT_FLAGGED = "AI_OUTPUT_FLAGGED"
    AI_OUTPUT_UNFLAGGED = "AI_OUTPUT_UNFLAGGED"
    PROJECT_FORCE_STATUS_UPDATED = "PROJECT_FORCE_STATUS_UPDATED"
    ADMIN_SESSION_STARTED = "ADMIN_SESSION_STARTED"


class AdminLog(db.Model):
    """SQLAlchemy model for the admin audit log. This table is APPEND-ONLY.

    No UPDATE or DELETE operations are ever performed on this table.
    """

    __tablename__ = "admin_logs"

    id: str = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    admin_id: str = db.Column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    action_type: str = db.Column(String(50), nullable=False)
    entity_type: str = db.Column(String(50), nullable=False)
    entity_id: Optional[str] = db.Column(String(36), nullable=True)
    changes_snapshot: Optional[dict] = db.Column(JSON, nullable=True)
    ip_address: Optional[str] = db.Column(String(45), nullable=True)
    created_at: datetime = db.Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    admin = db.relationship("User", back_populates="admin_logs", lazy="joined")

    __table_args__ = (
        Index("ix_admin_logs_entity", "entity_type", "entity_id"),
        Index("ix_admin_logs_admin_id", "admin_id"),
        Index("ix_admin_logs_created_at", "created_at"),
        Index("ix_admin_logs_action_type", "action_type"),
    )

    def to_dict(self) -> dict:
        """Serialize admin log to dictionary.

        Returns:
            Dictionary with admin log fields.
        """
        return {
            "id": self.id,
            "admin_id": self.admin_id,
            "admin_email": self.admin.email if self.admin else None,
            "admin_name": self.admin.full_name if self.admin else None,
            "action_type": self.action_type,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "changes_snapshot": self.changes_snapshot,
            "ip_address": self.ip_address,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<AdminLog action={self.action_type} entity={self.entity_type}/{self.entity_id}>"
