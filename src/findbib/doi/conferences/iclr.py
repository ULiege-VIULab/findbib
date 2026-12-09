"""proceedings.iclr.cc paper pages."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

import bibtexparser
from bs4 import BeautifulSoup

from ..record import http_get
from ..keys import build_bibtex_key
from ..settings import FB_VERSION
from .base import ConferenceSource, post_process_conference_entry
from .metadata import ICLR_METADATA_BY_YEAR


class ICLRProceedingsSource(ConferenceSource):
    name = "ICLR proceedings"
    paper_path = re.compile(r"/paper_files/paper/(\d{4})/hash/[0-9a-f]+-Abstract-Conference\.html")

    @classmethod
    def matches(cls, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.hostname == "proceedings.iclr.cc" and bool(cls.paper_path.fullmatch(parsed.path))

    def fetch(self, url: str) -> str:
        page = http_get(url, timeout=20)
        page.raise_for_status()
        soup = BeautifulSoup(page.text, "html.parser")
        title_meta = soup.find("meta", attrs={"name": "citation_title"})
        heading = soup.select_one("h1, h4")
        title = title_meta.get("content") if title_meta else heading.get_text(" ", strip=True) if heading else ""
        link = next((a for a in soup.select("a[href]") if a.get_text(strip=True).casefold() == "bibtex"), None)
        if not title or link is None:
            raise ValueError(f"Missing paper title or BibTeX link on {url}")

        response = http_get(urljoin(page.url, link["href"]), timeout=20)
        response.raise_for_status()
        records = bibtexparser.loads(response.text).entries
        year = self.paper_path.fullmatch(urlparse(url).path).group(1)

        def normalized(value):
            return " ".join(value.replace("{", "").replace("}", "").split()).casefold()

        if len(records) != 1 or normalized(records[0].get("title", "")) != normalized(title) or records[0].get("year") != year:
            raise ValueError(f"ICLR BibTeX title or year differs from the paper page: {url}")
        entry = records[0]
        entry.update(ICLR_METADATA_BY_YEAR.get(int(year), {}))
        entry.update(booktitle="c-iclr", url=url)
        if entry.get("pages"):
            entry["pages"] = re.sub(r"-{2,}", "-", entry["pages"])
        entry["fb-version"] = FB_VERSION
        entry["ID"] = build_bibtex_key(dict(entry))
        return post_process_conference_entry(entry)
