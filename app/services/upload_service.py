"""Upload service for DOMIQ platform."""

from datetime import datetime, timedelta
from typing import List, Optional

import structlog
from flask import current_app

from app.exceptions import AuthorizationError, NotFoundError, StorageError, ValidationError
from app.extensions import db
from app.models.project import ProjectStatus
from app.models.upload import UploadType
from app.repositories.project_repository import ProjectRepository
from app.repositories.room_repository import RoomRepository
from app.repositories.upload_repository import UploadRepository
from app.services.storage import get_storage_provider
from app.utils import storage_utils

logger = structlog.get_logger(__name__)

_upload_repo = UploadRepository()
_room_repo = RoomRepository()
_project_repo = ProjectRepository()


class UploadService:
    """Service handling file upload operations."""

    def generate_presigned_url(
        self,
        room_id: str,
        user_id: str,
        file_name: str,
        mime_type: str,
        file_size: int,
        upload_type: str,
        is_admin: bool = False,
    ) -> dict:
        """Generate a presigned upload URL for direct client upload.

        Args:
            room_id: The room's ID.
            user_id: The uploading user's ID.
            file_name: The original filename.
            mime_type: The declared MIME type.
            file_size: File size in bytes.
            upload_type: The upload type string.
            is_admin: If True, skip ownership check.

        Returns:
            Dict with upload_id, file_key, upload_instructions, and expires_in_seconds.

        Raises:
            ValidationError: If validation fails.
            NotFoundError: If room not found.
        """
        valid_types = [e.value for e in UploadType]
        if upload_type not in valid_types:
            raise ValidationError(f"Invalid upload_type. Must be one of: {valid_types}")

        if not storage_utils.validate_mime_type(mime_type, upload_type):
            raise ValidationError(
                f"MIME type '{mime_type}' is not allowed for upload type '{upload_type}'."
            )

        if file_size <= 0:
            raise ValidationError("File size must be greater than 0.")

        max_size = int(current_app.config.get("MAX_UPLOAD_SIZE_BYTES", 10485760))
        if file_size > max_size:
            max_mb = max_size / 1048576
            raise ValidationError(f"File size exceeds maximum allowed size of {max_mb:.0f}MB.")

        if not file_name or not file_name.strip():
            raise ValidationError("File name cannot be empty.")

        sanitized_name = storage_utils.sanitize_filename(file_name)
        room = _room_repo.get_by_id(room_id)
        if not room:
            raise NotFoundError("Room not found.")

        if not is_admin:
            project = _project_repo.get_by_id_for_user(room.project_id, user_id)
            if not project:
                raise NotFoundError("Room not found.")
        else:
            project = _project_repo.get_by_id(room.project_id)

        if project:
            allowed = [ProjectStatus.draft.value, ProjectStatus.in_progress.value]
            if project.status not in allowed:
                raise ValidationError(
                    "Uploads are only allowed for projects in Draft or In Progress status."
                )

        file_key = storage_utils.build_file_key(upload_type, user_id, sanitized_name)
        provider = get_storage_provider()
        expiry = storage_utils.get_upload_url_expiry("upload")
        upload_instructions = provider.generate_presigned_upload_url(
            file_key, mime_type, file_size, expiry
        )
        bucket = provider.get_bucket_name()
        storage_path = file_key

        try:
            upload = _upload_repo.create(
                room_id=room_id,
                user_id=user_id,
                file_key=file_key,
                file_name=sanitized_name,
                file_size=file_size,
                mime_type=mime_type,
                storage_bucket=bucket,
                storage_path=storage_path,
                upload_type=upload_type,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info(
            "Presigned upload URL generated",
            upload_id=upload.id,
            room_id=room_id,
            user_id=user_id,
            upload_type=upload_type,
        )
        return {
            "upload_id": upload.id,
            "file_key": file_key,
            "upload_instructions": upload_instructions,
            "expires_in_seconds": expiry,
        }

    def confirm_upload(
        self,
        upload_id: str,
        file_key: str,
        user_id: str,
        is_admin: bool = False,
    ):
        """Confirm that an upload has completed and validate the file.

        Args:
            upload_id: The upload record's ID.
            file_key: The expected storage key.
            user_id: The confirming user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            The confirmed Upload instance.

        Raises:
            NotFoundError: If upload not found.
            ValidationError: If file not found in storage or MIME mismatch.
            AuthorizationError: If ownership mismatch.
        """
        upload = _upload_repo.get_by_id(upload_id)
        if not upload:
            raise NotFoundError("Upload record not found.")

        if upload.file_key != file_key:
            raise ValidationError("File key does not match upload record.")

        if upload.is_confirmed:
            return upload

        if not is_admin and upload.user_id != user_id:
            raise AuthorizationError("You do not have permission to confirm this upload.")

        provider = get_storage_provider()
        if not provider.object_exists(file_key):
            raise ValidationError(
                "File not found in storage. Please upload the file before confirming."
            )

        file_bytes = provider.read_first_bytes(file_key, 8192)
        if not file_bytes:
            raise ValidationError("File appears to be empty. Upload a valid file.")

        detected_mime = storage_utils.detect_mime_from_bytes(file_bytes)
        if not storage_utils.validate_mime_type(detected_mime, upload.upload_type):
            try:
                provider.delete(file_key)
                _upload_repo.delete(upload)
                db.session.commit()
            except Exception:
                db.session.rollback()
            raise ValidationError(
                f"File content does not match allowed types. Detected: {detected_mime}."
            )

        try:
            _upload_repo.confirm(upload)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info(
            "Upload confirmed",
            upload_id=upload_id,
            room_id=upload.room_id,
            detected_mime=detected_mime,
            file_size=upload.file_size,
        )
        return upload

    def get_signed_read_url(self, upload_id: str, user_id: str, is_admin: bool = False) -> str:
        """Get a time-limited signed read URL for an upload.

        Args:
            upload_id: The upload's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            The signed URL string.

        Raises:
            NotFoundError: If upload not found or not confirmed.
        """
        upload = _upload_repo.get_by_id_confirmed(upload_id)
        if not upload:
            raise NotFoundError("Upload not found.")

        if not is_admin:
            room = _room_repo.get_by_id(upload.room_id)
            if room:
                project = _project_repo.get_by_id_for_user(room.project_id, user_id)
                if not project:
                    raise NotFoundError("Upload not found.")

        provider = get_storage_provider()
        expiry = storage_utils.get_upload_url_expiry("read")
        return provider.get_signed_read_url(upload.file_key, expiry)

    def list_uploads_for_room(
        self, room_id: str, user_id: str, is_admin: bool = False
    ) -> List[dict]:
        """List confirmed uploads for a room with signed URLs.

        Args:
            room_id: The room's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            List of upload dicts with signed_url field.

        Raises:
            NotFoundError: If room not found.
        """
        room = _room_repo.get_by_id(room_id)
        if not room:
            raise NotFoundError("Room not found.")

        if not is_admin:
            project = _project_repo.get_by_id_for_user(room.project_id, user_id)
            if not project:
                raise NotFoundError("Room not found.")

        uploads = _upload_repo.list_for_room(room_id, confirmed_only=True)
        provider = get_storage_provider()
        expiry = storage_utils.get_upload_url_expiry("read")
        results = []
        for upload in uploads:
            d = upload.to_dict()
            try:
                d["signed_url"] = provider.get_signed_read_url(upload.file_key, expiry)
            except Exception:
                d["signed_url"] = None
            results.append(d)
        return results

    def delete_upload(self, upload_id: str, user_id: str, is_admin: bool = False) -> None:
        """Delete an upload from storage and the database.

        Args:
            upload_id: The upload's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Raises:
            NotFoundError: If upload not found.
            AuthorizationError: If not owned by user.
        """
        upload = _upload_repo.get_by_id(upload_id)
        if not upload:
            raise NotFoundError("Upload not found.")

        if not is_admin and upload.user_id != user_id:
            raise AuthorizationError("You do not have permission to delete this upload.")

        provider = get_storage_provider()
        try:
            provider.delete(upload.file_key)
        except StorageError as exc:
            logger.warning(
                "Storage delete failed, proceeding with DB delete",
                upload_id=upload_id,
                error=str(exc),
            )

        try:
            _upload_repo.delete(upload)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info("Upload deleted", upload_id=upload_id, user_id=user_id)

    def perform_cleanup_unconfirmed(self, cutoff_hours: int = 24) -> dict:
        """Clean up unconfirmed uploads older than cutoff hours.

        Args:
            cutoff_hours: Age threshold in hours for cleanup.

        Returns:
            Dict with counts of deleted records and storage errors.
        """
        cutoff = datetime.utcnow() - timedelta(hours=cutoff_hours)
        uploads = _upload_repo.get_unconfirmed_older_than(cutoff)
        deleted_count = 0
        error_count = 0

        for upload in uploads:
            provider = get_storage_provider()
            try:
                provider.delete(upload.file_key)
            except StorageError as exc:
                logger.warning(
                    "Storage delete failed during cleanup",
                    file_key=upload.file_key,
                    error=str(exc),
                )
                error_count += 1

            try:
                _upload_repo.delete(upload)
                db.session.commit()
                deleted_count += 1
            except Exception as exc:
                db.session.rollback()
                logger.error("DB delete failed during cleanup", upload_id=upload.id, error=str(exc))

        logger.info(
            "Unconfirmed upload cleanup completed",
            deleted_count=deleted_count,
            storage_error_count=error_count,
            total_found=len(uploads),
        )
        return {
            "deleted_count": deleted_count,
            "storage_error_count": error_count,
            "total_found": len(uploads),
        }
