import ipaddress
import socket
from urllib.parse import urlparse

from src.core.config import settings


def _is_restricted_ip(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
        return ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_reserved
    except ValueError:
        return True


def validate_url_security(url: str) -> bool:
    """Validate an external URL against SSRF/LFI threats."""
    if not url or not isinstance(url, str):
        return False

    try:
        parsed = urlparse(url)
        scheme = parsed.scheme.lower()

        # LFI guard: file:// is only tolerated for local fixture testing
        # in the development environment, never in production.
        if scheme == "file":
            return settings.environment == "development"

        if scheme not in ("http", "https"):
            return False

        hostname = parsed.hostname
        if not hostname:
            return False

        ip_str = socket.gethostbyname(hostname)
        return not _is_restricted_ip(ip_str)

    except (socket.gaierror, socket.herror, TypeError, OSError):
        return False


def validate_hls_manifest_urls(urls: list[str]) -> bool:
    """Validate a list of HLS sub-segment URLs against SSRF threats."""
    for url in urls:
        if not validate_url_security(url):
            return False
    return True
