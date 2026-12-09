"""Conferences without DOI: common base class and serialisation."""
from __future__ import annotations

import re
from typing import Dict, List, Optional

import bibtexparser

from ..authors import last_first
from ..formatting import format_as_bibtex
from ..keys import append_venue_to_key
from ..log import debug
from ..matching import use_exact_string
from ..strings import load_strings


class ConferenceSource:
    """Abstract base class for conferences that do not expose DOIs.

    Subclasses MUST set the class attributes below and override
    :meth:`matches` / :meth:`fetch`.  They MAY override :meth:`_infer_year`
    if the year is not trivially derivable from the URL.
    """

    # -- Conference identity ------------------------------------------------
    #: Short name, used only for debug messages.
    name: str = ""
    #: BibTeX ``booktitle`` string alias (e.g. ``"c-nips"``, ``"c-icml"``),
    #: defined in strings.bib.
    booktitle: str = ""
    #: Publisher name; kept empty if not applicable (OpenReview has none).
    publisher: str = ""
    #: Default month for the conference, as a BibTeX month macro.
    month: str = "dec"
    #: Mapping ``year -> city macro`` (e.g. ``2024 -> 'city-vancouver'``).
    #: When the macro is missing, the raw string (``"Granada, Spain"`` etc.) is used.
    #: A virtual edition gets the city that was planned, else ``city-virtual``.
    city_by_year: Dict[int, str] = {}

    # -- URL dispatch -------------------------------------------------------
    @classmethod
    def matches(cls, url: str) -> bool:
        """Return True if this source can handle ``url``.  Override in subclass."""
        return False

    # -- Main extraction ----------------------------------------------------
    def fetch(self, url: str) -> str:
        """Return a BibTeX string for ``url``.  Override in subclass."""
        raise NotImplementedError

    # -- Helpers shared by all subclasses -----------------------------------
    def _base_entry(self, year: int, url: str) -> Dict[str, str]:
        """Return a dictionary with the generic fields common to all entries."""
        entry: Dict[str, str] = {
            "ENTRYTYPE": "inproceedings",
            "booktitle": self.booktitle,
            "year": str(year),
            "month": self.month,
            "url": url,
        }
        if self.publisher:
            entry["publisher"] = self.publisher
        city = self.city_by_year.get(year)
        if city:
            entry["address"] = city
        return entry

    @staticmethod
    def _format_authors(authors: List[str]) -> str:
        """Convert ``['First Last', 'Alice Bob']`` to a BibTeX ``and`` list.

        Names are normalised to ``Last, First Middle`` form so that BibTeX
        and the abbreviation pipeline treat them consistently.
        """
        formatted: List[str] = []
        for raw in authors:
            raw = raw.strip()
            if not raw:
                continue
            if "," in raw:
                # Already in ``Last, First`` form.
                formatted.append(raw)
                continue
            formatted.append(last_first(raw))     # particles kept: "van der Schaar, Mihaela"
        return " and ".join(formatted)

    # Subclasses that cannot derive the year from the URL alone should
    # override this.
    def _infer_year(self, url: str, html: Optional[str] = None) -> Optional[int]:
        match = re.search(r"(19|20)\d{2}", url)
        return int(match.group(0)) if match else None


def post_process_conference_entry(entry: Dict[str, str]) -> str:
    """Convert a raw entry dict into a pretty BibTeX string."""
    # Guarantee required fields so downstream tools don't choke.
    entry.setdefault("ID", "UnknownKey")
    entry.setdefault("ENTRYTYPE", "inproceedings")

    db = bibtexparser.bibdatabase.BibDatabase()
    db.entries = [entry]
    abbr: Dict[str, str] = {}
    try:
        abbr = load_strings()
    except Exception as exc:  # pragma: no cover - defensive
        debug(3, f"Could not load strings.bib: {exc}")
    for field in ("booktitle", "address", "publisher"):
        use_exact_string(entry, field, abbr)
    append_venue_to_key(entry)
    return format_as_bibtex(db, abbr)
