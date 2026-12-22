from __future__ import annotations

import ssl
import typing
from typing import Any

import anyio
import anyio.abc
from httpcore._backends.base import AsyncNetworkStream


class ValidatedStream(AsyncNetworkStream):
    """
    Wrapper around anyio ByteStream that tracks connected IP
    and preserves original hostname for TLS/SNI.
    """

    def __init__(
        self,
        stream: anyio.abc.ByteStream,
        connected_ip: str,
        original_host: str,
    ) -> None:
        self._stream = stream
        self._connected_ip = connected_ip
        self._original_host = original_host

    async def read(
        self,
        max_bytes: int,
        timeout: float | None = None,
    ) -> bytes:
        try:
            if timeout is not None:
                with anyio.move_on_after(timeout) as cancel_scope:
                    return await self._stream.receive(max_bytes=max_bytes)
                if cancel_scope.cancelled_caught:
                    from flowengine.integrations.http.exceptions import ReadTimeoutError
                    raise ReadTimeoutError(
                        f"Read timed out after {timeout}s",
                        timeout=timeout,
                    )
            return await self._stream.receive(max_bytes=max_bytes)
        except anyio.ClosedResourceError:
            return b""
        except anyio.EndOfStream:
            return b""

    async def write(
        self,
        buffer: bytes,
        timeout: float | None = None,
    ) -> None:
        if not buffer:
            return
        try:
            if timeout is not None:
                with anyio.move_on_after(timeout) as cancel_scope:
                    await self._stream.send(buffer)
                if cancel_scope.cancelled_caught:
                    from flowengine.integrations.http.exceptions import WriteTimeoutError
                    raise WriteTimeoutError(
                        f"Write timed out after {timeout}s",
                        timeout=timeout,
                    )
            else:
                await self._stream.send(buffer)
        except anyio.ClosedResourceError as e:
            from flowengine.integrations.http.exceptions import ConnectionError
            raise ConnectionError("Stream closed") from e

    async def aclose(self) -> None:
        await self._stream.aclose()

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> AsyncNetworkStream:
        """
        Wrap stream with TLS.

        Uses original_host for SNI if server_hostname not explicitly provided.
        This ensures TLS verification uses the original hostname, not the IP.
        """
        # Use original_host for SNI if not explicitly provided by caller
        # httpcore passes the origin host as server_hostname
        sni_hostname = server_hostname or self._original_host

        try:
            # Apply TLS handshake timeout using anyio's timeout mechanism
            if timeout is not None:
                with anyio.move_on_after(timeout) as cancel_scope:
                    tls_stream = await anyio.streams.tls.TLSStream.wrap(
                        self._stream,
                        ssl_context=ssl_context,
                        hostname=sni_hostname,
                        standard_compatible=False,
                        server_side=False,
                    )
                if cancel_scope.cancelled_caught:
                    raise TLSError(
                        f"TLS handshake timed out after {timeout}s for {sni_hostname}",
                        hostname=sni_hostname,
                    )
            else:
                tls_stream = await anyio.streams.tls.TLSStream.wrap(
                    self._stream,
                    ssl_context=ssl_context,
                    hostname=sni_hostname,
                    standard_compatible=False,
                    server_side=False,
                )
        except ssl.SSLError as e:
            raise TLSError(
                f"TLS handshake failed for {sni_hostname}: {e}",
                hostname=sni_hostname,
            ) from e
        except Exception as e:
            raise TLSError(
                f"Unexpected TLS error for {sni_hostname}: {e}",
                hostname=sni_hostname,
            ) from e

        return ValidatedStream(tls_stream, self._connected_ip, self._original_host)

    def get_extra_info(self, info: str) -> Any:
        """Get extra information from the underlying stream."""
        # Custom info keys
        if info == "connected_ip":
            return self._connected_ip
        if info == "original_host":
            return self._original_host

        # Delegate to anyio stream
        if info == "ssl_object":
            return self._stream.extra(anyio.streams.tls.TLSAttribute.ssl_object, None)
        if info == "client_addr":
            return self._stream.extra(anyio.abc.SocketAttribute.local_address, None)
        if info == "server_addr":
            return self._stream.extra(anyio.abc.SocketAttribute.remote_address, None)
        if info == "socket":
            return self._stream.extra(anyio.abc.SocketAttribute.raw_socket, None)
        if info == "is_readable":
            sock = self._stream.extra(anyio.abc.SocketAttribute.raw_socket, None)
            if sock is not None:
                try:
                    return sock.fileno() != -1
                except Exception:
                    return None
            return None

        return self._stream.extra(info, None)

    def __repr__(self) -> str:
        return (
            f"ValidatedStream(ip={self._connected_ip}, host={self._original_host})"
        )


class ConnectionError(Exception):
    """Stream connection error."""
    pass


class TLSError(Exception):
    """TLS error."""
    pass