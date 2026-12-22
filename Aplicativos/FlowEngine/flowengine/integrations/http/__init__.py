from __future__ import annotations

from flowengine.integrations.http.backend import ValidatedBackend, create_validated_backend
from flowengine.integrations.http.client import HTTPClient
from flowengine.integrations.http.credentials import (
    apply_auth_to_headers,
    filter_headers_for_redirect,
    is_same_origin,
    is_scheme_downgrade,
    resolve_credential_auth,
)
from flowengine.integrations.http.exceptions import (
    ConnectionError,
    ConnectionTimeoutError,
    CrossOriginRedirectError,
    CredentialNotFoundError,
    CredentialTypeError,
    DNSResolutionError,
    DNSTimeoutError,
    HTTPClientClosedError,
    HTTPClientError,
    HTTPSToHTTPDowngradeError,
    InvalidHTTPResponseError,
    InvalidRedirectLocationError,
    InvalidURLError,
    LocalAuthError,
    MaxRedirectsExceededError,
    ReadTimeoutError,
    RedirectError,
    RequestBodyLimitExceededError,
    ResponseBodyLimitExceededError,
    SSRFBlockedError,
    TLSError,
    TotalTimeoutError,
    WriteTimeoutError,
)
from flowengine.integrations.http.models import (
    AuthConfig,
    HTTPClientConfig,
    HTTPRequest,
    HTTPResponse,
    TimeoutConfig,
)
from flowengine.integrations.http.ssrf import (
    is_private_ip,
    is_private_ipv4,
    is_private_ipv6,
    resolve_host_async,
    validate_ips,
)
from flowengine.integrations.http.stream import ValidatedStream
from flowengine.integrations.http.transport import HTTPTransport

__all__ = [
    # Client
    "HTTPClient",
    # Transport
    "HTTPTransport",
    # Backend
    "ValidatedBackend",
    "create_validated_backend",
    # Stream
    "ValidatedStream",
    # SSRF
    "is_private_ip",
    "is_private_ipv4",
    "is_private_ipv6",
    "resolve_host_async",
    "validate_ips",
    # Credentials
    "resolve_credential_auth",
    "apply_auth_to_headers",
    "filter_headers_for_redirect",
    "is_same_origin",
    "is_scheme_downgrade",
    # Models
    "TimeoutConfig",
    "HTTPClientConfig",
    "HTTPRequest",
    "HTTPResponse",
    "AuthConfig",
    # Exceptions
    "HTTPClientError",
    "HTTPClientClosedError",
    "InvalidURLError",
    "SSRFBlockedError",
    "DNSResolutionError",
    "DNSTimeoutError",
    "ConnectionError",
    "ConnectionTimeoutError",
    "TLSError",
    "ReadTimeoutError",
    "WriteTimeoutError",
    "TotalTimeoutError",
    "ResponseBodyLimitExceededError",
    "RequestBodyLimitExceededError",
    "RedirectError",
    "MaxRedirectsExceededError",
    "InvalidRedirectLocationError",
    "CrossOriginRedirectError",
    "HTTPSToHTTPDowngradeError",
    "CredentialNotFoundError",
    "CredentialTypeError",
    "LocalAuthError",
    "InvalidHTTPResponseError",
]