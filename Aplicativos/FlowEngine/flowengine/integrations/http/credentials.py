from __future__ import annotations

import base64
from typing import Any

from flowengine.integrations.credentials import (
    CredentialProvider,
    CredentialRef,
    CredentialValue,
    CredentialNotFound,
)
from flowengine.integrations.http.exceptions import (
    CredentialNotFoundError,
    CredentialTypeError,
    LocalAuthError,
)
from flowengine.integrations.http.models import AuthConfig


def resolve_credential_auth(
    provider: CredentialProvider,
    credential_ref: str,
) -> AuthConfig:
    """
    Resolve a credential reference to an AuthConfig for HTTP authentication.

    Args:
        provider: CredentialProvider instance
        credential_ref: Credential reference in format "namespace/name"

    Returns:
        AuthConfig with authentication details

    Raises:
        CredentialNotFoundError: If credential doesn't exist
        CredentialTypeError: If credential type is not supported
        LocalAuthError: If credential processing fails
    """
    # Parse credential reference
    if "/" not in credential_ref:
        raise CredentialNotFoundError(
            f"Invalid credential_ref format: {credential_ref}. Expected 'namespace/name'",
            credential_ref=credential_ref,
        )

    namespace, name = credential_ref.split("/", 1)
    ref = CredentialRef(namespace=namespace, name=name)

    try:
        credential: CredentialValue = provider.get(ref)
    except CredentialNotFound:
        raise CredentialNotFoundError(
            f"Credential not found: {credential_ref}",
            credential_ref=credential_ref,
        )
    except Exception as e:
        raise LocalAuthError(
            f"Failed to retrieve credential {credential_ref}: {e}",
            credential_ref=credential_ref,
        ) from e

    # Map credential type to AuthConfig
    cred_type = credential.type.lower()

    if cred_type == "bearer":
        token = credential.value.get("token")
        if not token:
            raise CredentialTypeError(
                f"Bearer credential missing 'token' field: {credential_ref}",
            )
        return AuthConfig(
            type="bearer",
            value={"token": token},
            header_name="Authorization",
            protected_headers=("authorization",),
        )

    elif cred_type == "basic":
        username = credential.value.get("username")
        password = credential.value.get("password")
        if not username or not password:
            raise CredentialTypeError(
                f"Basic credential missing 'username' or 'password': {credential_ref}",
            )
        auth_string = f"{username}:{password}"
        encoded = base64.b64encode(auth_string.encode()).decode()
        return AuthConfig(
            type="basic",
            value={"authorization": f"Basic {encoded}"},
            header_name="Authorization",
            protected_headers=("authorization",),
        )

    elif cred_type == "api_key":
        key = credential.value.get("key")
        header = credential.value.get("header", "X-API-Key")
        if not key:
            raise CredentialTypeError(
                f"API Key credential missing 'key' field: {credential_ref}",
            )
        return AuthConfig(
            type="api_key",
            value={"key": key},
            header_name=header,
            protected_headers=(header.lower(),),
        )

    elif cred_type == "custom":
        # Custom credentials provide full header dict
        headers = credential.value
        if not isinstance(headers, dict) or not headers:
            raise CredentialTypeError(
                f"Custom credential must provide non-empty header dict: {credential_ref}",
            )
        # All headers from custom credentials are protected
        protected = tuple(k.lower() for k in headers.keys())
        return AuthConfig(
            type="custom",
            value=headers,
            header_name="",  # Not used for custom
            protected_headers=protected,
        )

    else:
        raise CredentialTypeError(
            f"Unsupported credential type for HTTP auth: {cred_type}",
        )


def _remove_protected_headers(headers: dict[str, str], protected: tuple[str, ...]) -> None:
    """Remove all case variants of protected headers from the dict in-place."""
    protected_lower = {h.lower() for h in protected}
    to_remove = [k for k in headers if k.lower() in protected_lower]
    for k in to_remove:
        del headers[k]


def apply_auth_to_headers(
    headers: dict[str, str],
    auth: AuthConfig,
) -> dict[str, str]:
    """
    Apply authentication to headers with protected header precedence.

    Protected headers from credentials CANNOT be overridden by workflow headers.
    All case variants of protected headers are removed before applying credentials.

    Args:
        headers: Headers from workflow/config
        auth: AuthConfig from resolved credential

    Returns:
        Updated headers dict with auth applied
    """
    result = dict(headers)

    # First, remove all case variants of protected headers to prevent
    # case-insensitive duplicates (e.g., "Authorization" and "authorization")
    _remove_protected_headers(result, auth.protected_headers)

    if auth.type == "bearer":
        # Bearer token always sets Authorization (protected)
        result["Authorization"] = f"Bearer {auth.value['token']}"

    elif auth.type == "basic":
        # Basic auth always sets Authorization (protected)
        result["Authorization"] = auth.value["authorization"]

    elif auth.type == "api_key":
        # API key sets configured header (protected)
        result[auth.header_name] = auth.value["key"]

    elif auth.type == "custom":
        # Custom headers are all protected - credential values always win
        for k, v in auth.value.items():
            result[k] = v

    return result


def filter_headers_for_redirect(
    headers: dict[str, str],
    auth: AuthConfig | None,
    same_origin: bool,
    scheme_downgrade: bool,
    protected_headers: set[str] | None = None,
) -> dict[str, str]:
    """
    Filter headers for redirect based on security policy.

    Args:
        headers: Current request headers
        auth: AuthConfig if authentication was used via credential_ref
        same_origin: Whether redirect is same-origin (scheme+host+port)
        scheme_downgrade: Whether redirect is HTTPS -> HTTP
        protected_headers: Additional protected headers (e.g., from workflow headers)

    Returns:
        Filtered headers for next redirect hop
    """
    result = dict(headers)

    # If cross-origin or scheme downgrade, strip protected auth headers
    if not same_origin or scheme_downgrade:
        # Collect all protected headers from both auth and explicit set
        all_protected = set()
        if auth:
            all_protected.update(auth.protected_headers)
        if protected_headers:
            all_protected.update(protected_headers)

        # Case-insensitive removal
        for protected in all_protected:
            to_remove = [k for k in result if k.lower() == protected.lower()]
            for k in to_remove:
                del result[k]

    return result


def is_same_origin(url1: str, url2: str) -> bool:
    """Check if two URLs have the same origin (scheme, host, port)."""
    from urllib.parse import urlparse

    p1 = urlparse(url1)
    p2 = urlparse(url2)

    default_ports = {"http": 80, "https": 443}
    port1 = p1.port or default_ports.get(p1.scheme, 80)
    port2 = p2.port or default_ports.get(p2.scheme, 80)

    return (
        p1.scheme == p2.scheme
        and p1.hostname == p2.hostname
        and port1 == port2
    )


def is_scheme_downgrade(url1: str, url2: str) -> bool:
    """Check if redirect is HTTPS -> HTTP downgrade."""
    from urllib.parse import urlparse

    p1 = urlparse(url1)
    p2 = urlparse(url2)

    return p1.scheme == "https" and p2.scheme == "http"