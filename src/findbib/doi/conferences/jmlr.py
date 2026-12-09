"""JMLR (jmlr.org) paper pages: the Journal of Machine Learning Research has no DOI;
each paper has a BibTeX file next to its page (papers/v26/22-0136.bib).  The number
of the paper goes to ``eid`` (findbib.doi.pages), its pages to ``pages``."""
from __future__ import annotations

import re
from urllib.parse import urlparse

import bibtexparser

from ..keys import build_bibtex_key
from ..log import debug
from ..record import http_get
from ..settings import FB_VERSION
from .base import ConferenceSource, post_process_conference_entry


class JMLRSource(ConferenceSource):
    """Read the BibTeX file of a JMLR paper."""

    name = "JMLR"

    @classmethod
    def matches(cls, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.hostname not in {"jmlr.org", "www.jmlr.org"}:
            return False
        return re.fullmatch(r"/papers/v\d+/[^/]+\.(?:html|bib)", parsed.path) is not None

    def fetch(self, url: str) -> str:
        path = urlparse(url).path
        page = "https://jmlr.org" + re.sub(r"\.bib$", ".html", path)
        response = http_get(page[:-5] + ".bib", headers={"Accept": "text/plain"}, timeout=30)
        response.raise_for_status()
        # UTF-8, which the server does not declare (requests would read Latin-1)
        database = bibtexparser.loads(response.content.decode("utf-8", errors="replace"))
        if not database.entries:
            raise RuntimeError(f"No BibTeX record for the JMLR paper: {page}")
        source = database.entries[0]
        entry = {name: str(source[name]).strip() for name in ("title", "volume", "year")
                 if source.get(name)}
        entry["ENTRYTYPE"] = "article"
        entry["author"] = self._format_authors(
            re.split(r"\s+and\s+", re.sub(r"\s+", " ", source.get("author", ""))))
        entry["journal"] = "j-jmlr"
        if source.get("number"):
            entry["eid"] = str(source["number"]).strip()           # the number of the paper
        if source.get("pages"):
            entry["pages"] = re.sub(r"-{2,}", "-", str(source["pages"]).strip())
        entry["url"] = page
        entry["fb-version"] = FB_VERSION
        entry["ID"] = build_bibtex_key(dict(entry))
        debug(2, f"JMLR paper fetched: {page}")
        return post_process_conference_entry(entry)
