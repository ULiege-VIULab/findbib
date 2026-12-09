"""NeurIPS / NIPS papers (proceedings.neurips.cc, papers.nips.cc, OpenReview, virtual site)."""
from __future__ import annotations

import datetime
import re
import time
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup

from ..record import http_get, recorded
from ..browser import make_headless_chrome, wait_for
from ..keys import build_bibtex_key
from ..log import debug
from ..net import SPOOFED_HEADERS, api_headers
from .base import ConferenceSource, post_process_conference_entry


@recorded
def _virtual_page(url: str) -> str:
    driver = make_headless_chrome("--headless=new")
    try:
        driver.get(url)
        wait_for(driver, 30, tag="h2")
        # Give the SPA a beat to populate authors.
        time.sleep(1.0)
        return driver.page_source
    finally:
        driver.quit()


class NeurIPSSource(ConferenceSource):
    """Handler for NeurIPS / NIPS papers without a DOI."""

    name = "NeurIPS"
    booktitle = "c-nips"
    publisher = ""
    month = "dec"
    city_by_year = {
        1987: "city-denver",
        1988: "city-denver",
        1989: "city-denver",
        1990: "city-denver",
        1991: "city-denver",
        1992: "city-denver",
        1993: "city-denver",
        1994: "city-denver",
        1995: "city-denver",
        1996: "city-denver",
        1997: "city-denver",
        1998: "city-denver",
        1999: "city-denver",
        2000: "city-denver",
        2001: "city-vancouver",
        2002: "city-vancouver",
        2003: "city-vancouver",
        2004: "city-vancouver",
        2005: "city-vancouver",
        2006: "city-vancouver",
        2007: "city-vancouver",
        2008: "city-vancouver",
        2009: "city-vancouver",
        2010: "city-vancouver",
        2011: "Granada, Spain",
        2012: "Stateline, Nevada, USA",
        2013: "Stateline, Nevada, USA",
        2014: "city-montreal",
        2015: "city-montreal",
        2016: "city-barcelona",
        2017: "city-longbeach",
        2018: "city-montreal",
        2019: "city-vancouver",
        2020: "city-vancouver",  # virtual (planned in Vancouver)
        2021: "city-virtual",
        2022: "city-neworleans",
        2023: "city-neworleans",
        2024: "city-vancouver",
        2025: "city-sandiego",
    }

    def _base_entry(self, year: int, url: str) -> Dict[str, str]:
        entry = super()._base_entry(year, url)
        entry.update(neurips_fields(year, dataset="datasets-benchmarks" in url))
        return entry

    # -- URL dispatch -------------------------------------------------------
    _HOSTS = (
        "openreview.net",
        "proceedings.neurips.cc",
        "papers.nips.cc",
        "papers.neurips.cc",
        "neurips.cc/virtual",
    )

    @classmethod
    def matches(cls, url: str) -> bool:
        lower = url.lower()
        return any(host in lower for host in cls._HOSTS)

    # -- Main extraction ----------------------------------------------------
    def fetch(self, url: str) -> str:
        debug(2, f"NeurIPSSource.fetch({url})")
        if "openreview.net" in url:
            return self._fetch_from_openreview(url)
        if "neurips.cc/virtual" in url:
            return self._fetch_from_virtual(url)
        if "proceedings.neurips.cc" in url or "papers.nips.cc" in url \
                or "papers.neurips.cc" in url:
            return self._fetch_from_proceedings(url)
        raise ValueError(f"Unrecognised NeurIPS URL: {url}")

    # -- OpenReview ---------------------------------------------------------
    _OPENREVIEW_API_V2 = "https://api2.openreview.net/notes?id={note_id}"
    _OPENREVIEW_API_V1 = "https://api.openreview.net/notes?id={note_id}"

    def _fetch_from_openreview(self, url: str) -> str:
        match = re.search(r"[?&]id=([^&]+)", url)
        if not match:
            raise ValueError(f"No OpenReview id= parameter in URL: {url}")
        note_id = match.group(1)

        note = self._openreview_get(note_id)
        if note is None:
            raise RuntimeError(f"OpenReview note not found: {note_id}")

        content = note.get("content", {})
        title = self._openreview_field(content, "title")
        authors = self._openreview_field(content, "authors") or []
        if isinstance(authors, str):
            authors = [a.strip() for a in authors.split(",")]
        abstract = self._openreview_field(content, "abstract")
        venue = self._openreview_field(content, "venue") or ""
        # Year: prefer explicit ``pdate`` (ms since epoch), else scrape venue.
        year = self._openreview_year(note, venue)

        entry = self._base_entry(year, url)
        entry["title"] = title or ""
        entry["author"] = self._format_authors(authors)
        if abstract:
            entry["abstract"] = abstract
        entry["ID"] = build_bibtex_key({"author": entry["author"], "title": title or "", "year": str(year)})
        return post_process_conference_entry(entry)

    @staticmethod
    def _openreview_field(content: Dict, key: str):
        """OpenReview v2 wraps values in ``{"value": X}``; v1 stores X directly."""
        value = content.get(key)
        if isinstance(value, dict) and "value" in value:
            return value["value"]
        return value

    def _openreview_get(self, note_id: str) -> Optional[Dict]:
        for api in (self._OPENREVIEW_API_V2, self._OPENREVIEW_API_V1):
            try:
                response = http_get(api.format(note_id=note_id), headers=api_headers(), timeout=20)
            except requests.RequestException as exc:
                debug(3, f"OpenReview {api} failed: {exc}")
                continue
            if response.status_code != 200:
                continue
            try:
                payload = response.json()
            except ValueError:
                continue
            notes = payload.get("notes") or []
            if notes:
                return notes[0]
        return None

    def _openreview_year(self, note: Dict, venue: str) -> int:
        pdate = note.get("pdate") or note.get("cdate")
        if isinstance(pdate, (int, float)):
            try:
                return datetime.datetime.utcfromtimestamp(pdate / 1000).year
            except (ValueError, OSError):
                pass
        match = re.search(r"(19|20)\d{2}", venue)
        if match:
            return int(match.group(0))
        # Fallback: OpenReview ``forum?id=`` URLs sometimes embed the year
        # in the ``invitation`` field.
        invitation = note.get("invitation") or note.get("invitations")
        if isinstance(invitation, list):
            invitation = " ".join(invitation)
        if isinstance(invitation, str):
            match = re.search(r"(19|20)\d{2}", invitation)
            if match:
                return int(match.group(0))
        raise RuntimeError("Unable to determine NeurIPS year from OpenReview note")

    # -- papers.nips.cc / proceedings.neurips.cc ----------------------------
    def _fetch_from_proceedings(self, url: str) -> str:
        # BUGFIX: ``hdr`` was referenced but never defined anywhere in this
        # module -- any real call raised ``NameError`` (only masked in
        # normal usage because callers upstream, e.g. NeurIPS DOI/OpenReview
        # dispatch, rarely reach this branch; confirmed pre-existing, not
        # introduced by the proceedings-article/inproceedings fix). Reuse
        # the same spoofed-User-Agent header used elsewhere in this file
        # (``getContentFromURL``) for landing pages that may block bare
        # ``requests`` calls.
        response = http_get(url, headers=dict(SPOOFED_HEADERS), timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        def meta(name: str) -> Optional[str]:
            tag = soup.find("meta", attrs={"name": name})
            return tag["content"].strip() if tag and tag.get("content") else None

        def meta_all(name: str) -> List[str]:
            return [t["content"].strip() for t in soup.find_all(
                "meta", attrs={"name": name}) if t.get("content")]

        title = meta("citation_title") or (soup.title.string if soup.title else "")
        authors = meta_all("citation_author")
        year_str = meta("citation_publication_date") or meta("citation_year") or ""
        year_match = re.search(r"(19|20)\d{2}", year_str)
        year: Optional[int] = int(year_match.group(0)) if year_match else None
        if year is None:
            year = self._infer_year(url, response.text)
        if year is None:
            raise RuntimeError(f"Unable to determine year for {url}")

        # Abstract: the page often has a ``<h4>Abstract</h4>`` followed by a
        # paragraph.  Be defensive; fall back to empty.
        abstract = ""
        h4 = soup.find(lambda t: t.name == "h4" and t.get_text(
            strip=True).lower() == "abstract")
        if h4:
            sibling = h4.find_next(["p", "div"])
            if sibling:
                abstract = sibling.get_text(" ", strip=True)

        entry = self._base_entry(year, url)
        entry["title"] = title or ""
        entry["author"] = self._format_authors(authors)
        if abstract:
            entry["abstract"] = abstract
        entry["ID"] = build_bibtex_key({"author": entry["author"], "title": title or "", "year": str(year)})
        return post_process_conference_entry(entry)

    # -- neurips.cc/virtual (single page app) -------------------------------
    def _fetch_from_virtual(self, url: str) -> str:
        debug(2, "NeurIPS virtual site requires a headless browser")
        page = _virtual_page(url)

        soup = BeautifulSoup(page, "html.parser")
        title_tag = soup.find(["h2", "h1"])
        title = title_tag.get_text(strip=True) if title_tag else ""
        # Authors typically appear in a container labelled ``authors``.
        authors: List[str] = []
        for node in soup.select(".author, .authors, .author-list li"):
            text = node.get_text(" ", strip=True)
            if text:
                authors.append(text)
        year = self._infer_year(url) or datetime.datetime.now().year

        entry = self._base_entry(year, url)
        entry["title"] = title
        entry["author"] = self._format_authors(authors)
        entry["ID"] = build_bibtex_key({"author": entry["author"], "title": title, "year": str(year)})
        return post_process_conference_entry(entry)


def neurips_fields(year: int, dataset: bool = False) -> Dict[str, str]:
    """booktitle and volume of NeurIPS (as in the findbib library): NIPS until 2017
    (c-nips-past), NeurIPS since 2018 (c-nips); Advances in NIPS volume year - 1987
    (28 for 2015); the Datasets and Benchmarks track of 2021 has its own proceedings
    (c-nips-dataset, volume 1); later, its papers are in the main volume."""
    if dataset and year == 2021:
        return {"booktitle": "c-nips-dataset", "volume": "1"}
    return {"booktitle": "c-nips-past" if year <= 2017 else "c-nips",
            "volume": str(year - 1987)}


def is_neurips(booktitle: str) -> bool:
    return booktitle in ("c-nips", "c-nips-past", "c-nips-dataset")


def apply_neurips_special_case(entry: dict) -> None:
    """A NeurIPS entry from a DOI (Curran Associates, 10.52202/..., since 2022):
    booktitle, volume, month and city as for the other NeurIPS entries."""
    if not is_neurips(entry.get("booktitle", "")) or not str(entry.get("year", "")).isdigit():
        return
    year = int(entry["year"])
    entry.update(neurips_fields(year, dataset=entry["booktitle"] == "c-nips-dataset"))
    entry.setdefault("month", "nov" if year == 2022 else NeurIPSSource.month)
    city = NeurIPSSource.city_by_year.get(year)
    if city and not entry.get("address"):
        entry["address"] = city
