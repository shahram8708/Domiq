"""Admin repository for DOMIQ platform - append-only audit log."""

import structlog
from datetime import datetime
from typing import List, Optional, Tuple

from app.extensions import db
from app.models.admin_log import AdminLog

logger = structlog.get_logger(__name__)


def _guard_append_only(obj: object) -> None:
    """Raise RuntimeError if an AdminLog mutation is attempted.

    Args:
        obj: The object being checked.

    Raises:
        RuntimeError: Always raised when called with an AdminLog instance.
    """
    if isinstance(obj, AdminLog):
        raise RuntimeError("AdminLog is append-only. UPDATE and DELETE are not permitted.")


class AdminRepository:
    """Repository for AdminLog database operations. This table is APPEND-ONLY."""

    def create_log(
        self,
        admin_id: str,
        action_type: str,
        entity_type: str,
        entity_id: Optional[str],
        changes_snapshot: Optional[dict],
        ip_address: Optional[str],
    ) -> AdminLog:
        """Create and immediately commit an admin audit log entry.

        Args:
            admin_id: The admin user's ID who performed the action.
            action_type: The action type constant string.
            entity_type: The type of entity affected.
            entity_id: Optional ID of the affected entity.
            changes_snapshot: Optional before/after state dict.
            ip_address: Optional IP address of the admin.

        Returns:
            The created AdminLog instance.
        """
        log_entry = AdminLog(
            admin_id=admin_id,
            action_type=action_type,
            entity_type=entity_type,
            entity_id=entity_id,
            changes_snapshot=changes_snapshot,
            ip_address=ip_address,
        )
        try:
            db.session.add(log_entry)
            db.session.commit()
        except Exception as exc:
            logger.error(
                "Failed to write admin log entry",
                admin_id=admin_id,
                action_type=action_type,
                error=str(exc),
            )
            try:
                db.session.rollback()
            except Exception:
                pass
        return log_entry

    def get_by_id(self, log_id: str) -> Optional[AdminLog]:
        """Get an admin log entry by ID.

        Args:
            log_id: The log entry's ID.

        Returns:
            The AdminLog instance or None.
        """
        return AdminLog.query.filter_by(id=log_id).first()

    def list_all(
        self,
        admin_id: Optional[str],
        action_type: Optional[str],
        entity_type: Optional[str],
        entity_id: Optional[str],
        date_from: Optional[datetime],
        date_to: Optional[datetime],
        page: int,
        per_page: int,
    ) -> Tuple[List[AdminLog], int]:
        """List admin log entries with optional filters.

        Args:
            admin_id: Optional admin user filter.
            action_type: Optional action type filter.
            entity_type: Optional entity type filter.
            entity_id: Optional entity ID filter.
            date_from: Optional start datetime filter.
            date_to: Optional end datetime filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (logs list, total count).
        """
        query = AdminLog.query
        if admin_id:
            query = query.filter_by(admin_id=admin_id)
        if action_type:
            query = query.filter_by(action_type=action_type)
        if entity_type:
            query = query.filter_by(entity_type=entity_type)
        if entity_id:
            query = query.filter_by(entity_id=entity_id)
        if date_from:
            query = query.filter(AdminLog.created_at >= date_from)
        if date_to:
            query = query.filter(AdminLog.created_at <= date_to)
        query = query.order_by(AdminLog.created_at.desc())
        total = query.count()
        logs = query.offset((page - 1) * per_page).limit(per_page).all()
        return logs, total

    def get_logs_for_entity(self, entity_type: str, entity_id: str) -> List[AdminLog]:
        """Get all log entries for a specific entity in chronological order.

        Args:
            entity_type: The entity type string.
            entity_id: The entity's ID.

        Returns:
            List of AdminLog instances ordered chronologically.
        """
        return (
            AdminLog.query.filter_by(entity_type=entity_type, entity_id=entity_id)
            .order_by(AdminLog.created_at.asc())
            .all()
        )

    def count_actions_by_admin(self, admin_id: str, since: datetime) -> int:
        """Count actions performed by an admin since a given time.

        Args:
            admin_id: The admin's ID.
            since: Count actions after this datetime.

        Returns:
            Count of admin actions.
        """
        return AdminLog.query.filter(
            AdminLog.admin_id == admin_id,
            AdminLog.created_at >= since,
        ).count()

    def get_action_summary_by_type(
        self, date_from: datetime, date_to: datetime
    ) -> List[dict]:
        """Get action counts grouped by type in a date range.

        Args:
            date_from: Start datetime.
            date_to: End datetime.

        Returns:
            List of dicts with action_type and count.
        """
        from sqlalchemy import func
        results = (
            db.session.query(AdminLog.action_type, func.count(AdminLog.id).label("count"))
            .filter(AdminLog.created_at >= date_from, AdminLog.created_at <= date_to)
            .group_by(AdminLog.action_type)
            .order_by(func.count(AdminLog.id).desc())
            .all()
        )
        return [{"action_type": row[0], "count": row[1]} for row in results]
