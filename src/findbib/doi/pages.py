"""Pages: a paper number is not a page, it goes to ``eid``.

Journals that number their articles instead of paginating them (Elsevier since
about 2017: 110765, MDPI: 1234, IET since 2025: e70022, IJCV since 2026: 62), and
proceedings that number their papers (BMVC 2016-), give a number where a page range
is expected.  BibTeX would print "p. 110765"; the number goes to ``eid`` (the field
of biblatex and of the AMS styles for it) and ``pages`` is left out.

A number is a paper number when

* Crossref says so (``article-number``, the same value as the pages or no pages), or
* it starts with a letter (e70022), or
* the DOI ends with it (10.1016/j.patcog.2024.110765), or
* the DOI is of MDPI (10.3390/), which has no page ranges, or
* the caller knows that the venue numbers its papers (*numbered*: BMVC in dblp).

Pages written "22:1-22:60" (JMLR, ACM: paper 22, its pages 1 to 60) give eid 22 and
pages 1-60.

A single page of a paginated journal (an editorial: 909) stays a page.  A page "0"
or without digit ("xx") is no page at all.  The same rule for findbib and the
findbib library (findbib-lib).
"""
from __future__ import annotations

import re


def paper_number(entry: dict, article_number: str = "", numbered: bool = False) -> None:
    """Move the paper number of *entry* from ``pages`` to ``eid`` (in place)."""
    pages = str(entry.get("pages") or "").strip()
    number = str(article_number or "").strip()
    m = re.fullmatch(r"(\w+):(\d+)(?:-\1:(\d+))?", pages)
    if m:                                     # JMLR, ACM: 22:1-22:60 (paper 22, pages 1-60)
        entry["eid"] = m[1]
        entry["pages"] = m[2] + ("-" + m[3] if m[3] else "")
        return
    if pages and (not re.search(r"[1-9]", pages)):
        del entry["pages"]                                   # "0", "xx"
        pages = ""
    if "-" in pages or "," in pages:
        return                                               # a page range
    doi = str(entry.get("doi") or "").lower()
    eid = ""
    if number and pages in ("", number):
        eid = number
    elif pages and (re.fullmatch(r"[A-Za-z]+\d+", pages) or (numbered and pages.isdigit())
                    or (re.fullmatch(r"\d{3,}", pages)
                        and re.search(r"[./]0*" + pages + r"$", doi))
                    or (doi.startswith("10.3390/") and pages.isdigit())):
        eid = pages
    if eid:
        entry["eid"] = eid
        entry.pop("pages", None)


# Publishers without a page of their own in findbib (no module reads their site): when
# Crossref gives no pages, there is nothing to guess them from.
NO_PAGE_SOURCE = ("10.1016/", "10.3390/")        # Elsevier, MDPI


def wants_empty_pages(entry: dict) -> bool:
    """True when a paper of proceedings without pages gets an empty ``pages`` field, to
    fill in by hand; not for the publishers of :data:`NO_PAGE_SOURCE` (no pages field)."""
    if "booktitle" not in entry or "pages" in entry or "eid" in entry:
        return False
    return not str(entry.get("doi") or "").lower().startswith(NO_PAGE_SOURCE)
