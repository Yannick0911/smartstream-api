"""Security Module - Network Defense & SSRF Protection.

Implements strict validation of incoming URLs to block Server-Side Request Forgery
(SSRF) attacks targeting internal, loopback, or private network ranges.
"""

import ipaddress
import socket
from urllib.parse import urlparse


def validate_url_security(url: str) -> bool:
    """Validate an external URL against SSRF threats.

    Args:
        url: The candidate URL string submitted for ingestion.

    Returns:
        bool: True if the URL scheme is HTTP/HTTPS and resolves to a public,
              routable IP address. False if scheme is invalid, resolution fails,
              or IP belongs to private/loopback/reserved subnets.
    """
    if not url or not isinstance(url, str):
        return False

    try:
        parsed = urlparse(url)
        # Scheme must strictly be http or https
        if parsed.scheme.lower() not in ("http", "https"):
            return False

        hostname = parsed.hostname
        if not hostname:
            return False

        # Resolve hostname to IPv4/IPv6 text address
        ip_str = socket.gethostbyname(hostname)
        ip_obj = ipaddress.ip_address(ip_str)

        # Block private, loopback, and reserved addresses
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_reserved:
            return False

        return True
    except (socket.gaierror, socket.herror, ValueError, TypeError, OSError):
        # Any resolution failure or malformed payload is intercepted safely
        return False
