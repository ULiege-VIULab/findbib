"""PMLR (proceedings.mlr.press) paper pages, including ICML."""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlparse

import bibtexparser
from bs4 import BeautifulSoup

from ..record import http_get
from ..keys import build_bibtex_key
from ..log import debug
from ..settings import FB_VERSION
from .base import ConferenceSource, post_process_conference_entry
from .metadata import ICML_METADATA_BY_YEAR


class PMLRSource(ConferenceSource):
    """Read the official BibTeX block from a PMLR paper page."""

    name = "PMLR"

    @classmethod
    def matches(cls, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.hostname not in {"proceedings.mlr.press", "www.proceedings.mlr.press"}:
            return False
        return re.fullmatch(r"/v\d+/[^/]+\.html", parsed.path) is not None

    def fetch(self, url: str) -> str:
        response = http_get(url, headers={"Accept": "text/html"}, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        bibtex = self._find_bibtex_record(soup)
        if bibtex is None:
            raise RuntimeError(f"No BibTeX record found on PMLR page: {url}")

        database = bibtexparser.loads(bibtex)
        if not database.entries:
            raise RuntimeError(f"Could not parse BibTeX record on PMLR page: {url}")

        source = database.entries[0]
        entry = {
            field: source[field]
            for field in (
                "title", "author", "booktitle", "volume", "pages", "month",
                "year",
            )
            if source.get(field) not in (None, "")
        }
        entry["ENTRYTYPE"] = "inproceedings"
        entry["fb-version"] = FB_VERSION
        entry["url"] = url

        source_booktitle = str(source.get("booktitle", ""))
        if re.search(r"International Conference on Machine Learning", source_booktitle, re.I):
            entry["booktitle"] = "c-icml"
            entry["series"] = "s-pmlr"
            entry["publisher"] = "p-mlrp"
            year = int(entry["year"])
            entry.update(ICML_METADATA_BY_YEAR.get(year, {}))
        else:
            if source.get("series"):
                entry["series"] = "s-pmlr"
            if source.get("publisher"):
                entry["publisher"] = "p-mlrp"

        if "pages" in entry:
            entry["pages"] = re.sub(r"-{2,}", "-", str(entry["pages"]).strip())
        month = self._month_macro(entry.get("month"))
        if month:
            entry["month"] = month
        # The shared key builder cleans title braces in place; build from a
        # copy so PMLR's title protection stays intact in the serialized entry.
        entry["ID"] = build_bibtex_key(dict(entry))

        debug(2, f"PMLR paper fetched: {url}")
        return post_process_conference_entry(entry)

    @staticmethod
    def _month_macro(month: Optional[str]) -> Optional[str]:
        """Convert PMLR's date range (for example, ``21--27 Jul``) to a month."""
        if not month:
            return None
        match = re.search(
            r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
            r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|"
            r"Nov(?:ember)?|Dec(?:ember)?)\b",
            str(month),
            re.IGNORECASE,
        )
        return match.group(1)[:3].lower() if match else str(month)

    @staticmethod
    def _find_bibtex_record(soup: BeautifulSoup) -> Optional[str]:
        """Find the first balanced ``@InProceedings{...}`` record in the page."""
        candidates = [node.get_text(" ", strip=True) for node in soup.find_all(["pre", "code"])]
        candidates.append(soup.get_text(" ", strip=True))

        for text in candidates:
            match = re.search(r"@(?:inproceedings|conference)\s*\{", text, re.I)
            if not match:
                continue
            opening = text.find("{", match.start())
            depth = 0
            for index in range(opening, len(text)):
                char = text[index]
                if char not in "{}":
                    continue
                backslashes = 0
                cursor = index - 1
                while cursor >= 0 and text[cursor] == "\\":
                    backslashes += 1
                    cursor -= 1
                if backslashes % 2:
                    continue
                depth += 1 if char == "{" else -1
                if depth == 0:
                    return text[match.start():index + 1]
        return None
