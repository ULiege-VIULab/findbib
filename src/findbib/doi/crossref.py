"""Crossref REST API (https://api.crossref.org/works/{doi}), one cached call per DOI."""
from __future__ import annotations

from typing import Dict, Optional


from .log import debug
from .record import current, http_get
from .settings import settings


# Cache of raw CrossRef ``message`` dicts, keyed by DOI, shared by every
# helper below that needs a piece of the same record (event location, work
# type, ...) so a given DOI is only ever fetched from CrossRef once per run.
_CROSSREF_WORK_CACHE: Dict[str, Optional[dict]] = {}


def crossref_work(doi: str, optional: bool = False) -> Optional[dict]:
    """Return the CrossRef ``message`` dict for *doi*, or ``None`` on failure.

    Results are cached per *doi* (for one lookup if it is recorded,
    otherwise for the lifetime of the process), since
    several independent helpers (event location, work type, ...) each need
    a different field off the same CrossRef record and CrossRef rate-limits
    aggressively (see feedback memory: keep calls sequential and minimal).
    """
    # While a lookup is recorded or replayed, its own cache is used: the record
    # must contain the answer even if an earlier lookup already fetched it.
    tape = current()
    cache = _CROSSREF_WORK_CACHE if tape is None else tape.crossref
    if doi in cache:
        return cache[doi]
    if optional and tape is not None and tape.replaying and not tape.has(
            f"https://api.crossref.org/works/{doi}"):
        return None       # an older record, made before this lookup was needed

    message: Optional[dict] = None
    try:
        cr = http_get(
            f"https://api.crossref.org/works/{doi}",
            headers={"User-Agent": settings.user_agent(contact=True)},
            timeout=10,
        )
        cr.raise_for_status()
        message = cr.json().get("message")
    except Exception as exc:
        debug(2, f"\tCrossRef work lookup failed: {exc}")
    if len(cache) > 1000:     # long-running server: keep it bounded
        cache.clear()
    cache[doi] = message
    return message


def crossref_event_location(doi: str) -> Optional[str]:
    """Return the CrossRef ``event.location`` string for *doi*, or ``None``.

    IEEE Xplore landing pages are now gated behind an AWS WAF JavaScript
    challenge: a plain ``requests``/``urllib`` fetch of the ``/document/...``
    URL returns an empty challenge shell (``gokuProps`` / ``awsWafCookie...``)
    instead of the real page, which is why the old ``confLoc`` scrape below
    silently stopped finding anything. CrossRef's structured metadata for
    IEEE conference papers exposes the same information directly as
    ``message.event.location`` (e.g. ``"Nanjing, China"``), with no risk of
    being bot-blocked, so it is tried first.
    """
    message = crossref_work(doi)
    if not message:
        return None
    event = message.get("event")
    if event:
        location = (event.get("location") or "").strip()
        if location:
            return location
    return None


def crossref_work_type(doi: str) -> Optional[str]:
    """Return CrossRef's own ``type`` classification for *doi*, or ``None``.

    E.g. ``"proceedings-article"``, ``"journal-article"``, ``"book-chapter"``.

    Used as a fallback in :func:`_normalise_base_entry` when the ``doi.org``
    bibtex content-negotiation endpoint (what :func:`_fetch_raw_bibtex`
    actually calls) mistypes a genuine conference paper as ``@article``.
    Confirmed for ``10.1109/oceans51537.2024.10682154``: CrossRef's raw JSON
    record correctly says ``"type": "proceedings-article"`` with a populated
    ``event``/``container-title``, but the bibtex CrossRef's own citeproc-js
    conversion returns for the same DOI is ``@article`` with a plain
    ``journal`` field (container title "OCEANS 2024 - Singapore", which
    contains neither "Conference" nor "Workshop", so the substring heuristic
    below can't catch it either).
    """
    message = crossref_work(doi)
    if not message:
        return None
    return message.get("type")
