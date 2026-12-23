from __future__ import annotations

import hashlib
import json
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse

from flowengine.integrations.idempotency.models import HTTPIdempotencyPolicy


# Headers that affect request semantics and should be included in fingerprint
RELEVANT_HEADER_PREFIXES = (
    "content-",
    "accept",
    "authorization",
    "if-",
    "range",
    "x-",
)

# Headers that should NEVER be included (contain secrets or are per-request)
EXCLUDED_HEADERS = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-access-token",
    "x-secret",
    "x-csrf-token",
    "x-xsrf-token",
}


def normalize_url(url: str) -> tuple[str, str]:
    """
    Normalize URL by separating base URL and sorted query parameters.

    Returns:
        Tuple of (base_url, sorted_query_string)
    """
    parsed = urlparse(url)
    base_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"

    # Parse and sort query parameters for consistent fingerprinting
    query_params = parse_qsl(parsed.query, keep_blank_values=True)
    query_params.sort(key=lambda x: x[0])
    sorted_query = urlencode(query_params)

    return base_url, sorted_query


def normalize_headers(headers: dict[str, str]) -> dict[str, str]:
    """
    Normalize headers for fingerprinting.

    - Lowercase all header names
    - Filter to relevant headers only
    - Exclude sensitive headers
    - Sort by name
    """
    normalized = {}
    for name, value in headers.items():
        lower_name = name.lower()

        # Skip excluded headers (secrets)
        if lower_name in EXCLUDED_HEADERS:
            continue

        # Include relevant headers
        if any(lower_name.startswith(prefix) for prefix in RELEVANT_HEADER_PREFIXES):
            normalized[lower_name] = value.strip()

    # Sort by header name for consistency
    return dict(sorted(normalized.items()))


def normalize_body(body: bytes | str | None) -> bytes | None:
    """
    Normalize request body for fingerprinting.

    - If JSON, parse and re-serialize with sorted keys
    - If form data (application/x-www-form-urlencoded), parse and sort
    - Otherwise return as-is (or None)
    """
    if body is None:
        return None

    if isinstance(body, str):
        body = body.encode("utf-8")

    if not body:
        return b""

    # Try to parse as JSON
    try:
        parsed = json.loads(body)
        # Re-serialize with sorted keys for consistency
        return json.dumps(parsed, separators=(",", ":"), sort_keys=True).encode("utf-8")
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass

    # Try to parse as form data only if it looks like form data
    # Form data typically contains = and & and no null bytes
    try:
        if b"=" in body and b"&" in body and b"\x00" not in body:
            from urllib.parse import parse_qsl

            decoded = body.decode("utf-8")
            parsed = parse_qsl(decoded, keep_blank_values=True)
            parsed.sort(key=lambda x: x[0])
            return urlencode(parsed).encode("utf-8")
    except (UnicodeDecodeError, ValueError):
        pass

    # Return raw body as-is
    return body


def compute_fingerprint(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | str | None,
    credential_ref: str | None = None,
) -> str:
    """
    Compute SHA-256 fingerprint for an HTTP request.

    The fingerprint includes:
    - HTTP method (uppercase)
    - Normalized base URL (scheme, host, path)
    - Sorted query parameters
    - Relevant normalized headers (excluding secrets)
    - Normalized request body
    - Credential reference (not the secret itself)

    Args:
        method: HTTP method
        url: Full URL including query string
        headers: Request headers
        body: Request body (bytes or string)
        credential_ref: Optional credential reference identifier

    Returns:
        Hex-encoded SHA-256 hash
    """
    # Normalize components
    method_norm = method.upper().strip()
    base_url, sorted_query = normalize_url(url)
    headers_norm = normalize_headers(headers)
    body_norm = normalize_body(body)

    # Build fingerprint components
    components = [
        method_norm,
        base_url,
        sorted_query,
        json.dumps(headers_norm, separators=(",", ":"), sort_keys=True),
        body_norm.decode("utf-8") if body_norm else "",
        credential_ref or "",
    ]

    # Join with delimiter that won't appear in components
    fingerprint_input = "|".join(components)

    # Compute SHA-256
    return hashlib.sha256(fingerprint_input.encode("utf-8")).hexdigest()


def generate_idempotency_key(
    policy: HTTPIdempotencyPolicy,
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | str | None,
    credential_ref: str | None = None,
    custom_key: str | None = None,
) -> str:
    """
    Generate idempotency key based on policy.

    Args:
        policy: Idempotency policy configuration
        method: HTTP method
        url: Request URL
        headers: Request headers
        body: Request body
        credential_ref: Credential reference
        custom_key: Custom key when key_generation=CUSTOM

    Returns:
        Generated idempotency key

    Raises:
        ValueError: If CUSTOM generation requested but no custom_key provided
    """
    if policy.key_generation == KeyGeneration.CUSTOM:
        if not custom_key:
            raise ValueError("custom_key required when key_generation=CUSTOM")
        return custom_key

    # AUTO generation: use fingerprint as key
    fingerprint = compute_fingerprint(method, url, headers, body, credential_ref)
    return f"idemp-{fingerprint[:32]}"


# Re-export for convenience
from flowengine.integrations.idempotency.models import KeyGeneration