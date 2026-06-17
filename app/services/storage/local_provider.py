"""Local filesystem storage provider for DOMIQ development."""

import io
import os
from typing import Any

import structlog
from flask import current_app

from app.exceptions import StorageError
from app.services.storage.base import StorageProvider
from app.utils.crypto_utils import generate_secure_token

logger = structlog.get_logger(__name__)


class LocalStorageProvider(StorageProvider):
    """Storage provider that saves files to the local filesystem for development."""

    def _base_dir(self) -> str:
        """Get the base storage directory path.

        Returns:
            The absolute base directory path.
        """
        return current_app.config.get("LOCAL_STORAGE_PATH", "local_storage/")

    def _full_path(self, file_key: str) -> str:
        """Build the full filesystem path for a file key.

        Args:
            file_key: The storage key.

        Returns:
            The full filesystem path.
        """
        return os.path.join(self._base_dir(), file_key)

    def generate_presigned_upload_url(
        self,
        file_key: str,
        content_type: str,
        max_size_bytes: int,
        expiry_seconds: int,
    ) -> dict:
        """Generate a local dev upload token and URL.

        Args:
            file_key: The storage key for the file.
            content_type: The MIME type.
            max_size_bytes: Maximum file size.
            expiry_seconds: Token expiry in seconds.

        Returns:
            Dict with url, method, headers, fields, and upload_token.
        """
        from app.extensions import redis_client

        token = generate_secure_token(32)
        redis_client.set(f"local_upload_token:{token}", file_key, ex=expiry_seconds)
        base_url = current_app.config.get("BASE_URL", "http://localhost:5000")
        upload_url = f"{base_url}/api/v1/dev/storage/upload/{token}"
        return {
            "url": upload_url,
            "method": "PUT",
            "headers": {"Content-Type": content_type},
            "fields": {},
            "upload_token": token,
        }

    def get_signed_read_url(self, file_key: str, expiry_seconds: int) -> str:
        """Generate a local dev signed read URL.

        Args:
            file_key: The storage key.
            expiry_seconds: Token expiry in seconds.

        Returns:
            The signed read URL.
        """
        from app.extensions import redis_client

        token = generate_secure_token(32)
        redis_client.set(f"local_read_token:{token}", file_key, ex=expiry_seconds)
        base_url = current_app.config.get("BASE_URL", "http://localhost:5000")
        return f"{base_url}/api/v1/dev/storage/files/{token}"

    def upload_bytes(self, file_key: str, data: bytes, content_type: str) -> bool:
        """Write bytes to local filesystem.

        Args:
            file_key: The storage key.
            data: Raw bytes to write.
            content_type: MIME type (unused for local storage).

        Returns:
            True on success.

        Raises:
            StorageError: On write failure.
        """
        full_path = self._full_path(file_key)
        try:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "wb") as f:
                f.write(data)
            return True
        except OSError as exc:
            raise StorageError(f"Failed to write file to local storage: {exc}") from exc

    def object_exists(self, file_key: str) -> bool:
        """Check if a file exists on the local filesystem.

        Args:
            file_key: The storage key to check.

        Returns:
            True if the file exists.
        """
        return os.path.isfile(self._full_path(file_key))

    def read_first_bytes(self, file_key: str, num_bytes: int = 8192) -> bytes:
        """Read the first bytes of a local file.

        Args:
            file_key: The storage key.
            num_bytes: Number of bytes to read.

        Returns:
            The bytes read, or empty bytes if file not found.
        """
        full_path = self._full_path(file_key)
        if not os.path.isfile(full_path):
            return b""
        try:
            with open(full_path, "rb") as f:
                return f.read(num_bytes)
        except OSError:
            return b""

    def delete(self, file_key: str) -> bool:
        """Delete a local file.

        Args:
            file_key: The storage key to delete.

        Returns:
            True if deleted, False if not found.

        Raises:
            StorageError: On unexpected deletion failure.
        """
        full_path = self._full_path(file_key)
        if not os.path.isfile(full_path):
            return False
        try:
            os.remove(full_path)
            parent = os.path.dirname(full_path)
            base = os.path.abspath(self._base_dir())
            while os.path.abspath(parent) != base:
                try:
                    os.rmdir(parent)
                    parent = os.path.dirname(parent)
                except OSError:
                    break
            return True
        except OSError as exc:
            raise StorageError(f"Failed to delete local file: {exc}") from exc

    def get_bucket_name(self) -> str:
        """Get the local storage bucket name.

        Returns:
            The string 'local-storage'.
        """
        return "local-storage"
