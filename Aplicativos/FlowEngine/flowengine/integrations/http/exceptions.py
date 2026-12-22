from __future__ import annotations

from typing import Any


class HTTPClientError(Exception):
    """Base exception for HTTP client errors."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.details = details or {}


class InvalidURLError(HTTPClientError):
    """Raised when a URL is invalid or malformed."""

    pass


class SSRFBlockedError(HTTPClientError):
    """Raised when a request is blocked by SSRF protection."""

    def __init__(
        self,
        message: str,
        *,
        hostname: str | None = None,
        blocked_ips: list[str] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.hostname = hostname
        self.blocked_ips = blocked_ips or []


class DNSResolutionError(HTTPClientError):
    """Raised when DNS resolution fails."""

    def __init__(
        self,
        message: str,
        *,
        hostname: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.hostname = hostname


class DNSTimeoutError(HTTPClientError):
    """Raised when DNS resolution times out."""

    def __init__(
        self,
        message: str,
        *,
        hostname: str | None = None,
        timeout: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.hostname = hostname
        self.timeout = timeout


class ConnectionError(HTTPClientError):
    """Raised when a TCP connection fails."""

    def __init__(
        self,
        message: str,
        *,
        host: str | None = None,
        port: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.host = host
        self.port = port


class ConnectionTimeoutError(HTTPClientError):
    """Raised when a TCP connection times out."""

    def __init__(
        self,
        message: str,
        *,
        host: str | None = None,
        port: int | None = None,
        timeout: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.host = host
        self.port = port
        self.timeout = timeout


class TLSError(HTTPClientError):
    """Raised when TLS handshake or verification fails."""

    def __init__(
        self,
        message: str,
        *,
        hostname: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.hostname = hostname


class ReadTimeoutError(HTTPClientError):
    """Raised when reading a response times out."""

    def __init__(
        self,
        message: str,
        *,
        timeout: float | None = None,
        bytes_read: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.timeout = timeout
        self.bytes_read = bytes_read


class WriteTimeoutError(HTTPClientError):
    """Raised when writing a request times out."""

    def __init__(
        self,
        message: str,
        *,
        timeout: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.timeout = timeout


class TotalTimeoutError(HTTPClientError):
    """Raised when the total operation times out."""

    def __init__(
        self,
        message: str,
        *,
        timeout: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.timeout = timeout


class ResponseBodyLimitExceededError(HTTPClientError):
    """Raised when response body exceeds the configured limit."""

    def __init__(
        self,
        message: str,
        *,
        limit: int | None = None,
        bytes_read: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.limit = limit
        self.bytes_read = bytes_read


class RequestBodyLimitExceededError(HTTPClientError):
    """Raised when request body exceeds the configured limit."""

    def __init__(
        self,
        message: str,
        *,
        limit: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.limit = limit


class RedirectError(HTTPClientError):
    """Raised when redirect handling fails."""

    def __init__(
        self,
        message: str,
        *,
        redirect_count: int | None = None,
        max_redirects: int | None = None,
        location: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.redirect_count = redirect_count
        self.max_redirects = max_redirects
        self.location = location


class MaxRedirectsExceededError(RedirectError):
    """Raised when maximum redirect count is exceeded."""

    pass


class InvalidRedirectLocationError(RedirectError):
    """Raised when a redirect location is invalid."""

    pass


class CrossOriginRedirectError(RedirectError):
    """Raised when a cross-origin redirect would leak credentials."""

    pass


class HTTPSToHTTPDowngradeError(RedirectError):
    """Raised when an HTTPS to HTTP downgrade is attempted with credentials."""

    pass


class CredentialNotFoundError(HTTPClientError):
    """Raised when a referenced credential is not found."""

    def __init__(
        self,
        message: str,
        *,
        credential_ref: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.credential_ref = credential_ref


class CredentialTypeError(HTTPClientError):
    """Raised when a credential type is not supported for HTTP auth."""

    pass


class LocalAuthError(HTTPClientError):
    """Raised when local credential processing fails."""

    pass


class InvalidHTTPResponseError(HTTPClientError):
    """Raised when an HTTP response is malformed."""

    pass


class HTTPClientClosedError(HTTPClientError):
    """Raised when attempting to use a closed HTTP client."""

    pass