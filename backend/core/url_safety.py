"""Guards for user-supplied ingestion URLs.

The ingestion pipeline also accepts local paths (CLI scripts, uploads). The HTTP
API must never pass one through: it would let any account read server files.
"""

import ipaddress
import socket
from urllib.parse import urlsplit


def validate_public_url(url: str) -> str:
    """Return `url` if it is http(s) and resolves only to public addresses.

    Raises ValueError otherwise (local paths, other schemes, loopback,
    private, link-local and other non-global targets).
    """
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Only http:// and https:// URLs can be ingested")

    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as exc:
        raise ValueError(f"Could not resolve host: {parts.hostname}") from exc

    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("URL points to a non-public address")

    return url.strip()
