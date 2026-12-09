"""Single entry point: a DOI, a doi.org / arXiv URL or a conference URL -> BibTeX."""
from __future__ import annotations

import re
from typing import List, Optional
from urllib.parse import unquote

from .conferences.iclr import ICLRProceedingsSource
from .conferences.neurips import NeurIPSSource
from .conferences.openreview import OpenReviewSource
from .conferences.jmlr import JMLRSource
from .conferences.pmlr import PMLRSource
from .log import debug
from .pipeline import DoiError, get_entry
from . import github, record

#: Registry of conference handlers. Venue-aware OpenReview links are matched
#: before the broader NeurIPS URL matcher.
CONFERENCE_SOURCES: List[type] = [OpenReviewSource, NeurIPSSource, ICLRProceedingsSource, PMLRSource,
                                   JMLRSource]


def _extract_doi_from_url(text: str) -> Optional[str]:
    """If ``text`` looks like a DOI URL, return just the DOI part.

    Also handles arXiv abstract URLs of the form
    ``https://arxiv.org/abs/<id>`` (with or without a version suffix such
    as ``v2``), converting them to the canonical DataCite DOI
    ``10.48550/arXiv.<id>``.
    """
    # arXiv abstract or PDF URL  →  10.48550/arXiv.<id>
    # Handles both /abs/<id> and /pdf/<id> (with or without a version suffix).
    arxiv_match = re.search(
        r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}(?:v\d+)?|[a-z\-]+/[0-9]{7}(?:v\d+)?)",
        text.strip(),
        re.IGNORECASE,
    )
    if arxiv_match:
        arxiv_id = re.sub(r"v\d+$", "", arxiv_match.group(1))  # strip version
        return f"10.48550/arXiv.{arxiv_id}"

    match = re.search(r"(?:doi\.org/|dx\.doi\.org/)(10\.[^\s]+)", text.strip())
    if match:       # a link copied from a browser: 10.1016/S0167-8655%2896%2900113-4
        return unquote(match.group(1))
    if re.match(r"^10\.\d{3,}/", text.strip()):
        return text.strip()
    return None


def _looks_like_url(text: str) -> bool:
    return text.startswith(("http://", "https://"))


def _dispatch_conference(url: str) -> Optional[str]:
    """Return BibTeX for ``url`` if a registered source handles it, else None."""
    for src_cls in CONFERENCE_SOURCES:
        if src_cls.matches(url):
            debug(2, f"Conference source: {src_cls.name}")
            return src_cls().fetch(url)
    return None


def resolve_input(identifier: str) -> str:
    """Single public entry point: accept a DOI *or* a URL.

    The precedence is:

    1. If the input is (or contains) a DOI, hand it to the classical
       ``get_entry`` pipeline -- behaviour identical to the original script.
    2. Otherwise, if the input is a URL recognised by a registered
       :class:`ConferenceSource`, use that handler.
    3. Anything else is rejected without any request: only a DOI (``10.…``)
       or a doi.org link is ever sent to doi.org.
    """
    identifier = normalise_identifier(identifier)
    return record.run(identifier, _extract_doi_from_url(identifier),
                      lambda: _resolve(identifier))


def _resolve(identifier: str) -> str:
    # Case 1: bare DOI or DOI URL.
    doi = _extract_doi_from_url(identifier)
    if doi is not None:
        return get_entry(doi)

    # Case 2: a GitHub repository, or a URL covered by a conference handler.
    if _looks_like_url(identifier) and github.matches(identifier):
        return github.fetch(identifier)
    if _looks_like_url(identifier):
        bib = _dispatch_conference(identifier)
        if bib is not None:
            return bib

    # Case 3: not a DOI, and no source for this URL: never sent to doi.org.
    raise DoiError("not a DOI (10.…) nor a supported link "
                   "(doi.org, arXiv, GitHub, OpenReview, NeurIPS, ICLR, PMLR, JMLR)")


# ---------------------------------------------------------------------------
# findbib additions (not in doi2bib)
# ---------------------------------------------------------------------------
_ARXIV_BARE_RE = re.compile(r"^(?:arxiv:\s*)?([0-9]{4}\.[0-9]{4,5})(v\d+)?$", re.IGNORECASE)
_DOI_PREFIX_RE = re.compile(r"^doi:\s*", re.IGNORECASE)


def normalise_identifier(text: str) -> str:
    """Accept a few more spellings than doi2bib: ``doi:10.xxx``,
    ``arXiv:2505.19175`` and a bare new-style arXiv id ``2505.19175``."""
    text = _DOI_PREFIX_RE.sub("", text.strip())
    m = _ARXIV_BARE_RE.match(text)
    if m:
        return f"10.48550/arXiv.{m.group(1)}"
    return text


def is_online_identifier(text: str) -> bool:
    """True if *text* is something the DOI pipeline can fetch: a DOI, a
    doi.org or arXiv URL, or a URL handled by a conference source."""
    text = normalise_identifier(text)
    if _extract_doi_from_url(text) is not None:
        return True
    return _looks_like_url(text) and (github.matches(text) or
                                      any(src.matches(text) for src in CONFERENCE_SOURCES))
