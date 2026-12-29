from urllib.parse import urljoin

import httpx
import trafilatura

from backend.core.url_safety import validate_public_url
from backend.ingestion.parsers.base import BaseParser, ParsedPage

_MAX_REDIRECTS = 5
_MAX_BYTES = 10 * 1024 * 1024


def _fetch(url: str) -> bytes:
    """GET a public URL, re-validating every redirect hop."""
    with httpx.Client(timeout=30, follow_redirects=False, headers={"User-Agent": "Mozilla/5.0 (compatible; VerityBot)"}) as client:
        for _ in range(_MAX_REDIRECTS + 1):
            validate_public_url(url)
            with client.stream("GET", url) as resp:
                if resp.is_redirect:
                    url = urljoin(url, resp.headers["location"])
                    continue
                resp.raise_for_status()
                body = bytearray()
                for block in resp.iter_bytes():
                    body.extend(block)
                    if len(body) > _MAX_BYTES:
                        raise ValueError("Page is too large to ingest")
                return bytes(body)
    raise ValueError("Too many redirects")


class WebParser(BaseParser):
    def parse(self, source: str) -> list[ParsedPage]:
        text = trafilatura.extract(_fetch(source), include_comments=False, include_tables=True)
        if not text:
            raise ValueError(f"Could not extract text from URL: {source}")
        return [ParsedPage(text=text.strip(), page_number=None)]
