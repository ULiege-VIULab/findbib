"""Springer (10.1007/): book series (LNCS, CCIS, LNEE, ISRL...) and proceedings."""
from __future__ import annotations

import re
from importlib import resources
from typing import Dict, List, Optional, Tuple

from bibtexparser.latexenc import string_to_latex

from ..browser import make_headless_chrome, wait_for
from ..crossref import crossref_work
from ..record import recorded
from ..log import debug, warn
from ..net import get_content


# Springer series whose entries are actually conference proceedings.
_SPRINGER_SERIES = frozenset("s-springer-" + x for x in (
    "aisc", "acvpr", "ccis", "ecpsci", "isrl", "lais", "lncs",
    "lncvb", "lndect", "lnee", "lnicst", "lnns", "mimb", "ust",
    "sist", "sbd",
))


# First-pass hints discovered by scanning the Springer landing page.
# Format: (marker-in-HTML, target-field, value, log-friendly name)
_SPRINGER_PAGE_HINTS: List[Tuple[str, str, str, str]] = [
    ("series (ACVPR)", "journal", "s-springer-acvpr",  "ACVPR"),
    ("AISC,volume",    "series",  "s-springer-aisc",   "AISC"),
    ("CCIS,volume",    "journal", "s-springer-ccis",   "CCIS"),
    ("ECPSCI,volume",  "journal", "s-springer-ecpsci", "ECPSCI"),
    ("ISRL,volume",    "journal", "s-springer-isrl",   "ISRL"),
    ("LAIS,volume",    "journal", "s-springer-lais",   "LAIS"),
    ("LNCS,volume",    "journal", "s-springer-lncs",   "LNCS"),
    ("LNEE,volume",    "series",  "s-springer-lnee",   "LNEE"),
    ("LNNS,volume",    "series",  "s-springer-lnns",   "LNNS"),
    ("SBD,volume",     "series",  "s-springer-sbd",    "SBD"),
]


# Springer series as named in CrossRef's ``container-title`` list, mapped to
# the same (target-field, value) pair that ``_SPRINGER_PAGE_HINTS`` would set
# from the landing page.  Used only when the landing page is unreachable.
_SPRINGER_CROSSREF_SERIES: List[Tuple[str, str, str]] = [
    ("Lecture Notes in Computer Science",                    "journal", "s-springer-lncs"),
    ("Communications in Computer and Information Science",   "journal", "s-springer-ccis"),
    ("Intelligent Systems Reference Library",                "journal", "s-springer-isrl"),
    ("Lecture Notes in Electrical Engineering",              "series",  "s-springer-lnee"),
    ("Lecture Notes in Networks and Systems",                "series",  "s-springer-lnns"),
    ("Advances in Intelligent Systems and Computing",        "series",  "s-springer-aisc"),
]


def _is_springer_challenge(page: str) -> bool:
    """True if *page* is Springer's JS "Client Challenge" shell (bot wall)
    rather than the real landing page.

    Since ~2026 link.springer.com serves a ~3 KB challenge page (assets under
    ``/_fs-ch-...``) to every non-browser HTTP client (``requests``, ``curl``,
    even ``curl_cffi`` with browser impersonation).  The real chapter page is
    several hundred KB and carries ``citation_*`` meta tags.
    """
    if not page:
        return True
    if 'citation_doi' in page or 'citation_title' in page:
        return False
    return ('Client Challenge' in page) or ('/_fs-ch-' in page) or len(page) < 20000


@recorded
def _get_springer_page_with_browser(url: str) -> str:
    """Fetch *url* with headless Chrome (passes the JS challenge); '' on failure."""
    try:
        driver = make_headless_chrome()
    except Exception as exc:
        debug(2, f"\tHeadless Chrome unavailable: {exc}")
        return ''
    try:
        driver.set_page_load_timeout(30)
        driver.get(url)
        # The challenge page redirects/reloads itself; wait for the real meta tags.
        wait_for(driver, 20, css='meta[name="citation_doi"]')
        return driver.page_source or ''
    except Exception as exc:
        debug(2, f"\tHeadless Chrome could not get past the Springer challenge: {exc}")
        return ''
    finally:
        try:
            driver.quit()
        except Exception:
            pass


def _get_springer_page(url: str) -> str:
    """Return the real Springer landing page, or '' if it cannot be obtained.

    Tries plain ``requests`` first (cheap; still works for some IPs), then a
    headless Chrome when a bot-challenge page is detected.
    """
    try:
        page = get_content(url)
    except Exception as exc:
        debug(2, f"\tSpringer page fetch failed: {exc}")
        page = ''
    if not _is_springer_challenge(page):
        return page
    debug(2, "\tSpringer landing page is a bot challenge; trying headless Chrome")
    page = _get_springer_page_with_browser(url)
    if page and not _is_springer_challenge(page):
        return page
    return ''


def _springer_crossref_info(doi: str) -> dict:
    """Series/conference information for a Springer chapter from CrossRef.

    Returns a dict with optional keys ``series_field``, ``series_value``
    (as in ``_SPRINGER_CROSSREF_SERIES``) and ``conference_name``
    (CrossRef ``assertion`` ``conference_name``, e.g. "European Conference
    on Computer Vision" -- the same text Springer puts in the
    ``citation_conference_title`` meta tag).  CrossRef carries no volume
    number for Springer book-series chapters.
    """
    info: dict = {}
    message = crossref_work(doi)
    if not message:
        return info
    containers = message.get('container-title') or []
    for long_name, field, value in _SPRINGER_CROSSREF_SERIES:
        if any(c.strip().lower() == long_name.lower() for c in containers):
            info['series_field'] = field
            info['series_value'] = value
            books = [c.strip() for c in containers if c.strip().lower() != long_name.lower()]
            if books:
                title = re.sub('[\u2013\u2014]', '-', books[-1])
                info['book_title'] = string_to_latex(title)
            break
    for a in message.get('assertion') or []:
        if a.get('name') == 'conference_name' and a.get('value'):
            info['conference_name'] = a['value'].strip()
    return info


def _springer_volume_from_page(page: str) -> Optional[str]:
    """Series volume from a Springer landing page, e.g. "((LNCS,volume 17048))".

    BUGFIX: the former generic ``(volume<space>)(<digits>)`` regex took the *first*
    "volume N" anywhere on the page; the series marker is matched first now.
    """
    m = re.search(r'\(\([A-Za-z]+,\s*volume\s*(\d+)\)\)', page)
    if m:
        return m.group(1)
    m = re.search(r'(volume\s)(\d+)', page)
    return m.group(2) if m else None


_BOOKS: Optional[Dict[str, Tuple[str, int, str]]] = None


def springer_book(doi: str) -> Optional[Tuple[str, int, str]]:
    """(series volume, year of the conference, booktitle) of the book of a Springer
    chapter (10.1007/978-3-032-36984-0_36 -> ("17001", 2026, "c-springer-eccv")), from
    data/lncs-volumes.tsv (the books of the findbib library, from dblp: ECCV, ACCV).
    Crossref has no volume (and gives the year of publication: ACCV 2018 -> 2019), and
    link.springer.com refuses robots."""
    global _BOOKS
    if _BOOKS is None:
        _BOOKS = {}
        try:
            text = (resources.files("findbib") / "data" / "lncs-volumes.tsv").read_text("utf-8")
        except (FileNotFoundError, OSError):
            text = ""
        for line in text.splitlines():
            cells = line.split("\t")
            if line.startswith("#") or len(cells) < 4 or not cells[2].isdigit():
                continue
            _BOOKS[cells[0].strip().lower()] = (cells[1].strip(), int(cells[2]), cells[3].strip())
    return _BOOKS.get(doi.lower().rsplit("_", 1)[0])


_SERIES_VOLUMES: Optional[Dict[str, str]] = None


def series_volume(doi: str) -> Optional[str]:
    """Series volume of the book of a Springer chapter, for every Springer book of dblp
    with a numbered series (LNCS, LNAI, CCIS, AISC, LNNS...), from data/springer-volumes.tsv
    (book DOI, volume; written by ``findbib-lib volumes --series``)."""
    global _SERIES_VOLUMES
    if _SERIES_VOLUMES is None:
        _SERIES_VOLUMES = {}
        try:
            text = (resources.files("findbib") / "data" / "springer-volumes.tsv").read_text("utf-8")
        except (FileNotFoundError, OSError):
            text = ""
        for line in text.splitlines():
            cells = line.split("\t")
            if line.startswith("#") or len(cells) < 2 or not cells[1].strip().isdigit():
                continue
            _SERIES_VOLUMES[cells[0].strip().lower()] = cells[1].strip()
    return _SERIES_VOLUMES.get(doi.lower().rsplit("_", 1)[0])


def lncs_volume(doi: str) -> Optional[str]:
    """Series volume of the book of a chapter: the library's books first (ECCV, ACCV),
    then every Springer book of dblp."""
    book = springer_book(doi)
    return book[0] if book else series_volume(doi)


# ECCV and ACCV (Springer, LNCS): month and city of each edition, as in the findbib
# library.  A virtual edition gets the city that was planned (ECCV 2020 Glasgow,
# ACCV 2020 Kyoto).
SPRINGER_CV_EDITIONS: Dict[str, Dict[int, Tuple[str, str]]] = {
    'c-springer-eccv': {2016: ('oct', 'city-amsterdam'), 2018: ('sep', 'city-munich'),
                        2020: ('aug', 'city-glasgow'), 2022: ('oct', 'city-telaviv'),
                        2024: ('sep', 'city-milan'), 2026: ('sep', 'city-malmo')},
    'c-springer-accv': {2016: ('nov', 'city-taipei'), 2018: ('dec', 'city-perth'),
                        2020: ('nov', 'city-kyoto'), 2022: ('dec', 'city-macau'),
                        2024: ('dec', 'city-hanoi'), 2026: ('dec', 'city-osaka')},
}


def apply_springer_cv_case(entry: dict) -> None:
    """ECCV / ACCV entries: month and address of the edition, LNCS volume of the part."""
    book = springer_book(entry['doi']) if entry.get('doi') else None
    if book:
        # booktitle, volume and year of the conference ("Computer Vision - ACCV 2016"
        # from Crossref when its conference name is missing; published in 2017)
        old_year = str(entry.get('year', ''))
        entry['booktitle'], entry['volume'], entry['year'] = book[2], book[0], str(book[1])
        if old_year and old_year != entry['year'] and 'ID' in entry:   # the key too
            entry['ID'] = entry['ID'].replace(old_year, entry['year'], 1)
    editions = SPRINGER_CV_EDITIONS.get(entry.get('booktitle', ''))
    if not editions or not str(entry.get('year', '')).isdigit():
        return
    month_city = editions.get(int(entry['year']))
    if month_city:
        entry['month'] = month_city[0]        # of the conference, not of the publication
        if not entry.get('address'):
            entry['address'] = month_city[1]
    if not entry.get('volume') and entry.get('doi'):
        entry['volume'] = lncs_volume(entry['doi']) or entry.get('volume', '')


def _is_springer_series(entry: dict) -> bool:
    """True iff the ``journal`` field matches a known Springer series or a
    ``series`` field has already been populated upstream."""
    if 'journal' not in entry:
        return 'series' in entry
    j = entry['journal']
    # The name of a string set by the hints, never a part of a journal name:
    # doi2bib looked for "ust" anywhere, and found it in "Sustainable".
    if j in _SPRINGER_SERIES:
        return True
    return 'series' in entry


def handle_springer(entry: dict) -> None:
    """In-place fix-up for Springer DOIs (``10.1007/...``)."""
    if 'journal' not in entry or entry['doi'].find("10.1007/") <= -1:
        return

    debug(2, "\nSpringer editor: check if this article is within a series\n")
    debug(2, entry)

    container = entry['journal']              # as given by CrossRef

    # ---- Fetch the landing page once (may be blocked by a bot challenge) --
    page = _get_springer_page(entry['url'])
    crossref_info: dict = {}
    if not page:
        # Landing page unreachable (Springer "Client Challenge", 2026+):
        # take the series and conference name from CrossRef instead.
        warn("WARNING: Springer landing page blocked; using CrossRef metadata "
              "(series volume from the table of dblp volumes, if the book is in it)")
        crossref_info = _springer_crossref_info(entry['doi'])
        if 'series_field' in crossref_info:
            debug(2, "\t" + crossref_info['series_value'].upper()
                       + " series detected (CrossRef)")
            entry[crossref_info['series_field']] = crossref_info['series_value']

    # ---- First scan: detect the series from the landing page --------------
    for marker, target_field, value, name in _SPRINGER_PAGE_HINTS:
        if marker in page:
            debug(2, "\t" + name + " series detected")
            entry[target_field] = value

    # ---- Second scan: MIMB is tested separately (historical) --------------
    if "MIMB, volume" in page:
        debug(2, "\tMIMB series detected")
        entry['journal'] = "s-springer-mimb"

    # ---- Only continue if this really is a series entry -------------------
    if not _is_springer_series(entry):
        # No known Springer series marker was found on the landing page.
        # Fall back to the same "journal title mentions Conference/Workshop"
        # heuristic that `_normalise_base_entry` applies to every other
        # publisher, since that generic step is skipped for Springer DOIs
        # (it would otherwise pre-empt the series detection above).
        if ('onference' in entry['journal']) or ('orkshop' in entry['journal']):
            entry['ENTRYTYPE'] = "inproceedings"
            entry['booktitle'] = entry['journal']
            del entry['journal']
            if entry.get('address') is None:
                entry['address'] = ''
        return

    debug(2, "Springer editor: changing entry type from article to inproceedings")
    debug(2, " Found series = " + entry['journal'])

    entry['ENTRYTYPE'] = "inproceedings"
    entry.setdefault('publisher', "p-springer")
    entry.setdefault('series',    entry['journal'])
    entry['keywords'] = ''

    # ---- Third scan: extract booktitle / volume ---------------------------
    m = re.search(r'(citation_conference_title\"\scontent)=\"(.+)\"', page)
    if m:
        entry['booktitle'] = m[2]
        volume = _springer_volume_from_page(page)
        if volume:
            entry['volume'] = volume
    elif crossref_info.get('conference_name'):
        # Same text as the page's citation_conference_title meta tag, so the
        # later abbreviate_booktitle step maps it identically (e.g. -> eccv).
        entry['booktitle'] = crossref_info['conference_name']
        volume = lncs_volume(entry['doi'])
        entry['volume'] = volume or entry.get('volume', '')
        if not volume:
            warn("VERIFY: volume missing for " + entry['doi']
                  + " (Springer page blocked) -- add it by hand, see " + entry['url'])
    else:
        # The title of the book; the series is not a booktitle.
        entry['booktitle'] = crossref_info.get('book_title') or container
        entry.setdefault('volume', '')
        if not entry['volume']:
            entry['volume'] = lncs_volume(entry['doi']) or ''
            if not entry['volume'] and 'series_field' in crossref_info:
                warn("VERIFY: volume missing for " + entry['doi']
                      + " (Springer page blocked) -- add it by hand, see " + entry['url'])

    del entry['journal']

    # ---- Series-specific corrections --------------------------------------
    series = entry['series']

    if "ECCV" in series:
        entry['series']    = "s-springer-lncs"
        entry['booktitle'] = "c-springer-eccv"
    if series == "s-springer-isrl":
        entry['ENTRYTYPE'] = "inbook"
        # BUGFIX: the original used two different regexes - ``(.+)\)`` as the
        # guard and ``(.+)\)\)`` for the extraction - which crashed when the
        # guard matched but the extraction did not.  We now ``search`` once
        # and use the (single, consistent) match object.
        # BUGFIX 2: the page renders this as "((ISRL,volume 1234))" - a
        # *double* closing paren. ``(.+)\)`` is greedy, so it captured
        # everything up to the second ``)``, leaving a stray ``)`` glued to
        # the volume number (e.g. "1234)"). Match digits directly instead.
        volume_match = re.search(r'ISRL,volume\s*(\d+)', page)
        if volume_match:
            debug(2, "\t try to find the volume number")
            entry['volume'] = volume_match.group(1)
        booktitle_match = re.search(r'inbook_title" content="([^"]+)"', page)
        if booktitle_match:
            debug(2, "\t try to find the right book title")
            entry['booktitle'] = booktitle_match.group(1)

    # BUGFIX: all three ``...,volume`` markers below render on the page as
    # "((XXX,volume 1234))" - a *double* closing paren. The original greedy
    # ``(.+)\)`` regexes captured everything up to the second ``)``, leaving
    # a stray ``)`` glued to the volume number (e.g. "1234)"); SBD alone
    # worked around it with a ``[:-1]`` slice. Matching digits directly is
    # correct for all of them and needs no such workaround.
    if "LNEE,volume" in page:
        debug(2, "   found LNEE series")
        entry['series'] = 's-springer-lnee'
        volume_match = re.search(r'LNEE,volume\s*(\d+)', page)
        if volume_match:
            debug(2, "\t try to find the volume number")
            entry['volume'] = volume_match.group(1)

    if "LNCVB,volume" in page:
        debug(2, "   found LNCVB series")
        volume_match = re.search(r'LNCVB,volume\s*(\d+)', page)
        if volume_match:
            debug(2, "\t try to find the volume number")
            entry['volume'] = volume_match.group(1)
        # BUGFIX: the booktitle extraction assumed the regex always matched and
        # crashed otherwise; we now only assign when a match is found.
        booktitle_match = re.search(r'(citation_inbook_title\"\scontent)=\"(.+)\"', page)
        if booktitle_match:
            entry['booktitle'] = booktitle_match[2]

    if "SBD,volume" in page:
        debug(2, "   found SBD series")
        volume_match = re.search(r'SBD,volume\s*(\d+)', page)
        if volume_match:
            debug(2, "\t try to find the volume number")
            entry['volume'] = volume_match.group(1)

    debug(2, "Springer editor: changing entry type from article to inproceedings - done")
