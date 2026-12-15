"""Outbound-request hardening (SSRF, DNS rebinding) and API-key hashing.

Every server-side fetch goes through `safe_stream`: the hostname is resolved once,
every resolved address must be globally routable, and the connection is pinned to
that vetted IP (Host header and TLS SNI keep the original name). A second DNS
answer can therefore never redirect the request to an internal address.
"""

import asyncio
import hashlib
import ipaddress
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit, urlunsplit

import httpx

from src.core.config import settings


class UnsafeURLError(ValueError):
    """Raised when a URL is malformed or resolves to a non-public address."""


def hash_api_key(api_key: str) -> str:
    """Keys carry 256 bits of entropy, so a plain SHA-256 is enough (no KDF needed)."""
    return hashlib.sha256(api_key.encode()).hexdigest()


def _is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%", 1)[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    # is_global excludes RFC1918, loopback, link-local, CGNAT (100.64/10), reserved and documentation ranges.
    return addr.is_global and not addr.is_multicast


def is_local_fixture(url: str) -> bool:
    """file:// sources are a development convenience only, never accepted elsewhere."""
    return settings.environment == "development" and urlsplit(url).scheme == "file"


def pin_url(url: str) -> tuple[str, str]:
    """Return (url rewritten to a vetted public IP, original netloc for Host/SNI)."""
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except (ValueError, TypeError) as exc:
        raise UnsafeURLError("Malformed URL") from exc
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise UnsafeURLError("Only credential-free http(s) URLs are accepted")

    try:
        infos = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnsafeURLError("Host does not resolve") from exc
    ips = {info[4][0] for info in infos}
    if not ips or not all(_is_public(ip) for ip in ips):
        raise UnsafeURLError("Host resolves to a non-public address")

    ip = min(ips, key=lambda candidate: ":" in candidate)  # IPv4 first: not every host routes IPv6
    host = f"[{ip}]" if ":" in ip else ip
    return urlunsplit((parts.scheme, f"{host}:{port}", parts.path or "/", parts.query, "")), parts.netloc


def validate_url_security(url: str) -> bool:
    """Cheap gate for the API layer; the worker re-validates at fetch time."""
    if not isinstance(url, str) or not url:
        return False
    if is_local_fixture(url):
        return True
    try:
        pin_url(url)
    except UnsafeURLError:
        return False
    return True


@asynccontextmanager
async def safe_stream(client: httpx.AsyncClient, method: str, url: str, **kwargs) -> AsyncIterator[httpx.Response]:
    """Stream a request to a public host through its pinned IP (redirects are never followed)."""
    pinned, netloc = await asyncio.to_thread(pin_url, url)
    headers = {**kwargs.pop("headers", {}), "Host": netloc}
    sni = urlsplit(url).hostname
    async with client.stream(
        method, pinned, headers=headers, extensions={"sni_hostname": sni}, follow_redirects=False, **kwargs
    ) as response:
        yield response


async def read_capped(response: httpx.Response, limit: int) -> bytes:
    """Read a body without ever buffering more than `limit` bytes."""
    chunks, size = [], 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > limit:
            raise UnsafeURLError(f"Response exceeds {limit} bytes")
        chunks.append(chunk)
    return b"".join(chunks)
