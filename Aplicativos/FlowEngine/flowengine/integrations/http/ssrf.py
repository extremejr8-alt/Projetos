from __future__ import annotations

import ipaddress
import socket
from typing import Iterable

from flowengine.integrations.http.exceptions import SSRFBlockedError


# CIDR ranges considered private/internal and blocked by default
# Policy: Block all non-globally-routable addresses by default.
# "allow_private=True" permits globally routable IPs PLUS administrative private ranges
# (RFC 1918, RFC 4193, loopback).
# NEVER allowed: invalid, multicast, unspecified, reserved, benchmark, CGNAT, link-local,
# documentation, transition, or deprecated addresses.

# Administrative private ranges - allowed when allow_private=True
ADMIN_PRIVATE_IPV4_RANGES = [
    ipaddress.IPv4Network("10.0.0.0/8"),           # RFC 1918 - Private
    ipaddress.IPv4Network("172.16.0.0/12"),        # RFC 1918 - Private
    ipaddress.IPv4Network("192.168.0.0/16"),       # RFC 1918 - Private
    ipaddress.IPv4Network("127.0.0.0/8"),          # Loopback
]

ADMIN_PRIVATE_IPV6_RANGES = [
    ipaddress.IPv6Network("::1/128"),              # Loopback
    ipaddress.IPv6Network("fc00::/7"),             # Unique Local (ULA) - RFC 4193
]

# Special/reserved ranges - NEVER allowed, even with allow_private=True
SPECIAL_IPV4_RANGES = [
    ipaddress.IPv4Network("169.254.0.0/16"),       # Link-local (RFC 3927)
    ipaddress.IPv4Network("100.64.0.0/10"),        # CGNAT (RFC 6598)
    ipaddress.IPv4Network("198.18.0.0/15"),        # Benchmark (RFC 2544)
    ipaddress.IPv4Network("0.0.0.0/8"),            # "This network" (RFC 1122)
    ipaddress.IPv4Network("192.0.0.0/24"),         # IANA IPv4 Special Purpose Registry (RFC 6890)
    ipaddress.IPv4Network("192.0.2.0/24"),         # TEST-NET-1, Documentation (RFC 5737)
    ipaddress.IPv4Network("192.88.99.0/24"),       # 6to4 Relay Anycast (RFC 3068, deprecated)
    ipaddress.IPv4Network("198.51.100.0/24"),      # TEST-NET-2, Documentation (RFC 5737)
    ipaddress.IPv4Network("203.0.113.0/24"),       # TEST-NET-3, Documentation (RFC 5737)
    ipaddress.IPv4Network("224.0.0.0/4"),          # Multicast
    ipaddress.IPv4Network("240.0.0.0/4"),          # Reserved / Future use
]

SPECIAL_IPV6_RANGES = [
    ipaddress.IPv6Network("fe80::/10"),            # Link-local
    ipaddress.IPv6Network("ff00::/8"),             # Multicast
    ipaddress.IPv6Network("::/128"),               # Unspecified
    ipaddress.IPv6Network("::ffff:0:0/96"),        # IPv4-mapped IPv6
    ipaddress.IPv6Network("2001:db8::/32"),        # Documentation (RFC 3849)
    ipaddress.IPv6Network("2001:10::/28"),         # ORCHID (RFC 4843)
    ipaddress.IPv6Network("2001:20::/28"),         # ORCHIDv2 (RFC 7343)
    ipaddress.IPv6Network("64:ff9b::/96"),         # IPv4/IPv6 translation (RFC 6052)
    ipaddress.IPv6Network("100::/64"),             # Discard prefix (RFC 6666)
    ipaddress.IPv6Network("2002::/16"),            # 6to4 (RFC 3056, deprecated)
    ipaddress.IPv6Network("fec0::/10"),            # Site-local (RFC 3879, deprecated)
    ipaddress.IPv6Network("3ffe::/16"),            # 6bone (deprecated)
]

# Combined for backward compatibility with is_private_ip (blocks all by default)
PRIVATE_IPV4_RANGES = ADMIN_PRIVATE_IPV4_RANGES + SPECIAL_IPV4_RANGES
PRIVATE_IPV6_RANGES = ADMIN_PRIVATE_IPV6_RANGES + SPECIAL_IPV6_RANGES


def _is_special_ipv4(ip_obj: ipaddress.IPv4Address) -> bool:
    """Check if an IPv4 address is in special/reserved ranges that are never allowed."""
    return any(ip_obj in network for network in SPECIAL_IPV4_RANGES)


def _is_special_ipv6(ip_obj: ipaddress.IPv6Address) -> bool:
    """Check if an IPv6 address is in special/reserved ranges that are never allowed."""
    # Check for zone ID (e.g., fe80::1%eth0) - treat as special
    return any(ip_obj in network for network in SPECIAL_IPV6_RANGES)


def _is_admin_private_ipv4(ip_obj: ipaddress.IPv4Address) -> bool:
    """Check if an IPv4 address is in administrative private ranges (RFC 1918, loopback)."""
    return any(ip_obj in network for network in ADMIN_PRIVATE_IPV4_RANGES)


def _is_admin_private_ipv6(ip_obj: ipaddress.IPv6Address) -> bool:
    """Check if an IPv6 address is in administrative private ranges (RFC 4193, loopback)."""
    return any(ip_obj in network for network in ADMIN_PRIVATE_IPV6_RANGES)


def is_private_ipv4(ip: str) -> bool:
    """Check if an IPv4 address is private/internal (blocks all non-global by default)."""
    try:
        ip_obj = ipaddress.IPv4Address(ip)
    except ValueError:
        return True  # Invalid IP, treat as private

    return any(ip_obj in network for network in PRIVATE_IPV4_RANGES)


def is_private_ipv6(ip: str) -> bool:
    """Check if an IPv6 address is private/internal (blocks all non-global by default)."""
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


def is_admin_private_ipv4(ip: str) -> bool:
    """Check if an IPv4 address is in administrative private ranges (RFC 1918, loopback)."""
    try:
        ip_obj = ipaddress.IPv4Address(ip)
    except ValueError:
        return False

    return _is_admin_private_ipv4(ip_obj)


def is_admin_private_ipv6(ip: str) -> bool:
    """Check if an IPv6 address is in administrative private ranges (RFC 4193, loopback)."""
    try:
        ip_obj = ipaddress.IPv6Address(ip)
    except ValueError:
        return False

    if "%" in ip:
        return False

    # IPv4-mapped IPv6 addresses are NEVER administrative private
    if ip_obj.ipv4_mapped:
        return False

    return _is_admin_private_ipv6(ip_obj)


def is_admin_private_ip(ip: str) -> bool:
    """Check if an IP is in administrative private ranges (allowed with allow_private=True)."""
    try:
        ipaddress.IPv4Address(ip)
        return is_admin_private_ipv4(ip)
    except ValueError:
        pass
    try:
        ipaddress.IPv6Address(ip)
        return is_admin_private_ipv6(ip)
    except ValueError:
        pass
    return False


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


def _is_special_ip(ip: str) -> bool:
    """Check if an IP is in special/reserved ranges that are never allowed."""
    try:
        ip_obj = ipaddress.IPv4Address(ip)
        return _is_special_ipv4(ip_obj)
    except ValueError:
        pass
    try:
        ip_obj = ipaddress.IPv6Address(ip)
        # Check for zone ID
        if "%" in ip:
            return True
        return _is_special_ipv6(ip_obj)
    except ValueError:
        pass
    # Invalid IP format - treat as special
    return True


def _is_globally_routable(ip: str) -> bool:
    """Check if an IP is globally routable using ipaddress.is_global."""
    try:
        ip_obj = ipaddress.IPv4Address(ip)
        return ip_obj.is_global
    except ValueError:
        pass
    try:
        ip_obj = ipaddress.IPv6Address(ip)
        # Zone ID makes it non-global
        if "%" in ip:
            return False
        return ip_obj.is_global
    except ValueError:
        pass
    return False


def validate_ips(ips: Iterable[str], allow_private: bool = False) -> list[str]:
    """
    Validate all IPs in a resolved set.

    Rejects the entire set if ANY IP is blocked (conservative policy).
    
    When allow_private=False (default):
        Only globally routable IPs are allowed.
        All private, loopback, link-local, multicast, unspecified, reserved,
        CGNAT, benchmark, documentation, and transition addresses are blocked.
    
    When allow_private=True:
        Globally routable IPs are allowed.
        Additionally, administrative private ranges are allowed:
        - IPv4: RFC 1918 (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16) and loopback (127.0.0.0/8)
        - IPv6: ULA (fc00::/7) and loopback (::1/128)
        Special/reserved ranges are STILL blocked:
        - Link-local, multicast, unspecified, reserved, CGNAT, benchmark
        - Documentation (TEST-NET, 2001:db8::/32)
        - Transition (6to4, Teredo, etc.)
        - Deprecated (site-local, 6bone)
        - IPv4-mapped IPv6, zone IDs

    Args:
        ips: Iterable of IP addresses as strings
        allow_private: If True, allow administrative private IPs in addition to global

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
        # Special ranges are NEVER allowed
        if _is_special_ip(ip):
            blocked.append(ip)
            continue

        if allow_private:
            # Allow globally routable OR administrative private
            if _is_globally_routable(ip) or is_admin_private_ip(ip):
                validated.append(ip)
            else:
                blocked.append(ip)
        else:
            # Allow only globally routable
            if _is_globally_routable(ip):
                validated.append(ip)
            else:
                blocked.append(ip)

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