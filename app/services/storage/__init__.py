"""Storage provider factory for DOMIQ."""

from flask import current_app

from app.exceptions import StorageError
from app.services.storage.base import StorageProvider


def get_storage_provider() -> StorageProvider:
    """Get the configured storage provider instance.

    Returns:
        The active StorageProvider implementation.

    Raises:
        StorageError: If the configured provider is unknown.
    """
    provider_name = current_app.config.get("STORAGE_PROVIDER", "local")

    if provider_name == "local":
        from app.services.storage.local_provider import LocalStorageProvider
        return LocalStorageProvider()
    elif provider_name == "s3":
        from app.services.storage.s3_provider import S3Provider
        return S3Provider()
    else:
        raise StorageError(
            f"Unknown storage provider: {provider_name}. Must be 'local' or 's3'."
        )
