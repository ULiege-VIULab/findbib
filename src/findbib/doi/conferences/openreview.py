"""OpenReview papers (ICLR, ICML, NeurIPS, TMLR), with DBLP as fallback."""
from __future__ import annotations

import datetime
import re
from typing import Dict, Optional
from urllib.parse import urljoin, urlparse

import bibtexparser
import requests
from bs4 import BeautifulSoup

from ..record import http_get
from ..keys import build_bibtex_key
from ..log import debug
from ..net import SPOOFED_HEADERS, api_headers
from ..settings import FB_VERSION
from .base import ConferenceSource, post_process_conference_entry
from .metadata import ICLR_METADATA_BY_YEAR, ICML_METADATA_BY_YEAR
from .neurips import NeurIPSSource


class OpenReviewSource(ConferenceSource):
    name = "OpenReview"

    @classmethod
    def matches(cls, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.hostname == "openreview.net" and parsed.path in {"/forum", "/pdf"}

    @staticmethod
    def _openreview_year(note, venue):
        match = re.search(r"\b(?:19|20)\d{2}\b", venue)
        if match:
            return int(match.group())
        if note.get("pdate"):
            return datetime.datetime.fromtimestamp(note["pdate"] / 1000, datetime.timezone.utc).year
        raise RuntimeError("Missing OpenReview publication year")

    @staticmethod
    def _openreview_get(note_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", note_id):
            raise ValueError("Invalid OpenReview note id")
        failures = []
        for host in ("api2.openreview.net", "api.openreview.net"):
            try:
                response = http_get(f"https://{host}/notes", params={"id": note_id},
                                        headers=api_headers(), timeout=20)
                response.raise_for_status()
                for note in response.json().get("notes", []):
                    if note.get("id") == note_id:
                        return note
                failures.append(f"{host} returned no matching note")
            except (requests.RequestException, ValueError) as exc:
                failures.append(str(exc))

        # DBLP indexes canonical forum URLs and numbers each author signature.
        query = f"""PREFIX d: <https://dblp.org/rdf/schema#>
            SELECT ?paper ?title ?venue ?year ?name ?ordinal ?pages WHERE {{
                ?paper d:documentPage <https://openreview.net/forum?id={note_id}> ;
                       d:title ?title ; d:publishedIn ?venue ; d:yearOfPublication ?year ;
                       d:hasSignature ?signature .
                ?signature a d:AuthorSignature ; d:signatureOrdinal ?ordinal ;
                           d:signatureDblpName ?name .
                OPTIONAL {{ ?paper d:pagination ?pages }}
            }} ORDER BY ?ordinal"""
        try:
            response = http_get("https://sparql.dblp.org/sparql",
                                    params={"query": query, "format": "json"},
                                    headers=api_headers(), timeout=20)
            response.raise_for_status()
            rows = response.json()["results"]["bindings"]
            if rows and len({row["paper"]["value"] for row in rows}) == 1:
                first = rows[0]
                return {"content": {
                    "title": first["title"]["value"].removesuffix("."),
                    "venue": first["venue"]["value"] + " " + first["year"]["value"],
                    "authors": [re.sub(r" \d{4}$", "", row["name"]["value"]) for row in rows],
                    "pages": first.get("pages", {}).get("value"),
                }}
            failures.append("DBLP returned no unique match")
        except (requests.RequestException, ValueError, KeyError) as exc:
            failures.append(f"DBLP: {exc}")
        raise RuntimeError(f"Could not retrieve OpenReview note {note_id}: " + "; ".join(failures))

    @staticmethod
    def _openreview_field(content: Dict, key: str):
        """OpenReview v2 wraps values in ``{"value": X}``; v1 stores X directly."""
        value = content.get(key)
        if isinstance(value, dict) and "value" in value:
            return value["value"]
        return value

    def fetch(self, url: str) -> str:
        match = re.search(r"[?&]id=([^&]+)", url)
        if not match:
            raise ValueError(f"No OpenReview id= parameter in URL: {url}")
        note_id = match.group(1)
        note = self._openreview_get(note_id)
        content = note.get("content", {})

        venue = self._openreview_field(content, "venue") or ""
        venueid = self._openreview_field(content, "venueid") or ""
        venue_hint = " ".join(
            str(value) for value in [venue, venueid] if value
        )

        if re.search(r"workshop|withdrawn|rejected|submission", venue, re.I) or not venue_hint:
            raise RuntimeError(f"No supported publication venue for OpenReview note {note_id}")

        if re.search(r"\bTMLR\b|Transactions on Machine Learning Research", venue_hint, re.I):
            booktitle = "j-tmlr"
        elif re.search(r"\bICLR(?:\.cc)?\b|learning representations", venue_hint, re.I):
            booktitle = "c-iclr"
        elif re.search(r"\bICML(?:\.cc)?\b|international conference on machine learning", venue_hint, re.I):
            booktitle = "c-icml"
        elif re.search(r"\bNeurIPS\b|\bNIPS(?:\.cc)?\b", venue_hint, re.I):
            booktitle = "c-nips"
        else:
            raise RuntimeError(
                f"Could not identify the OpenReview venue for note {note_id}: "
                f"{venue_hint or 'no venue metadata'}"
            )

        year = self._openreview_year(note, venue_hint)
        debug(2, f"OpenReview venue resolved as {booktitle} ({year})")

        # TMLR is a journal; NeurIPS and ICLR use conference metadata.
        if booktitle == "j-tmlr":
            entry = {
                "ENTRYTYPE": "article",
                "journal": "j-tmlr",
                "year": str(year),
                "url": url,
            }
            volume = (
                self._openreview_field(content, "volume")
                or note.get("volume")
                or year
            )
            entry["volume"] = str(volume)
        elif booktitle == "c-nips":
            entry = NeurIPSSource()._base_entry(year, url)
            booktitle = entry["booktitle"]                 # c-nips-past until 2017
            entry["month"] = "nov" if year == 2022 else entry["month"]
        else:
            entry = {
                "ENTRYTYPE": "inproceedings",
                "booktitle": booktitle,
                "year": str(year),
                "url": url,
            }
        if booktitle == "c-iclr":
            entry.update(ICLR_METADATA_BY_YEAR.get(year, {}))

        if booktitle == "c-icml":
            entry.update(ICML_METADATA_BY_YEAR.get(year, {}))

        title = self._openreview_field(content, "title") or ""
        authors = self._openreview_field(content, "authors") or []
        if isinstance(authors, str):
            authors = [author.strip() for author in authors.split(",")]
        entry["title"] = title
        entry["author"] = self._format_authors(authors)
        pages = self._openreview_field(content, "pages") or note.get("pages")
        if booktitle.startswith("c-nips"):
            proceedings_entry = self._fetch_neurips_proceedings_bibtex(year, title)
            if proceedings_entry:
                if proceedings_entry.get("volume"):
                    entry["volume"] = str(proceedings_entry["volume"])
                if not pages:
                    pages = proceedings_entry.get("pages")
                if year != 2022 and proceedings_entry.get("month"):
                    entry["month"] = str(proceedings_entry["month"]).lower()
        if pages:
            entry["pages"] = re.sub(r"-{2,}", "-", str(pages).strip())
        entry["fb-version"] = FB_VERSION
        entry["ID"] = build_bibtex_key(entry)
        return post_process_conference_entry(entry)

    @staticmethod
    def _fetch_neurips_proceedings_bibtex(
        year: int, expected_title: str
    ) -> Optional[Dict[str, str]]:
        """Match a title in the official year index, then read its BibTeX."""
        if not expected_title:
            return None

        def title_key(value: str) -> str:
            return re.sub(r"[^a-z0-9]+", "", value.casefold())

        index_url = f"https://proceedings.neurips.cc/paper_files/paper/{year}"
        headers = dict(SPOOFED_HEADERS)
        try:
            index_response = http_get(index_url, headers=headers, timeout=30)
            index_response.raise_for_status()
            index_soup = BeautifulSoup(index_response.text, "html.parser")
            expected_key = title_key(expected_title)
            paper_url = None
            for anchor in index_soup.find_all("a", href=True):
                label = re.sub(
                    r"^PDF:\s*", "", anchor.get_text(" ", strip=True), flags=re.I
                )
                if title_key(label) == expected_key:
                    paper_url = urljoin(index_url + "/", anchor["href"])
                    break
            if paper_url is None:
                debug(3, f"NeurIPS {year} proceedings index had no title match")
                return None

            paper_response = http_get(paper_url, headers=headers, timeout=30)
            paper_response.raise_for_status()
            paper_soup = BeautifulSoup(paper_response.text, "html.parser")
            bibtex_url = None
            for anchor in paper_soup.find_all("a", href=True):
                label = anchor.get_text(" ", strip=True).lower()
                href = anchor["href"].lower()
                if "bibtex" in label or "bibtex" in href:
                    bibtex_url = urljoin(paper_url, anchor["href"])
                    break
            if bibtex_url is None:
                debug(3, f"NeurIPS proceedings page had no BibTeX link: {paper_url}")
                return None

            bibtex_response = http_get(
                bibtex_url,
                headers={**headers, "Accept": "application/x-bibtex, text/plain, */*"},
                timeout=20,
            )
            bibtex_response.raise_for_status()
            database = bibtexparser.loads(bibtex_response.text)
            if database.entries:
                record = database.entries[0]
                if title_key(str(record.get("title", ""))) == expected_key:
                    return record
                debug(3, f"NeurIPS BibTeX title did not match: {bibtex_url}")
        except Exception as exc:
            debug(3, f"NeurIPS proceedings lookup failed: {exc}")
        return None
