from __future__ import annotations

import anyio
import ssl
import typing
from typing import Any, Iterable

from httpcore import (
    AsyncConnectionPool,
    Origin,
    Request,
    Response,
)
from httpcore._backends.base import SOCKET_OPTION

from flowengine.integrations.http.backend import ValidatedBackend
from flowengine.integrations.http.credentials import filter_headers_for_redirect, is_same_origin, is_scheme_downgrade
from flowengine.integrations.http.exceptions import (
    ConnectionError,
    ConnectionTimeoutError,
    HTTPClientClosedError,
    InvalidHTTPResponseError,
    ReadTimeoutError,
    RequestBodyLimitExceededError,
    TotalTimeoutError,
    WriteTimeoutError,
)
from flowengine.integrations.http.models import HTTPClientConfig, TimeoutConfig
from flowengine.integrations.http.stream import ValidatedStream


class HTTPTransport:
    """
    HTTP transport using httpcore.AsyncConnectionPool with custom validated backend.

    This transport manages the connection pool lifecycle and provides
    a clean interface for executing HTTP requests.
    """

    def __init__(self, config: HTTPClientConfig | None = None) -> None:
        self._config = config or HTTPClientConfig()
        self._pool: AsyncConnectionPool | None = None
        self._closed = False

    def _create_pool(self) -> AsyncConnectionPool:
        """Create the httpcore connection pool with validated backend."""
        backend = ValidatedBackend(
            allow_private_ips=self._config.allow_private_ips,
            dns_timeout=self._config.default_timeout.connect,
        )

        # Create SSL context with full verification
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = True
        ssl_context.verify_mode = ssl.CERT_REQUIRED

        return AsyncConnectionPool(
            network_backend=backend,
            ssl_context=ssl_context,
            max_connections=self._config.max_connections,
            max_keepalive_connections=self._config.max_keepalive_connections,
            keepalive_expiry=self._config.keepalive_expiry,
            http1=True,
            http2=False,
            retries=0,  # We handle retries at a higher level if needed
        )

    @property
    def pool(self) -> AsyncConnectionPool:
        """Get or create the connection pool."""
        if self._pool is None:
            self._pool = self._create_pool()
        return self._pool

    def _build_request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        params: dict[str, Any] | None,
        json: Any,
        data: Any,
        timeout: TimeoutConfig,
        max_body_size: int,
    ) -> Request:
        """Build an httpcore Request with request body size enforcement."""
        # Merge params into URL
        if params:
            from httpcore import URL
            base_url = URL(url)
            # Build query string
            query_parts = []
            for k, v in params.items():
                if isinstance(v, (list, tuple)):
                    for item in v:
                        query_parts.append(f"{k}={item}")
                else:
                    query_parts.append(f"{k}={v}")
            if query_parts:
                target = base_url.target.decode() + "?" + "&".join(query_parts)
                url = str(base_url.copy_with(target=target.encode()))

        # Prepare content and enforce request body limit
        content: bytes | Iterable[bytes] | None = None
        if json is not None:
            import json as json_module
            content = json_module.dumps(json, separators=(",", ":"), ensure_ascii=False).encode()
            if len(content) > max_body_size:
                raise RequestBodyLimitExceededError(
                    f"Request body exceeds limit of {max_body_size} bytes",
                    limit=max_body_size,
                )
            if "content-type" not in {k.lower() for k in headers}:
                headers["Content-Type"] = "application/json"
        elif data is not None:
            if isinstance(data, bytes):
                content = data
            elif isinstance(data, str):
                content = data.encode()
            elif isinstance(data, dict):
                # Form data
                import urllib.parse
                content = urllib.parse.urlencode(data, doseq=True).encode()
                if "content-type" not in {k.lower() for k in headers}:
                    headers["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                raise TypeError(
                    f"Unsupported request body type: {type(data).__name__}. "
                    f"Supported types: bytes, str, dict (form data). "
                    f"Use json parameter for JSON payloads."
                )
            if len(content) > max_body_size:
                raise RequestBodyLimitExceededError(
                    f"Request body exceeds limit of {max_body_size} bytes",
                    limit=max_body_size,
                )

        # Build timeout dict
        timeout_dict = {
            "connect": timeout.connect,
            "read": timeout.read,
            "write": timeout.write,
            "pool": timeout.pool,
        }
        if timeout.total:
            timeout_dict["total"] = timeout.total

        # Ensure Host header is present (required by HTTP/1.1)
        from httpcore import URL
        parsed_url = URL(url)
        if "host" not in {k.lower() for k in headers}:
            headers["Host"] = parsed_url.host.decode()

        return Request(
            method=method.encode(),
            url=url,
            headers=[(k.encode(), v.encode()) for k, v in headers.items()],
            content=content or b"",
            extensions={"timeout": timeout_dict},
        )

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
        follow_redirects: bool = True,
        max_redirects: int = 10,
        max_body_size: int = 10_485_760,
        stream: bool = False,
        protected_headers: set[str] | None = None,
    ) -> Response:
        """
        Execute an HTTP request with optional redirect handling.

        Args:
            method: HTTP method
            url: Request URL
            headers: Request headers
            params: Query parameters
            json: JSON body
            data: Form/data body
            timeout: Timeout configuration
            follow_redirects: Whether to follow redirects
            max_redirects: Maximum redirect count
            max_body_size: Maximum response body size
            stream: Whether to stream the response

        Returns:
            httpcore Response
        """
        if self._closed:
            raise HTTPClientClosedError("HTTP client is closed")

        timeout = timeout or self._config.default_timeout
        headers = headers or {}
        params = params or {}

        redirect_count = 0
        current_url = url
        current_method = method
        current_headers = dict(headers)
        current_json = json
        current_data = data

        while True:
            # Build and send request
            request = self._build_request(
                method=current_method,
                url=current_url,
                headers=current_headers,
                params={},  # Already merged into URL
                json=current_json,
                data=current_data,
                timeout=timeout,
                max_body_size=max_body_size,
            )

            # Apply total timeout if configured (enforces security policy at transport level)
            total_timeout = timeout.total if hasattr(timeout, 'total') else None
            if total_timeout is None and isinstance(timeout, dict):
                total_timeout = timeout.get("total")

            try:
                if total_timeout is not None:
                    with anyio.move_on_after(total_timeout) as cancel_scope:
                        response = await self.pool.handle_async_request(request)
                    if cancel_scope.cancelled_caught:
                        raise TotalTimeoutError(
                            f"Total request timeout exceeded ({total_timeout}s)",
                            timeout=total_timeout,
                        )
                else:
                    response = await self.pool.handle_async_request(request)
            except Exception as e:
                # Convert httpcore exceptions to our exceptions
                from httpcore._exceptions import (
                    ConnectError,
                    ConnectTimeout,
                    ReadTimeout,
                    WriteTimeout,
                    PoolTimeout,
                )
                if isinstance(e, ConnectTimeout):
                    raise ConnectionTimeoutError(
                        f"Connection timed out: {e}",
                    ) from e
                elif isinstance(e, ConnectError):
                    raise ConnectionError(f"Connection failed: {e}") from e
                elif isinstance(e, ReadTimeout):
                    raise ReadTimeoutError(f"Read timed out: {e}") from e
                elif isinstance(e, WriteTimeout):
                    raise WriteTimeoutError(f"Write timed out: {e}") from e
                elif isinstance(e, PoolTimeout):
                    raise ConnectionTimeoutError(f"Pool timeout: {e}") from e
                raise

            # Check for redirect
            if (
                follow_redirects
                and response.status in (301, 302, 303, 307, 308)
                and redirect_count < max_redirects
            ):
                location = None
                for k, v in response.headers:
                    if k.lower() == b"location":
                        location = v.decode()
                        break

                if not location:
                    # No location header, return response as-is
                    return response

                # Resolve redirect URL
                import urllib.parse
                next_url_str = urllib.parse.urljoin(current_url, location)

                # Check cross-origin and scheme downgrade
                same_origin = is_same_origin(current_url, next_url_str)
                scheme_downgrade = is_scheme_downgrade(current_url, next_url_str)

                # Block HTTPS -> HTTP downgrade if there are protected headers to leak
                # (scheme downgrade always leaks credentials if they exist)
                if scheme_downgrade and protected_headers:
                    from flowengine.integrations.http.exceptions import HTTPSToHTTPDowngradeError
                    try:
                        await self._read_response_limited(response, max_body_size)
                    finally:
                        with anyio.CancelScope(shield=True):
                            await response.aclose()
                    raise HTTPSToHTTPDowngradeError(
                        f"HTTPS to HTTP downgrade blocked: {current_url} -> {next_url_str}",
                        location=next_url_str,
                    )

                # Block cross-origin redirects that would leak credentials
                # Only block if there are protected headers that could be leaked
                if not same_origin and protected_headers:
                    from flowengine.integrations.http.exceptions import CrossOriginRedirectError
                    try:
                        await self._read_response_limited(response, max_body_size)
                    finally:
                        with anyio.CancelScope(shield=True):
                            await response.aclose()
                    raise CrossOriginRedirectError(
                        f"Cross-origin redirect blocked: {current_url} -> {next_url_str}",
                        location=next_url_str,
                    )

                # Filter headers for redirect (strip auth headers on cross-origin or scheme downgrade)
                current_headers = filter_headers_for_redirect(
                    headers=current_headers,
                    auth=None,  # Auth handled at client level
                    same_origin=same_origin,
                    scheme_downgrade=scheme_downgrade,
                    protected_headers=protected_headers,
                )

                # Prepare for next hop
                redirect_count += 1

                # 301, 302, 303 -> convert to GET
                if response.status in (301, 302, 303):
                    current_method = "GET"
                    current_json = None
                    current_data = None

                # Read and close current response to release connection
                # Use limited read to avoid unbounded memory consumption
                try:
                    await self._read_response_limited(response, max_body_size)
                finally:
                    with anyio.CancelScope(shield=True):
                        await response.aclose()

                current_url = next_url_str
                continue

            # Not a redirect or max redirects reached
            if follow_redirects and redirect_count >= max_redirects and response.status in (301, 302, 303, 307, 308):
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

            return response

    async def _read_response_limited(self, response: Response, max_body_size: int) -> None:
        """Read response body with size limit to avoid unbounded memory consumption."""
        bytes_read = 0
        async for chunk in response.aiter_stream():
            bytes_read += len(chunk)
            if bytes_read > max_body_size:
                break
        # Response will be closed by caller

    async def aclose(self) -> None:
        """Close the transport and release all connections."""
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None
        self._closed = True

    async def __aenter__(self) -> HTTPTransport:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()

    @property
    def is_closed(self) -> bool:
        return self._closed