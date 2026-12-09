"""findbib.doi: BibTeX entries from a DOI, an arXiv id or a conference URL.

This subpackage is the refactored doi2bib script
(https://github.com/vandroogenbroeckmarc/doi2bib, commit f89f332 of
26 Nov 2026), split into modules; the output is meant to be identical.

    >>> from findbib.doi import fetch
    >>> result = fetch("10.1109/TIP.2010.2101613")
    >>> print(result.bibtex); print(result.warnings)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from . import record
from .log import collect_warnings
from .pipeline import DoiError
from .resolve import is_online_identifier, normalise_identifier, resolve_input
from .settings import FB_VERSION, settings

__all__ = ["fetch", "FetchResult", "DoiError", "is_online_identifier",
           "normalise_identifier", "resolve_input", "replay", "settings", "FB_VERSION"]


@dataclass
class FetchResult:
    identifier: str
    bibtex: str
    warnings: List[str] = field(default_factory=list)


def fetch(identifier: str) -> FetchResult:
    """Resolve *identifier* online; warnings are returned instead of printed."""
    with collect_warnings() as notes:
        bib = resolve_input(identifier)
    return FetchResult(identifier, bib, list(notes))


def replay(path) -> FetchResult:
    """Rebuild an entry from a recorded lookup (``.json``), without network."""
    with collect_warnings() as notes:
        bib = record.replay(path, resolve_input)
    return FetchResult(record.load_record(path)["identifier"], bib, list(notes))
