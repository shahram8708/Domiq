"""Custom exception classes for the DOMIQ platform."""

from typing import Optional


class DOMIQBaseException(Exception):
    """Base exception class for all DOMIQ-specific exceptions."""

    http_status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str = "An internal error occurred.", details: Optional[dict] = None) -> None:
        """Initialize the exception.

        Args:
            message: Human-readable error message.
            details: Optional dictionary with additional error details.
        """
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(DOMIQBaseException):
    """Raised when input validation fails."""

    http_status_code = 422
    error_code = "VALIDATION_ERROR"

    def __init__(self, message: str = "Validation failed.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class NotFoundError(DOMIQBaseException):
    """Raised when a requested resource is not found."""

    http_status_code = 404
    error_code = "NOT_FOUND"

    def __init__(self, message: str = "The requested resource was not found.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class AuthenticationError(DOMIQBaseException):
    """Raised when authentication fails."""

    http_status_code = 401
    error_code = "AUTHENTICATION_ERROR"

    def __init__(self, message: str = "Authentication failed.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class AuthorizationError(DOMIQBaseException):
    """Raised when the user does not have permission."""

    http_status_code = 403
    error_code = "AUTHORIZATION_ERROR"

    def __init__(self, message: str = "You do not have permission to perform this action.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class ConflictError(DOMIQBaseException):
    """Raised when a resource conflict occurs."""

    http_status_code = 409
    error_code = "CONFLICT"

    def __init__(self, message: str = "A resource conflict occurred.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class RateLimitError(DOMIQBaseException):
    """Raised when a rate limit is exceeded."""

    http_status_code = 429
    error_code = "RATE_LIMIT_EXCEEDED"

    def __init__(self, message: str = "Too many requests. Please slow down.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class QuotationAssemblyError(DOMIQBaseException):
    """Raised when quotation assembly fails."""

    http_status_code = 422
    error_code = "QUOTATION_ASSEMBLY_ERROR"

    def __init__(self, message: str = "Quotation assembly failed.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class StorageError(DOMIQBaseException):
    """Raised when a storage operation fails."""

    http_status_code = 503
    error_code = "STORAGE_ERROR"

    def __init__(self, message: str = "A storage error occurred.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class AIProviderError(DOMIQBaseException):
    """Raised when an AI provider error occurs."""

    http_status_code = 503
    error_code = "AI_PROVIDER_ERROR"

    def __init__(self, message: str = "An AI provider error occurred.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class AIProviderClientError(DOMIQBaseException):
    """Raised when the AI provider returns a 4xx error. No retry."""

    http_status_code = 422
    error_code = "AI_PROVIDER_CLIENT_ERROR"

    def __init__(self, message: str = "AI provider rejected the request.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class AIProviderServerError(DOMIQBaseException):
    """Raised when the AI provider returns a 5xx error. Retry eligible."""

    http_status_code = 503
    error_code = "AI_PROVIDER_SERVER_ERROR"

    def __init__(self, message: str = "AI provider server error. Will retry.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class TokenExpiredError(AuthenticationError):
    """Raised when a token has expired."""

    error_code = "TOKEN_EXPIRED"

    def __init__(self, message: str = "Token has expired.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class TokenInvalidError(AuthenticationError):
    """Raised when a token is invalid."""

    error_code = "TOKEN_INVALID"

    def __init__(self, message: str = "Token is invalid.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class AccountLockedError(AuthenticationError):
    """Raised when an account is locked."""

    error_code = "ACCOUNT_LOCKED"

    def __init__(self, message: str = "Account is temporarily locked.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)


class EmailNotVerifiedError(AuthorizationError):
    """Raised when email verification is required."""

    error_code = "EMAIL_NOT_VERIFIED"

    def __init__(self, message: str = "Email address must be verified.", details: Optional[dict] = None) -> None:
        super().__init__(message, details)
