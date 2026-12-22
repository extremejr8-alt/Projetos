from __future__ import annotations

import asyncio
import ssl
import socket
import typing
from typing import Any, Iterable

import anyio
import anyio.abc
from httpcore import Origin
from httpcore._backends.base import (
    AsyncNetworkBackend,
    AsyncNetworkStream,
    SOCKET_OPTION,
)
from httpcore._exceptions import ConnectError, ConnectTimeout

from flowengine.integrations.http.exceptions import (
    ConnectionError,
    ConnectionTimeoutError,
    DNSResolutionError,
    DNSTimeoutError,
    SSRFBlockedError,
    TLSError,
)
from flowengine.integrations.http.ssrf import (
    is_private_ip,
    resolve_host_async,
    validate_ips,
)
from flowengine.integrations.http.stream import ValidatedStream


class ValidatedBackend(AsyncNetworkBackend):
    """
    Custom httpcore network backend with DNS validation and IP pinning.
    
    This backend:
    1. Receives the original hostname from httpcore
    2. Resolves all IPv4/IPv6 addresses
    3. Validates all addresses against SSRF policy
    4. Rejects the entire resolution if any address is blocked
    5. Connects directly to a validated IP (no second DNS resolution)
    6. Preserves original hostname for SNI and TLS verification
    """
    
    def __init__(
        self,
        *,
        allow_private_ips: bool = False,
        dns_timeout: float = 5.0,
        socket_options: Iterable[SOCKET_OPTION] | None = None,
    ) -> None:
        self._allow_private_ips = allow_private_ips
        self._dns_timeout = dns_timeout
        self._socket_options = list(socket_options) if socket_options else []
    
    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[SOCKET_OPTION] | None = None,
    ) -> AsyncNetworkStream:
        """
        Connect to host with DNS validation.
        
        Args:
            host: Original hostname (e.g., "example.com")
            port: Port number
            timeout: Connection timeout
            local_address: Local bind address
            socket_options: Socket options from httpcore pool
            
        Returns:
            AsyncNetworkStream connected to validated IP
            
        Raises:
            SSRFBlockedError: If any resolved IP is private/internal
            ConnectionTimeoutError: If connection times out
            ConnectionError: If connection fails
        """
        # Step 1: Resolve ALL IPs for the hostname
        try:
            resolved = await resolve_host_async(host, port, timeout=self._dns_timeout)
        except (DNSResolutionError, DNSTimeoutError):
            raise
        except Exception as e:
            raise DNSResolutionError(
                f"Unexpected error resolving {host}:{port}: {e}",
                hostname=host,
            ) from e
        
        ips = [ip for ip, _ in resolved]
        
        # Step 2: Validate ALL IPs (reject entire set if any is forbidden)
        try:
            validated_ips = validate_ips(ips, allow_private=self._allow_private_ips)
        except SSRFBlockedError:
            raise
        
        # Step 3: Try connecting to validated IPs with fallback
        last_error: Exception | None = None
        
        for target_ip in validated_ips:
            try:
                stream = await self._connect_to_ip(
                    target_ip=target_ip,
                    port=port,
                    original_host=host,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
                return stream
            except (ConnectionTimeoutError, ConnectionError) as e:
                last_error = e
                # Try next IP
                continue
        
        # All IPs failed
        if last_error:
            raise last_error
        raise ConnectionError(
            f"Failed to connect to any validated IP for {host}:{port}",
            host=host,
            port=port,
        )
    
    async def _connect_to_ip(
        self,
        *,
        target_ip: str,
        port: int,
        original_host: str,
        timeout: float | None,
        local_address: str | None,
        socket_options: Iterable[SOCKET_OPTION] | None,
    ) -> AsyncNetworkStream:
        """Connect directly to a validated IP address."""
        # Prepare socket options
        all_socket_options = list(self._socket_options)
        if socket_options:
            all_socket_options.extend(socket_options)
        
        try:
            # Connect directly to IP (anyio accepts IP as remote_host)
            # Apply connection timeout using anyio's timeout mechanism
            if timeout is not None:
                with anyio.move_on_after(timeout) as cancel_scope:
                    stream = await anyio.connect_tcp(
                        remote_host=target_ip,
                        remote_port=port,
                        local_host=local_address,
                    )
                if cancel_scope.cancelled_caught:
                    raise ConnectionTimeoutError(
                        f"Connection to {target_ip}:{port} timed out",
                        host=target_ip,
                        port=port,
                        timeout=timeout,
                    )
            else:
                stream = await anyio.connect_tcp(
                    remote_host=target_ip,
                    remote_port=port,
                    local_host=local_address,
                )
            
            # Apply socket options after connection
            raw_socket = stream.extra(anyio.abc.SocketAttribute.raw_socket)
            if raw_socket:
                for option in all_socket_options:
                    try:
                        raw_socket.setsockopt(*option)
                    except Exception:
                        # Ignore socket option errors
                        pass
            
            # Return wrapper preserving original hostname for SNI
            return ValidatedStream(stream, target_ip, original_host)
            
        except TimeoutError as e:
            raise ConnectionTimeoutError(
                f"Connection to {target_ip}:{port} timed out",
                host=target_ip,
                port=port,
                timeout=timeout,
            ) from e
        except OSError as e:
            raise ConnectionError(
                f"Connection to {target_ip}:{port} failed: {e}",
                host=target_ip,
                port=port,
            ) from e
    
    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[SOCKET_OPTION] | None = None,
    ) -> AsyncNetworkStream:
        # Not supported in this implementation
        raise NotImplementedError("Unix sockets not supported")
    
    async def sleep(self, seconds: float) -> None:
        await anyio.sleep(seconds)


def create_validated_backend(
    *,
    allow_private_ips: bool = False,
    dns_timeout: float = 5.0,
    socket_options: Iterable[SOCKET_OPTION] | None = None,
) -> ValidatedBackend:
    """Factory function to create a validated backend."""
    return ValidatedBackend(
        allow_private_ips=allow_private_ips,
        dns_timeout=dns_timeout,
        socket_options=socket_options,
    )