"""Abstract base class for storage providers in DOMIQ."""

from abc import ABC, abstractmethod


class StorageProvider(ABC):
    """Abstract base class defining the storage provider interface."""

    @abstractmethod
    def generate_presigned_upload_url(
        self,
        file_key: str,
        content_type: str,
        max_size_bytes: int,
        expiry_seconds: int,
    ) -> dict:
        """Generate a presigned URL for direct client upload.

        Args:
            file_key: The unique storage key for the file.
            content_type: The MIME type of the file.
            max_size_bytes: Maximum allowed file size in bytes.
            expiry_seconds: URL expiry time in seconds.

        Returns:
            Dict with url, method, headers, and fields for the upload.
        """

    @abstractmethod
    def get_signed_read_url(self, file_key: str, expiry_seconds: int) -> str:
        """Generate a time-limited signed URL for reading a file.

        Args:
            file_key: The storage key of the file.
            expiry_seconds: URL expiry time in seconds.

        Returns:
            The signed URL string.
        """

    @abstractmethod
    def upload_bytes(self, file_key: str, data: bytes, content_type: str) -> bool:
        """Upload raw bytes to storage.

        Args:
            file_key: The storage key to upload to.
            data: The raw bytes to upload.
            content_type: The MIME type of the data.

        Returns:
            True on success.

        Raises:
            StorageError: On upload failure.
        """

    @abstractmethod
    def object_exists(self, file_key: str) -> bool:
        """Check if an object exists in storage.

        Args:
            file_key: The storage key to check.

        Returns:
            True if the object exists, False otherwise.
        """

    @abstractmethod
    def read_first_bytes(self, file_key: str, num_bytes: int = 8192) -> bytes:
        """Read the first bytes of a stored file.

        Args:
            file_key: The storage key to read from.
            num_bytes: Number of bytes to read.

        Returns:
            The raw bytes read, or empty bytes if file not found.
        """

    @abstractmethod
    def delete(self, file_key: str) -> bool:
        """Delete an object from storage.

        Args:
            file_key: The storage key to delete.

        Returns:
            True if deleted, False if not found.

        Raises:
            StorageError: On unexpected failure.
        """

    @abstractmethod
    def get_bucket_name(self) -> str:
        """Get the storage bucket name.

        Returns:
            The bucket name string.
        """
