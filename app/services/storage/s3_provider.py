"""AWS S3 storage provider for DOMIQ production."""

import structlog
from flask import current_app

from app.exceptions import StorageError
from app.services.storage.base import StorageProvider

logger = structlog.get_logger(__name__)


class S3Provider(StorageProvider):
    """Storage provider using AWS S3 for production deployments."""

    def __init__(self) -> None:
        """Initialize the S3 provider with boto3 client."""
        import boto3

        aws_access_key = current_app.config.get("AWS_ACCESS_KEY_ID")
        aws_secret_key = current_app.config.get("AWS_SECRET_ACCESS_KEY")
        region = current_app.config.get("AWS_REGION", "ap-southeast-1")
        self._bucket = current_app.config.get("S3_BUCKET_NAME", "domiq-storage")

        if aws_access_key and aws_secret_key:
            self._client = boto3.client(
                "s3",
                aws_access_key_id=aws_access_key,
                aws_secret_access_key=aws_secret_key,
                region_name=region,
            )
        else:
            self._client = boto3.client("s3", region_name=region)

    def generate_presigned_upload_url(
        self,
        file_key: str,
        content_type: str,
        max_size_bytes: int,
        expiry_seconds: int,
    ) -> dict:
        """Generate a presigned S3 PUT URL.

        Args:
            file_key: The S3 object key.
            content_type: The MIME type.
            max_size_bytes: Maximum file size.
            expiry_seconds: URL expiry in seconds.

        Returns:
            Dict with url, method, headers, and fields.
        """
        try:
            url = self._client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": file_key,
                    "ContentType": content_type,
                },
                ExpiresIn=expiry_seconds,
            )
            return {
                "url": url,
                "method": "PUT",
                "headers": {
                    "Content-Type": content_type,
                    "Content-Length": str(max_size_bytes),
                },
                "fields": {},
            }
        except Exception as exc:
            raise StorageError(f"Failed to generate S3 presigned upload URL: {exc}") from exc

    def get_signed_read_url(self, file_key: str, expiry_seconds: int) -> str:
        """Generate a presigned S3 GET URL.

        Args:
            file_key: The S3 object key.
            expiry_seconds: URL expiry in seconds.

        Returns:
            The presigned URL string.
        """
        try:
            return self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": file_key},
                ExpiresIn=expiry_seconds,
            )
        except Exception as exc:
            raise StorageError(f"Failed to generate S3 presigned read URL: {exc}") from exc

    def upload_bytes(self, file_key: str, data: bytes, content_type: str) -> bool:
        """Upload bytes to S3.

        Args:
            file_key: The S3 object key.
            data: Raw bytes to upload.
            content_type: MIME type.

        Returns:
            True on success.

        Raises:
            StorageError: On upload failure.
        """
        try:
            self._client.put_object(
                Bucket=self._bucket,
                Key=file_key,
                Body=data,
                ContentType=content_type,
            )
            return True
        except Exception as exc:
            raise StorageError(f"Failed to upload to S3: {exc}") from exc

    def object_exists(self, file_key: str) -> bool:
        """Check if an S3 object exists.

        Args:
            file_key: The S3 object key.

        Returns:
            True if exists, False if not found.

        Raises:
            StorageError: On unexpected error.
        """
        try:
            self._client.head_object(Bucket=self._bucket, Key=file_key)
            return True
        except Exception as exc:
            error_code = getattr(getattr(exc, "response", {}), "get", lambda k, d=None: d)(
                "Error", {}
            ).get("Code", "")
            if error_code == "404" or "NoSuchKey" in str(exc) or "404" in str(exc):
                return False
            raise StorageError(f"S3 head_object error: {exc}") from exc

    def read_first_bytes(self, file_key: str, num_bytes: int = 8192) -> bytes:
        """Read the first bytes of an S3 object.

        Args:
            file_key: The S3 object key.
            num_bytes: Number of bytes to read.

        Returns:
            The bytes read, or empty bytes if not found.

        Raises:
            StorageError: On unexpected error.
        """
        try:
            response = self._client.get_object(
                Bucket=self._bucket,
                Key=file_key,
                Range=f"bytes=0-{num_bytes - 1}",
            )
            return response["Body"].read()
        except Exception as exc:
            if "NoSuchKey" in str(exc):
                return b""
            raise StorageError(f"S3 read error: {exc}") from exc

    def delete(self, file_key: str) -> bool:
        """Delete an S3 object.

        Args:
            file_key: The S3 object key to delete.

        Returns:
            True on success.

        Raises:
            StorageError: On unexpected failure.
        """
        try:
            self._client.delete_object(Bucket=self._bucket, Key=file_key)
            return True
        except Exception as exc:
            raise StorageError(f"Failed to delete S3 object: {exc}") from exc

    def get_bucket_name(self) -> str:
        """Get the S3 bucket name.

        Returns:
            The configured bucket name.
        """
        return self._bucket
