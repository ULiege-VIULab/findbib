"""The published version of an arXiv preprint, among the local entries.

findbib prefers the most trustworthy version of a paper: when an arXiv preprint
has been published (a conference, a journal), the peer-reviewed entry is given
instead of the arXiv one.  The match is made in the local files only (the user's
.bib files and the installed copy of the findbib library), never on the findbib
server; the year is never compared (preprints come before their publication):

1. the DOI that arXiv records for the published version, if a local entry has it;
2. the same title (case, accents, LaTeX and punctuation ignored) and the same first
   author, or half of the author surnames in common;
3. a near title (Levenshtein ratio of at least 0.95: titles are often retouched for
   publication) and two thirds of the author surnames in common.

An arXiv entry never counts as a published version.  The user's entries come
before the library's (search.py); exact titles before near ones.
"""
from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import Levenshtein as lev

from .latex import latex_to_text

NEAR = 0.95
_ATOM = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
_EPRINT_LINE = re.compile(r"(?mi)^[ \t]*eprint(?:type)?[ \t]*=.*\n")


@dataclass
class ArxivPaper:
    id: str
    title: str
    authors: List[str] = field(default_factory=list)      # "First Last" or "Last, First"
    doi: str = ""                                          # of the published version
    withdrawn: bool = False                                # withdrawn by its authors


def arxiv_id(identifier: str) -> Optional[str]:
    """The arXiv id of a DOI 10.48550/arXiv.<id>, an arXiv URL or arXiv:<id>, or None."""
    from .doi import normalise_identifier
    from .doi.resolve import _extract_doi_from_url
    d = _extract_doi_from_url(normalise_identifier(identifier or "")) or ""
    m = re.match(r"10\.48550/arxiv\.(.+)$", d, re.I)
    return re.sub(r"v\d+$", "", m[1]) if m else None


def fetch_arxiv(aid: str) -> Optional[ArxivPaper]:
    """Title, authors and published DOI of arXiv:<aid> (arXiv API); None on failure."""
    from .doi.log import debug
    from .doi.record import http_get
    url = "https://export.arxiv.org/api/query?id_list=" + aid
    try:
        r = http_get(url, timeout=30)
        r.raise_for_status()
        entry = ET.fromstring(r.content).find("a:entry", _ATOM)
        if entry is None or entry.find("a:title", _ATOM) is None:
            return None
        doi = entry.find("x:doi", _ATOM)
        notes = " ".join([entry.findtext("x:comment", "", _ATOM), entry.findtext("a:summary", "", _ATOM)])
        return ArxivPaper(aid, " ".join(entry.find("a:title", _ATOM).text.split()),
                          [a.findtext("a:name", "", _ATOM) for a in entry.findall("a:author", _ATOM)],
                          (doi.text or "").strip().lower() if doi is not None else "",
                          is_withdrawn(notes))
    except Exception as exc:                       # offline switch, network, parse
        debug(1, f"arXiv metadata of {aid} not read: {exc}")
        return None


def is_withdrawn(text: str) -> bool:
    """arXiv's comment (or abstract) of a withdrawn paper: "This paper has been withdrawn"."""
    return re.search(r"\b(?:has been|was|is) withdrawn\b|^\s*withdrawn\b", text or "", re.I) is not None


def withdrawn_note(paper: Optional[ArxivPaper]) -> List[str]:
    return [f"arXiv:{paper.id} was withdrawn by its authors"] if paper and paper.withdrawn else []


# ---------------------------------------------------------------------------
def norm_title(s: str) -> str:
    s = unicodedata.normalize("NFKD", latex_to_text(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return " ".join(re.findall(r"[a-z0-9]+", s))


def surname(name: str) -> str:
    """Last word of the surname: "Van Droogenbroeck, Marc", "Marc Van Droogenbroeck"
    and "M. Van Droogenbroeck" all give "droogenbroeck"."""
    name = latex_to_text(name or "").strip()
    last = name.split(",")[0] if "," in name else name
    words = norm_title(last).split()
    return words[-1] if words else ""


def surnames_of(author_field: str) -> List[str]:
    return [s for s in (surname(a) for a in re.split(r"\s+and\s+", author_field or "")) if s]


def is_arxiv_entry(e) -> bool:
    if (e.doi or "").lower().startswith("10.48550/") or e.key.lower().endswith("-arxiv"):
        return True
    for name, parts in e.fields:
        if name.lower() == "eprinttype" and "arxiv" in "".join(v for _, v in parts).lower():
            return True
        if name.lower() == "journal" and any(v.lower() in ("e-arxiv", "arxiv") for _, v in parts):
            return True
    return False


_INDEX: Dict[int, tuple] = {}


def _index(lib) -> tuple:
    """For the entries that are not arXiv entries: their rank in the library, their normalised
    title and their surnames (lists by entry), the entries by surname and by normalised title.
    Built once per list of entries."""
    stamp = id(lib.entries)
    if stamp not in _INDEX:
        _INDEX.clear()
        entries, titles, names = [], [], []
        by_surname: Dict[str, list] = {}
        by_title: Dict[str, list] = {}
        for e in lib.entries:
            if is_arxiv_entry(e):
                continue
            i = len(entries)
            entries.append(e)
            titles.append(norm_title(e.title))
            names.append(surnames_of(e.author))
            by_title.setdefault(titles[i], []).append(i)
            for s in set(names[i]):
                by_surname.setdefault(s, []).append(i)
        _INDEX[stamp] = (entries, titles, names, by_surname, by_title)
    return _INDEX[stamp]


def find_published(lib, title: str, authors: List[str], doi: str = ""):
    """The published version among the local entries, or None (see the module)."""
    if doi and not doi.startswith("10.48550/"):
        e = lib.by_doi.get(doi.lower())
        if e is not None and not is_arxiv_entry(e):
            return e
    mine = [s for s in (surname(a) for a in authors) if s]
    if not mine or not title:
        return None
    entries, titles, names, by_surname, by_title = _index(lib)
    target, wanted = norm_title(title), set(mine)
    # the same title: the same first author or half of the authors
    for i in by_title.get(target, []):              # in the order of the library
        theirs = names[i]
        if (theirs and theirs[0] == mine[0]) or len(wanted & set(theirs)) / len(wanted) >= 0.5:
            return entries[i]
    # a near title: two thirds of the authors (counted without reading the entries)
    shared: Dict[int, int] = {}
    for s in wanted:
        for i in by_surname.get(s, []):
            shared[i] = shared.get(i, 0) + 1
    for i in sorted(i for i, n in shared.items() if n / len(wanted) >= 2 / 3):
        if lev.ratio(titles[i], target) >= NEAR:
            return entries[i]
    return None


def without_eprint(bibtex: str) -> str:
    """The entry without its eprint and eprinttype fields (one line each)."""
    text = _EPRINT_LINE.sub("", bibtex)
    return re.sub(r",(\s*)\}\s*$", r"\1}", text) if text.rstrip().endswith("}") else text
