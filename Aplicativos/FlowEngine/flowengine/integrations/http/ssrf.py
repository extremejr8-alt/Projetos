from __future__ import annotations

import ipaddress
import socket
from typing import Iterable

from flowengine.integrations.http.exceptions import SSRFBlockedError


# CIDR ranges considered private/internal and blocked by default
PRIVATE_IPV4_RANGES = [
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
    ipaddress.IPv4Network("127.0.0.0/8"),
    ipaddress.IPv4Network("169.254.0.0/16"),
    ipaddress.IPv4Network("0.0.0.0/8"),
    ipaddress.IPv4Network("224.0.0.0/4"),
    ipaddress.IPv4Network("240.0.0.0/4"),
]

PRIVATE_IPV6_RANGES = [
    ipaddress.IPv6Network("::1/128"),
    ipaddress.IPv6Network("fe80::/10"),
    ipaddress.IPv6Network("fc00::/7"),
    ipaddress.IPv6Network("ff00::/8"),
    ipaddress.IPv6Network("::/128"),
    ipaddress.IPv6Network("::ffff:0:0/96"),  # IPv4-mapped IPv6
    ipaddress.IPv6Network("2001:db8::/32"),  # Documentation
    ipaddress.IPv6Network("2001:10::/28"),  # ORCHID
    ipaddress.IPv6Network("2001:20::/28"),  # ORCHIDv2
    ipaddress.IPv6Network("64:ff9b::/96"),  # IPv4/IPv6 translation (RFC 6052)
    ipaddress.IPv6Network("100::/64"),       # Discard prefix (RFC 6666)
    ipaddress.IPv6Network("2002::/16"),      # 6to4 (RFC 3056)
]


def is_private_ipv4(ip: str) -> bool:
    """Check if an IPv4 address is private/internal."""
    try:
        ip_obj = ipaddress.IPv4Address(ip)
    except ValueError:
        return True  # Invalid IP, treat as private

    return any(ip_obj in network for network in PRIVATE_IPV4_RANGES)


def is_private_ipv6(ip: str) -> bool:
    """Check if an IPv6 address is private/internal."""
    try:
        ip_obj = ipaddress.IPv6Address(ip)
    except ValueError:
        return True  # Invalid IP, treat as private

    # Check for zone ID (e.g., fe80::1%eth0)
    if "%" in ip:
        return True

    # Check for IPv4-mapped IPv6
    if ip_obj.ipv4_mapped:
        return is_private_ipv4(str(ip_obj.ipv4_mapped))

    return any(ip_obj in network for network in PRIVATE_IPV6_RANGES)


def is_private_ip(ip: str) -> bool:
    """Check if an IP address (IPv4 or IPv6) is private/internal."""
    # Try IPv4 first
    try:
        ipaddress.IPv4Address(ip)
        return is_private_ipv4(ip)
    except ValueError:
        pass

    # Try IPv6
    try:
        ipaddress.IPv6Address(ip)
        return is_private_ipv6(ip)
    except ValueError:
        pass

    # Invalid IP format
    return True


def validate_ips(ips: Iterable[str], allow_private: bool = False) -> list[str]:
    """
    Validate all IPs in a resolved set.

    Rejects the entire set if ANY IP is private/internal (conservative policy).

    Args:
        ips: Iterable of IP addresses as strings
        allow_private: If True, allow private IPs (admin override only)

    Returns:
        List of validated IP addresses

    Raises:
        SSRFBlockedError: If any IP is blocked or no valid IPs
    """
    ip_list = list(ips)

    if not ip_list:
        raise SSRFBlockedError("No IP addresses resolved")

    blocked = []
    validated = []

    for ip in ip_list:
        if not allow_private and is_private_ip(ip):
            blocked.append(ip)
        else:
            validated.append(ip)

    if blocked:
        raise SSRFBlockedError(
            f"Blocked private/internal IPs: {', '.join(blocked)}",
            blocked_ips=blocked,
        )

    if not validated:
        raise SSRFBlockedError("No valid IP addresses after validation")

    return validated


async def resolve_host_async(
    host: str,
    port: int,
    timeout: float | None = None,
) -> list[tuple[str, int]]:
    """
    Resolve hostname to all IPv4/IPv6 addresses asynchronously.

    Uses thread pool to avoid blocking the event loop.

    Args:
        host: Hostname to resolve
        port: Port number
        timeout: Optional timeout for resolution

    Returns:
        List of (ip, port) tuples

    Raises:
        DNSResolutionError: If resolution fails
        DNSTimeoutError: If resolution times out
    """
    import asyncio
    from flowengine.integrations.http.exceptions import DNSResolutionError, DNSTimeoutError

    loop = asyncio.get_event_loop()

    def _resolve() -> list[tuple[str, int]]:
        infos = socket.getaddrinfo(
            host,
            port,
            socket.AF_UNSPEC,
            socket.SOCK_STREAM,
        )
        results = []
        for family, _, _, _, sockaddr in infos:
            ip = sockaddr[0]
            # Remove zone ID from IPv6 if present
            if "%" in ip:
                ip = ip.split("%")[0]
            results.append((ip, port))
        return results

    try:
        if timeout:
            return await asyncio.wait_for(
                loop.run_in_executor(None, _resolve),
                timeout=timeout,
            )
        else:
            return await loop.run_in_executor(None, _resolve)
    except asyncio.TimeoutError as e:
        raise DNSTimeoutError(
            f"DNS resolution timed out for {host}:{port}",
            hostname=host,
            timeout=timeout,
        ) from e
    except socket.gaierror as e:
        raise DNSResolutionError(
            f"DNS resolution failed for {host}:{port}: {e}",
            hostname=host,
        ) from e
    except Exception as e:
        raise DNSResolutionError(
            f"Unexpected error resolving {host}:{port}: {e}",
            hostname=host,
        ) from e