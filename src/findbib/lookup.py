"""What happens when the user presses Enter: local first, then online.

1. If the text is a key of the library, show that entry.
2. If it is a DOI (or a doi.org / arXiv / conference URL) already present in
   the library (``doi`` or ``url`` field), show that entry: no network.
3. If the local search finds entries, show the best one.
4. Otherwise, if the text is something :mod:`findbib.doi` can resolve, fetch
   it online (the former doi2bib), optionally save it to
   findbib-fetched.bib, and show it.

An arXiv preprint whose published version is in the local files (the user's or the
library's) gives the published entry (published.py), without eprint/eprinttype:
found locally (step 1-3), or from the arXiv id, whose title and authors are read
on arxiv.org before anything is fetched (step 4).  ``notes`` tell the command line
user why (an arXiv entry of their own files is outdated); the page just shows the
published entry.

A GitHub repository is always read online, since its code changes: a version (a tag)
already in the local files gives that entry, a new version a new entry whose key gets
the next letter (VanDroogenbroeck2021Vibeb-github; doi/github.py).  Code without tag
gives the entry already saved, with a note if the code changed after its access.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import List, Optional

import re

from . import doi, published
from . import online as _online
from .doi import github
from .doi.log import debug
from .search import Entry, Library

_online_lock = threading.Lock()       # one online lookup at a time (polite to the APIs)


class NotFound(LookupError):
    pass


@dataclass
class LookupResult:
    key: str
    bibtex: str
    source: str                         # "local" or "online"
    file: str = ""
    warnings: List[str] = field(default_factory=list)
    keys: List[str] = field(default_factory=list)
    others: int = 0                     # other local entries that matched
    notes: List[str] = field(default_factory=list)   # for the command line only


def _local(lib: Library, e: Entry, mode: str, others: int = 0) -> LookupResult:
    debug(1, f"found in the library: {e.key} ({e.file})")
    lib._complete(e)                    # an entry of a search database: its fields, read now
    if published.is_arxiv_entry(e):
        p = published.find_published(lib, e.title, re.split(r"\s+and\s+", e.author or ""))
        if p is not None:
            r = _published(lib, p, mode, others)
            r.notes.append(f"{e.key} ({e.file}) is outdated: published as {p.key}"
                           if e.origin == "mine" else f"{e.key} was published as {p.key}")
            return r
    return LookupResult(e.key, lib.render(e, mode), "local", e.file, keys=[e.key], others=others)


def _published(lib: Library, p: Entry, mode: str, others: int = 0) -> LookupResult:
    debug(1, f"published version: {p.key} ({p.file})")
    return LookupResult(p.key, published.without_eprint(lib.render(p, mode)), "local", p.file,
                        keys=[p.key], others=others)


def lookup(lib: Library, text: str, mode: str = "raw", save: bool = True,
           online: bool = True) -> LookupResult:
    text = (text or "").strip()
    if not text:
        raise NotFound("Type something to search.")
    lib.refresh()
    e = lib.get(text)
    if e:
        return _local(lib, e, mode)

    ident = doi.normalise_identifier(text)
    is_ident = doi.is_online_identifier(ident)
    repo = is_ident and github.matches(ident)
    if repo:
        pass                            # always read online: the version may have changed
    elif is_ident:
        from .doi.resolve import _extract_doi_from_url
        d = _extract_doi_from_url(ident)
        e = lib.find_identifier(doi=d, url=None if d else ident)
        if e:
            return _local(lib, e, mode)
    else:
        hits = lib.search(text, limit=len(lib.entries) or 1)
        if hits:
            return _local(lib, hits[0], mode, others=len(hits) - 1)

    debug(1, f"not in the library: {text}")
    if not _online.allowed():
        raise NotFound("No entry matches all these words." if not is_ident
                       else "Not in the library.")
    if not is_ident:
        raise NotFound("No entry matches all these words. To fetch an entry online, "
                       "type its DOI, arXiv id or URL.")
    if not online:
        raise NotFound("Not in the library (online lookup disabled).")

    aid = published.arxiv_id(ident)
    if aid:                             # published? matched in the local files only
        with _online_lock:
            paper = published.fetch_arxiv(aid)
        p = paper and published.find_published(lib, paper.title, paper.authors, paper.doi)
        if p:
            r = _published(lib, p, mode)
            r.notes.append(f"arXiv:{aid} was published as {p.key}")
            return r
    debug(1, f"going online for {ident}")
    with _online_lock:
        result = doi.fetch(ident)
    if aid:
        result.warnings.extend(published.withdrawn_note(paper))
    if repo:
        same = _same_version(lib, result.bibtex)
        if same is not None:            # this version is already in the local files
            r = _local(lib, same, mode)
            r.notes.extend(_changed_note(same))
            return r
        result.bibtex = _new_version_key(lib, result.bibtex)
    keys: List[str] = []
    if save:
        keys = lib.save_fetched(result.bibtex, text)
        if keys:
            debug(1, f"saved in {lib.get(keys[0]).file}: {', '.join(keys)}")
    first = lib.get(keys[0]) if keys else None
    if first is not None and mode != "raw":
        bib = "\n\n".join(lib.render(lib.get(k), mode) for k in keys)
    else:
        bib = result.bibtex.strip()
    key: Optional[str] = keys[0] if keys else _first_key(result.bibtex)
    return LookupResult(key or "entry", bib, "online", first.file if first else "",
                        result.warnings, keys)


def _github_url(url: str) -> str:
    return (url or "").strip().rstrip("/").lower()


def _note_of(e: Entry) -> str:
    return " ".join("".join(v for _, v in parts) for n, parts in e.fields if n.lower() == "note")


def _same_version(lib: Library, bibtex: str) -> Optional[Entry]:
    """The local entry of this repository with the same version (its tag); for code
    without tag, the local entry without version last accessed.  None if none."""
    url = re.search(r"\burl\s*=\s*\{([^}]*)\}", bibtex)
    note = re.search(r"\bnote\s*=\s*\{([^}]*)\}", bibtex)
    version = github.version_of(note[1] if note else "")
    if not url:
        return None
    same = [e for e in lib.entries if _github_url(e.url) == _github_url(url[1])
            and github.version_of(_note_of(e)) == version]
    return max(same, key=lambda e: github.accessed_on(_note_of(e)), default=None)


def _changed_note(e: Entry) -> List[str]:
    """For the command line: the code changed after the date of access of the entry."""
    seen, last = github.accessed_on(_note_of(e)), github.changed_on(e.url)
    if seen and last and last > seen:
        return [f"{e.url} changed on {last}, after {e.key} was accessed ({seen}): "
                f"`findbib doi {e.url}` gives the current state"]
    return []


def _new_version_key(lib: Library, bibtex: str) -> str:
    """Another version of a repository already cited: the next free key (Vibeb-github)."""
    key = _first_key(bibtex)
    if not key or key.lower() not in lib.by_key:
        return bibtex
    new = github.next_key(key, lib.by_key)
    return bibtex.replace("{" + key + ",", "{" + new + ",", 1)


def _first_key(bibtex: str) -> Optional[str]:
    import re
    m = re.search(r'@\w+\s*\{\s*([^,\s]+)', bibtex)
    return m.group(1) if m else None
