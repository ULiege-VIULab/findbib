"""HTTP helpers.

Two kinds of requests are made:

* **Public APIs** (doi.org, Crossref, arXiv, OpenReview, DBLP, Nominatim):
  sent with the polite, identifying User-Agent of :meth:`Settings.user_agent`,
  as asked by Crossref's REST API etiquette and by the Nominatim usage policy;
  the user's address (FINDBIB_EMAIL) only to the Crossref REST API and Nominatim.
* **Publisher landing pages** (Springer, IEEE Xplore, SPIE, NeurIPS
  proceedings...): sent with the browser-like headers that doi2bib already
  used, because several publishers block non-browser clients (see the
  BUGFIX note in :func:`get_content`).
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from .record import http_get
from .settings import settings

_SPOOFED_USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/92.0.4515.159 Safari/537.36"
)
SPOOFED_HEADERS: List[Tuple[str, str]] = [
    ('User-Agent',               _SPOOFED_USER_AGENT),
    ('Connection',               'keep-alive'),
    ('Upgrade-Insecure-Requests', '1'),
]


def browser_headers() -> Dict[str, str]:
    return dict(SPOOFED_HEADERS)


def api_headers(**extra: str) -> Dict[str, str]:
    h = {"User-Agent": settings.user_agent()}
    h.update(extra)
    return h


def get_content(url: str) -> str:
    """Download a publisher page *url* and return its decoded body.

    Uses ``requests`` (not ``urllib``) with a browser User-Agent because some
    publishers (Springer, IEEE, etc.) actively block naive HTTP clients.

    BUGFIX (doi2bib): Springer's landing pages started serving a JS "Client
    Challenge" shell (~3 KB, no content) specifically to ``urllib``-based
    requests, even with an identical spoofed User-Agent -- almost certainly a
    TLS/HTTP fingerprint check rather than a header check.  Switching to
    ``requests`` fixed it for every caller of this function.
    """
    resp = http_get(url, headers=browser_headers(), timeout=15)
    resp.raise_for_status()
    return resp.text


def get_api_text(url: str, timeout: float = 15) -> str:
    """Same as :func:`get_content` but with the polite API User-Agent."""
    resp = http_get(url, headers=api_headers(), timeout=timeout)
    resp.raise_for_status()
    return resp.text
