"""Upload repository for DOMIQ platform."""

from datetime import datetime
from typing import List, Optional, Tuple

from app.extensions import db
from app.models.upload import Upload


class UploadRepository:
    """Repository for Upload database operations."""

    def create(
        self,
        room_id: str,
        user_id: str,
        file_key: str,
        file_name: str,
        file_size: int,
        mime_type: str,
        storage_bucket: str,
        storage_path: str,
        upload_type: str,
    ) -> Upload:
        """Create and flush a new upload record.

        Args:
            room_id: The associated room's ID.
            user_id: The uploading user's ID.
            file_key: The unique storage key.
            file_name: The original filename.
            file_size: File size in bytes.
            mime_type: MIME type string.
            storage_bucket: Storage bucket name.
            storage_path: Full storage path.
            upload_type: Upload type string.

        Returns:
            The created Upload instance.
        """
        upload = Upload(
            room_id=room_id,
            user_id=user_id,
            file_key=file_key,
            file_name=file_name,
            file_size=file_size,
            mime_type=mime_type,
            storage_bucket=storage_bucket,
            storage_path=storage_path,
            upload_type=upload_type,
        )
        db.session.add(upload)
        db.session.flush()
        return upload

    def get_by_id(self, upload_id: str) -> Optional[Upload]:
        """Get an upload by ID.

        Args:
            upload_id: The upload's unique identifier.

        Returns:
            The Upload instance or None.
        """
        return Upload.query.filter_by(id=upload_id).first()

    def get_by_id_confirmed(self, upload_id: str) -> Optional[Upload]:
        """Get a confirmed upload by ID.

        Args:
            upload_id: The upload's ID.

        Returns:
            The confirmed Upload instance or None.
        """
        return Upload.query.filter_by(id=upload_id).filter(Upload.confirmed_at.isnot(None)).first()

    def get_by_file_key(self, file_key: str) -> Optional[Upload]:
        """Get an upload by file key.

        Args:
            file_key: The storage key to look up.

        Returns:
            The Upload instance or None.
        """
        return Upload.query.filter_by(file_key=file_key).first()

    def list_for_room(self, room_id: str, confirmed_only: bool = True) -> List[Upload]:
        """List uploads for a room.

        Args:
            room_id: The room's ID.
            confirmed_only: If True, only return confirmed uploads.

        Returns:
            List of Upload instances ordered by creation time descending.
        """
        query = Upload.query.filter_by(room_id=room_id)
        if confirmed_only:
            query = query.filter(Upload.confirmed_at.isnot(None))
        return query.order_by(Upload.created_at.desc()).all()

    def list_for_user(self, user_id: str, page: int, per_page: int) -> Tuple[List[Upload], int]:
        """List confirmed uploads for a user with pagination.

        Args:
            user_id: The user's ID.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (uploads list, total count).
        """
        query = Upload.query.filter_by(user_id=user_id).filter(Upload.confirmed_at.isnot(None))
        query = query.order_by(Upload.created_at.desc())
        total = query.count()
        uploads = query.offset((page - 1) * per_page).limit(per_page).all()
        return uploads, total

    def confirm(self, upload: Upload) -> Upload:
        """Confirm an upload by setting confirmed_at.

        Args:
            upload: The Upload instance to confirm.

        Returns:
            The updated Upload instance.
        """
        upload.confirmed_at = datetime.utcnow()
        db.session.flush()
        return upload

    def delete(self, upload: Upload) -> None:
        """Hard-delete an upload record.

        Args:
            upload: The Upload instance to delete.
        """
        db.session.delete(upload)
        db.session.flush()

    def get_unconfirmed_older_than(self, cutoff_datetime: datetime) -> List[Upload]:
        """Get unconfirmed uploads older than a cutoff datetime.

        Args:
            cutoff_datetime: Uploads created before this time will be returned.

        Returns:
            List of unconfirmed Upload instances older than the cutoff.
        """
        return Upload.query.filter(
            Upload.confirmed_at.is_(None),
            Upload.created_at < cutoff_datetime,
        ).all()

    def count_confirmed_for_room(self, room_id: str) -> int:
        """Count confirmed uploads for a room.

        Args:
            room_id: The room's ID.

        Returns:
            Count of confirmed uploads.
        """
        return Upload.query.filter_by(room_id=room_id).filter(Upload.confirmed_at.isnot(None)).count()
