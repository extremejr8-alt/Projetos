from __future__ import annotations

import logging
import time
from typing import Any, AsyncIterator, Optional

import anyio
from flowengine.integrations.credentials import CredentialProvider
from flowengine.integrations.http.credentials import (
    apply_auth_to_headers,
    filter_headers_for_redirect,
    is_same_origin,
    is_scheme_downgrade,
    resolve_credential_auth,
)
from flowengine.integrations.http.exceptions import (
    HTTPClientClosedError,
    HTTPClientError,
    ReadTimeoutError,
    RequestBodyLimitExceededError,
    ResponseBodyLimitExceededError,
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
from flowengine.integrations.http.transport import HTTPTransport


logger = logging.getLogger("flowengine.http")


class HTTPClient:
    """
    Centralized HTTP client for FlowEngine.

    Provides a high-level interface for making HTTP requests with:
    - Credential-based authentication
    - SSRF protection
    - TLS verification
    - Redirect handling
    - Body size limits
    - Timeouts (including total timeout across redirects)
    - Streaming support
    """

    def __init__(
        self,
        config: HTTPClientConfig | None = None,
        credential_provider: CredentialProvider | None = None,
    ) -> None:
        self._config = config or HTTPClientConfig()
        self._credential_provider = credential_provider
        self._transport = HTTPTransport(self._config)
        self._closed = False

    @property
    def config(self) -> HTTPClientConfig:
        return self._config

    @property
    def credential_provider(self) -> CredentialProvider | None:
        return self._credential_provider

    @property
    def is_closed(self) -> bool:
        return self._closed

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        json: Any = None,
        data: Any = None,
        timeout: TimeoutConfig | None = None,
        credential_ref: str | None = None,
        follow_redirects: bool = True,
        max_redirects: int | None = None,
        max_body_size: int | None = None,
        stream: bool = False,
    ) -> HTTPResponse:
        """
        Execute an HTTP request.

        Args:
            method: HTTP method (GET, POST, PUT, PATCH, DELETE, etc.)
            url: Request URL
            headers: Request headers
            params: Query parameters
            json: JSON body
            data: Form/data body
            timeout: Timeout configuration
            credential_ref: Credential reference for authentication (e.g., "api/github")
            follow_redirects: Whether to follow redirects
            max_redirects: Maximum redirect count (uses config default if None)
            max_body_size: Maximum response body size in bytes
            stream: Whether to stream the response body

        Returns:
            HTTPResponse with status, headers, body, and metadata

        Raises:
            Various HTTPClientError subclasses for different failure modes
        """
        if self._closed:
            raise HTTPClientClosedError("HTTP client is closed")

        # Use config defaults
        max_redirects = max_redirects if max_redirects is not None else self._config.max_redirects
        # Validate max_body_size before applying fallback (reject zero/negative explicitly)
        if max_body_size is not None and max_body_size <= 0:
            raise ValueError("max_body_size must be positive")
        max_body_size = max_body_size or self._config.max_body_size
        timeout = timeout or self._config.default_timeout
        headers = headers or {}

        # Resolve authentication if credential_ref provided
        auth: AuthConfig | None = None
        protected_headers_from_cred: set[str] = set()
        if credential_ref:
            if not self._credential_provider:
                raise HTTPClientError(
                    "Credential provider not configured",
                    details={"credential_ref": credential_ref},
                )
            auth = resolve_credential_auth(self._credential_provider, credential_ref)

            # Apply auth to headers (credential headers are protected)
            headers = apply_auth_to_headers(headers, auth)
            protected_headers_from_cred.update(auth.protected_headers)

        # Also protect common auth headers if they were provided directly in workflow headers
        # This prevents them from being leaked on cross-origin redirects
        COMMON_AUTH_HEADERS = {
            "authorization", "x-api-key", "proxy-authorization",
            "cookie", "set-cookie", "x-csrf-token", "x-xsrf-token"
        }
        for h in headers:
            if h.lower() in COMMON_AUTH_HEADERS:
                protected_headers_from_cred.add(h.lower())

        request_id = f"req_{int(time.time() * 1000)}_{id(self)}"
        start_time = time.monotonic()

        # Track redirect state
        redirect_count = 0
        current_url = url
        current_method = method.upper()
        current_headers = dict(headers)
        current_json = json
        current_data = data
        original_url = url

        logger.debug(
            "HTTP request: %s %s (credential_ref=%s, request_id=%s)",
            current_method,
            current_url,
            credential_ref,
            request_id,
        )

        # Total timeout applies to the entire request lifecycle including redirects
        total_timeout = timeout.total

        async def _execute_with_total_timeout() -> HTTPResponse:
            nonlocal redirect_count, current_url, current_method, current_headers, current_json, current_data

            while True:
                # Check body size limit for request
                self._check_request_body_limit(current_json, current_data, max_body_size)

                try:
                    response = await self._transport.request(
                        method=current_method,
                        url=current_url,
                        headers=current_headers,
                        params=params,
                        json=current_json,
                        data=current_data,
                        timeout=timeout,
                        follow_redirects=False,  # We handle redirects manually
                        max_redirects=0,
                        max_body_size=max_body_size,
                        stream=stream,
                    )
                except HTTPClientError:
                    raise
                except Exception as e:
                    logger.error("HTTP request failed: %s %s - %s", current_method, current_url, e)
                    raise

                # Check for redirect
                is_redirect = response.status in (301, 302, 303, 307, 308)

                if is_redirect and redirect_count < max_redirects:
                    location = None
                    for k, v in response.headers:
                        if k.lower() == b"location":
                            location = v.decode()
                            break

                    if not location:
                        # No location header, return response
                        break

                    # Resolve redirect URL
                    import urllib.parse
                    next_url = urllib.parse.urljoin(current_url, location)

                    # Security checks for redirect
                    same_origin = is_same_origin(current_url, next_url)
                    scheme_downgrade = is_scheme_downgrade(current_url, next_url)

                    # Cross-origin or scheme downgrade with credentials is not allowed
                    if auth and (not same_origin or scheme_downgrade):
                        # Read and close response with limit, using cancel shield for cleanup
                        try:
                            await self._read_response_limited(response, max_body_size)
                        finally:
                            with anyio.CancelScope(shield=True):
                                await response.aclose()

                        from flowengine.integrations.http.exceptions import (
                            CrossOriginRedirectError,
                            HTTPSToHTTPDowngradeError,
                        )
                        if scheme_downgrade:
                            raise HTTPSToHTTPDowngradeError(
                                "HTTPS to HTTP redirect blocked: credentials present",
                                redirect_count=redirect_count + 1,
                                location=next_url,
                            )
                        else:
                            raise CrossOriginRedirectError(
                                "Cross-origin redirect blocked: credentials present",
                                redirect_count=redirect_count + 1,
                                location=next_url,
                            )

                    # Prepare for next hop
                    redirect_count += 1

                    # 301, 302, 303 -> convert to GET (per RFC 7231)
                    if response.status in (301, 302, 303):
                        current_method = "GET"
                        current_json = None
                        current_data = None

                    # Filter headers for redirect
                    current_headers = filter_headers_for_redirect(
                        headers=current_headers,
                        auth=auth,
                        same_origin=same_origin,
                        scheme_downgrade=scheme_downgrade,
                        protected_headers=protected_headers_from_cred,
                    )

                    # Read and close current response to release connection (with limit)
                    # Use try/finally with cancel shield to ensure response is always closed
                    try:
                        await self._read_response_limited(response, max_body_size)
                    finally:
                        with anyio.CancelScope(shield=True):
                            await response.aclose()

                    current_url = next_url
                    continue

                # Not a redirect or max redirects reached
                if is_redirect and redirect_count >= max_redirects:
                    from flowengine.integrations.http.exceptions import MaxRedirectsExceededError
                    try:
                        await self._read_response_limited(response, max_body_size)
                    finally:
                        with anyio.CancelScope(shield=True):
                            await response.aclose()
                    raise MaxRedirectsExceededError(
                        f"Maximum redirects ({max_redirects}) exceeded",
                        redirect_count=redirect_count,
                        max_redirects=max_redirects,
                    )

                # Process final response
                break

            # Read response body with size limit
            content_type = ""
            for k, v in response.headers:
                if k.lower() == b"content-type":
                    content_type = v.decode()
                    break

            elapsed_ms = int((time.monotonic() - start_time) * 1000)

            if stream:
                # For streaming, return a wrapper that enforces limit and total timeout during iteration
                body = StreamingBody(
                    response,
                    max_body_size,
                    total_timeout=total_timeout,
                    start_time=start_time,
                )
            else:
                # Read full body with incremental limit enforcement
                try:
                    body_bytes = await self._read_response_bytes_limited(response, max_body_size)

                    # Parse body based on content type
                    body = self._parse_body(body_bytes, content_type)
                finally:
                    with anyio.CancelScope(shield=True):
                        await response.aclose()

            # Build final response
            final_headers = {k.decode(): v.decode() for k, v in response.headers}

            http_response = HTTPResponse(
                status_code=response.status,
                headers=final_headers,
                body=body,
                elapsed_ms=elapsed_ms,
                request_id=request_id,
                final_url=current_url,
                redirect_count=redirect_count,
            )

            logger.debug(
                "HTTP response: %s %s -> %d (%dms, %d redirects)",
                method,
                original_url,
                http_response.status_code,
                elapsed_ms,
                redirect_count,
            )

            return http_response

        # Apply total timeout if configured
        if total_timeout is not None:
            try:
                with anyio.move_on_after(total_timeout) as cancel_scope:
                    return await _execute_with_total_timeout()
                if cancel_scope.cancelled_caught:
                    raise TotalTimeoutError(
                        f"Total request timeout exceeded ({total_timeout}s)",
                        timeout=total_timeout,
                    )
            except TotalTimeoutError:
                raise
            except anyio.get_cancelled_exc_class():
                raise TotalTimeoutError(
                    f"Total request timeout exceeded ({total_timeout}s)",
                    timeout=total_timeout,
                )
        else:
            return await _execute_with_total_timeout()

    def _check_request_body_limit(self, json_data: Any, data: Any, max_body_size: int) -> None:
        """Check request body size limit for explicitly supported types."""
        if json_data is not None:
            import json as json_module
            body_bytes = json_module.dumps(json_data, separators=(",", ":"), ensure_ascii=False).encode()
            if len(body_bytes) > max_body_size:
                raise RequestBodyLimitExceededError(
                    f"Request body exceeds limit of {max_body_size} bytes",
                    limit=max_body_size,
                )
        elif data is not None:
            body_bytes = self._encode_request_body(data)
            if len(body_bytes) > max_body_size:
                raise RequestBodyLimitExceededError(
                    f"Request body exceeds limit of {max_body_size} bytes",
                    limit=max_body_size,
                )

    def _encode_request_body(self, data: Any) -> bytes:
        """Encode request body for explicitly supported types.

        Supported types:
        - bytes: used as-is
        - str: encoded as UTF-8
        - dict: encoded as application/x-www-form-urlencoded

        Raises:
            TypeError: If data type is not explicitly supported
        """
        if isinstance(data, bytes):
            return data
        elif isinstance(data, str):
            return data.encode()
        elif isinstance(data, dict):
            import urllib.parse
            return urllib.parse.urlencode(data, doseq=True).encode()
        else:
            raise TypeError(
                f"Unsupported request body type: {type(data).__name__}. "
                f"Supported types: bytes, str, dict (form data). "
                f"Use json parameter for JSON payloads."
            )

    async def _read_response_bytes_limited(self, response: Any, max_body_size: int) -> bytes:
        """Read response body with incremental size limit enforcement."""
        chunks = []
        bytes_read = 0
        async for chunk in response.aiter_stream():
            bytes_read += len(chunk)
            if bytes_read > max_body_size:
                await response.aclose()
                raise ResponseBodyLimitExceededError(
                    f"Response body exceeds limit of {max_body_size} bytes",
                    limit=max_body_size,
                    bytes_read=bytes_read,
                )
            chunks.append(chunk)
        return b"".join(chunks)

    async def _read_response_limited(self, response: Any, max_body_size: int) -> None:
        """Read and discard response body with size limit to avoid unbounded memory consumption."""
        bytes_read = 0
        async for chunk in response.aiter_stream():
            bytes_read += len(chunk)
            if bytes_read > max_body_size:
                break

    def _parse_body(self, body_bytes: bytes, content_type: str) -> Any:
        """Parse response body based on content type."""
        content_type_lower = content_type.lower()

        if "application/json" in content_type_lower:
            try:
                import json
                return json.loads(body_bytes.decode("utf-8"))
            except Exception:
                # Return raw bytes if JSON parsing fails
                return body_bytes

        elif "text/" in content_type_lower or "application/xml" in content_type_lower:
            try:
                return body_bytes.decode("utf-8")
            except Exception:
                return body_bytes

        # Default: return bytes
        return body_bytes

    # Convenience methods
    async def get(self, url: str, **kwargs: Any) -> HTTPResponse:
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> HTTPResponse:
        return await self.request("POST", url, **kwargs)

    async def put(self, url: str, **kwargs: Any) -> HTTPResponse:
        return await self.request("PUT", url, **kwargs)

    async def patch(self, url: str, **kwargs: Any) -> HTTPResponse:
        return await self.request("PATCH", url, **kwargs)

    async def delete(self, url: str, **kwargs: Any) -> HTTPResponse:
        return await self.request("DELETE", url, **kwargs)

    async def head(self, url: str, **kwargs: Any) -> HTTPResponse:
        return await self.request("HEAD", url, **kwargs)

    async def options(self, url: str, **kwargs: Any) -> HTTPResponse:
        return await self.request("OPTIONS", url, **kwargs)

    async def aclose(self) -> None:
        """Close the client and release all resources."""
        if not self._closed:
            await self._transport.aclose()
            self._closed = True

    async def __aenter__(self) -> HTTPClient:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()


class StreamingBody:
    """Streaming response body with size limit and total timeout enforcement."""

    def __init__(
        self,
        response: Any,
        max_body_size: int,
        total_timeout: float | None = None,
        start_time: float | None = None,
    ) -> None:
        self._response = response
        self._max_body_size = max_body_size
        self._bytes_read = 0
        self._closed = False
        self._content_type = ""
        self._total_timeout = total_timeout
        self._start_time = start_time or time.monotonic()
        for k, v in response.headers:
            if k.lower() == b"content-type":
                self._content_type = v.decode()
                break

    def __aiter__(self) -> "StreamingBody":
        # Create the async iterator once
        self._aiter = self._response.aiter_stream()
        return self

    async def __anext__(self) -> bytes:
        if self._closed:
            raise StopAsyncIteration

        # Create iterator lazily if not already created (for mock tests)
        if not hasattr(self, '_aiter') or self._aiter is None:
            self._aiter = self._response.aiter_stream()

        # Apply remaining total timeout to the read operation itself
        if self._total_timeout is not None:
            elapsed = time.monotonic() - self._start_time
            remaining = self._total_timeout - elapsed
            if remaining <= 0:
                self._closed = True
                with anyio.CancelScope(shield=True):
                    await self._response.aclose()
                from flowengine.integrations.http.exceptions import TotalTimeoutError
                raise TotalTimeoutError(
                    f"Total request timeout exceeded ({self._total_timeout}s)",
                    timeout=self._total_timeout,
                )

            try:
                with anyio.move_on_after(remaining) as cancel_scope:
                    chunk = await self._aiter.__anext__()
                if cancel_scope.cancelled_caught:
                    self._closed = True
                    with anyio.CancelScope(shield=True):
                        await self._response.aclose()
                    from flowengine.integrations.http.exceptions import TotalTimeoutError
                    raise TotalTimeoutError(
                        f"Total request timeout exceeded ({self._total_timeout}s)",
                        timeout=self._total_timeout,
                    )
            except StopAsyncIteration:
                self._closed = True
                with anyio.CancelScope(shield=True):
                    await self._response.aclose()
                raise
        else:
            # No total timeout, read normally
            try:
                chunk = await self._aiter.__anext__()
            except StopAsyncIteration:
                self._closed = True
                with anyio.CancelScope(shield=True):
                    await self._response.aclose()
                raise

        if not chunk:
            self._closed = True
            with anyio.CancelScope(shield=True):
                await self._response.aclose()
            raise StopAsyncIteration

        self._bytes_read += len(chunk)
        if self._bytes_read > self._max_body_size:
            self._closed = True
            with anyio.CancelScope(shield=True):
                await self._response.aclose()
            raise ResponseBodyLimitExceededError(
                f"Streaming response exceeds limit of {self._max_body_size} bytes",
                limit=self._max_body_size,
                bytes_read=self._bytes_read,
            )

        return chunk

    def _check_total_timeout(self) -> None:
        """Check if total timeout has been exceeded (for non-streaming paths)."""
        if self._total_timeout is not None:
            elapsed = time.monotonic() - self._start_time
            if elapsed >= self._total_timeout:
                self._closed = True
                from flowengine.integrations.http.exceptions import TotalTimeoutError
                raise TotalTimeoutError(
                    f"Total request timeout exceeded ({self._total_timeout}s)",
                    timeout=self._total_timeout,
                )

    async def aread(self) -> bytes:
        """Read entire body (not recommended for streaming)."""
        chunks = []
        async for chunk in self:
            chunks.append(chunk)
        return b"".join(chunks)

    async def aclose(self) -> None:
        if not self._closed:
            self._closed = True
            with anyio.CancelScope(shield=True):
                await self._response.aclose()

    @property
    def content_type(self) -> str:
        return self._content_type

    @property
    def bytes_read(self) -> int:
        return self._bytes_read