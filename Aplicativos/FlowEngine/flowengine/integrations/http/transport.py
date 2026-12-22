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
from flowengine.integrations.http.exceptions import (
    ConnectionError,
    ConnectionTimeoutError,
    HTTPClientClosedError,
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
        follow_redirects: bool = False,  # Disabled: redirect handling is done at client level
        max_redirects: int = 10,        # Ignored: redirect handling is done at client level
        max_body_size: int = 10_485_760,
        stream: bool = False,
        protected_headers: set[str] | None = None,  # Ignored: redirect handling is done at client level
    ) -> Response:
        """
        Execute an HTTP request.

        Redirect handling is performed at the HTTPClient level, not here.
        The follow_redirects, max_redirects, and protected_headers parameters
        are accepted for compatibility but ignored.

        Args:
            method: HTTP method
            url: Request URL
            headers: Request headers
            params: Query parameters
            json: JSON body
            data: Form/data body
            timeout: Timeout configuration
            follow_redirects: Ignored (kept for compatibility)
            max_redirects: Ignored (kept for compatibility)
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

        # Build and send request
        request = self._build_request(
            method=method,
            url=url,
            headers=headers,
            params=params,
            json=json,
            data=data,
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