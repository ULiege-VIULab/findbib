"""Calls to other servers: every request of findbib to another server (doi.org,
Crossref, publishers, the downloads of the libraries, headless Chrome) asks
:func:`allowed` first.  When it answers no, the request is not sent and
:class:`Offline` is raised: findbib answers from the local files only."""
from __future__ import annotations

from urllib.parse import urlsplit

import requests


class Offline(requests.ConnectionError):
    """A request to another server that findbib did not send."""


def allowed() -> bool:
    """True when findbib may send requests to other servers."""
    return True


def check(url: str) -> None:
    """Raise :class:`Offline` unless a request of *url* may be sent."""
    if not allowed():
        host = urlsplit(url).hostname or url
        raise Offline(f"findbib sends no request to other servers here ({host}): "
                      "only the local files are searched")
