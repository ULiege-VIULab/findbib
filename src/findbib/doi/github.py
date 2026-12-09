"""GitHub repositories: an entry to cite the implementation that was used.

A link to a repository (https://github.com/<owner>/<repo>, also with /tree/<ref>,
/commit/<sha> or /releases/tag/<tag>) gives a ``@misc`` entry of the software
itself, never the paper that its README may ask to cite:

- ``title``: the name of the repository;
- ``author``: the contributors (bots left out), by the name they give in their
  commits: the first contributor (most commits) first, then the others in
  alphabetical order; with more than 10, the first one and ``# etal`` (a @string,
  " and others").  The owner is not an author: an organisation often owns the
  repository;
- ``howpublished = rep-github`` ("GitHub repository");
- ``year`` and ``month``: the creation of the repository, so that the key does not
  change with the code;
- ``note``: "Version <tag>" if the commit read has a tag (or the commit of a link to
  a commit), and the date of access: "Version 1.2, last accessed on 2026-12-05", or
  "Last accessed on 2026-12-05".  Without a tag, the date identifies the code (the
  last commit before it; the history is public);
- ``url``: the repository.

The key ends with ``-github``.  A new version (a new tag) gives a new entry; without
a tag, the entry already saved is kept, and the command line says whether the code
changed after its date of access (lookup.py, ``changed_on``).

The GitHub API allows 60 requests an hour without a token; a lookup needs 4,
plus one per contributor kept who has no commit among the last 100.
"""
from __future__ import annotations

import collections
import re
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import bibtexparser

from .authors import last_first
from .formatting import format_as_bibtex
from .keys import build_bibtex_key
from .log import debug
from .record import http_get
from .settings import FB_VERSION
from .strings import load_strings

API = "https://api.github.com/repos/"
STRING = "rep-github"
SUFFIX = "-github"
MAX_LISTED = 10                 # more contributors: the first one and etal
ETAL = "etal"
_NOTE = re.compile(r"\b(?:Version ([^\s,;]+)|Commit ([0-9a-f]{7,40}))", re.I)
_NOT_REPO = {"orgs", "topics", "search", "marketplace", "features", "settings", "sponsors",
             "collections", "explore", "about", "pricing", "login", "apps"}


class GitHubError(RuntimeError):
    pass


def parse_url(url: str) -> Optional[Tuple[str, str, str]]:
    """(owner, repo, ref) of a GitHub repository link, ref "" for the default branch."""
    p = urlparse((url or "").strip())
    if p.hostname not in ("github.com", "www.github.com"):
        return None
    parts = [x for x in p.path.split("/") if x]
    if len(parts) < 2 or parts[0].lower() in _NOT_REPO:
        return None
    owner, repo = parts[0], re.sub(r"\.git$", "", parts[1])
    ref = ""
    if len(parts) >= 4 and parts[2] in ("tree", "commit", "blob"):
        ref = parts[3]
    elif len(parts) >= 5 and parts[2] == "releases" and parts[3] == "tag":
        ref = parts[4]
    return owner, repo, ref


def matches(url: str) -> bool:
    return parse_url(url) is not None


def _get(path: str, **params):
    """GET on the API; GitHub throttles some endpoints now and then (429): 3 tries."""
    for attempt in range(3):
        r = http_get(API + path, params=params or None, timeout=30,
                     headers={"Accept": "application/vnd.github+json"})
        if r.status_code != 429 or attempt == 2:
            break
        wait = min(int(r.headers.get("Retry-After") or 0) or 5 * (attempt + 1), 30)
        debug(1, f"GitHub throttles {path}: new try in {wait} s")
        time.sleep(wait)
    if r.status_code == 404:
        raise GitHubError(f"no public GitHub repository at github.com/{path.split('/commits')[0]}")
    if r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0":
        raise GitHubError("GitHub API limit reached (60 requests an hour without a token): "
                          "try again later")
    if r.status_code in (403, 429):
        raise GitHubError(f"GitHub refused the request ({r.status_code}): try again later")
    r.raise_for_status()
    return r.json()


def _version(owner: str, repo: str, sha: str, ref: str) -> str:
    """'Version 1.2' if the commit has a tag (the one asked for first), 'Commit abc1234'
    for a link to a commit without tag, else ''."""
    tags = [t["name"] for t in _get(f"{owner}/{repo}/tags", per_page=100)
            if t.get("commit", {}).get("sha") == sha]
    if ref in tags:
        tags = [ref]
    if tags:
        return "Version " + re.sub(r"^[vV](?=\d)", "", tags[0])
    return "Commit " + sha[:7] if ref else ""


def _authors(owner: str, repo: str, commits: list) -> Tuple[List[str], bool]:
    """Names of the contributors, the first one first (see the module), and whether
    some were left out (more than MAX_LISTED: the first one only).
    A name is the one the contributor writes in their commits (the most frequent among
    the last 100 commits), else the name of their profile, else their login."""
    people = [c for c in _get(f"{owner}/{repo}/contributors", per_page=100)
              if c.get("type") == "User" and not c.get("login", "").endswith("[bot]")]
    kept = people[:1] if len(people) > MAX_LISTED else people      # most commits first
    spelled: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    unlinked = []                      # commits whose email is not linked to an account
    for x in commits:
        name = (x.get("commit", {}).get("author") or {}).get("name", "").strip()
        if name and x.get("author"):
            spelled[x["author"]["login"].lower()][name] += 1
        elif name:
            unlinked.append(name)
    for name in unlinked:              # "Marc Van Droogenbroeck" for "Van Droogenbroeck Marc"
        for counter in spelled.values():
            if any(_words(name) == _words(n) for n in counter):
                counter[name] += 1
                break
    names = []
    for c in kept:
        if spelled[c["login"].lower()]:
            names.append(spelled[c["login"].lower()].most_common(1)[0][0])
        else:
            names.append((_get_user(c["login"]).get("name") or c["login"]).strip())
    return names, len(kept) < len(people)


def _get_user(login: str) -> dict:
    r = http_get("https://api.github.com/users/" + login, timeout=30,
                 headers={"Accept": "application/vnd.github+json"})
    return r.json() if r.status_code == 200 else {}


def _sort_name(name: str) -> str:
    """'Van Droogenbroeck, Marc' -> 'van droogenbroeck marc' (accents and braces ignored)."""
    import unicodedata
    text = unicodedata.normalize("NFKD", name.replace("{", "").replace("}", ""))
    return "".join(c for c in text if not unicodedata.combining(c)).lower().replace(",", "")


def _words(name: str) -> List[str]:
    return sorted(name.lower().split())


_PARTICLES = {"van", "von", "de", "der", "den", "del", "della", "di", "da", "du", "le", "la", "ter"}


def _bibtex_name(name: str) -> str:
    """'Marc Van Droogenbroeck' -> 'Van Droogenbroeck, Marc'.  A name that begins with a
    particle is written last name first: 'Van Droogenbroeck Marc' -> the same."""
    words = name.split()
    if len(words) == 1:
        return "{" + words[0] + "}"                # a login or a single name, kept as is
    if len(words) >= 3 and words[0].lower() in _PARTICLES:
        return " ".join(words[:-1]) + ", " + words[-1]
    return last_first(name)


def fetch(url: str) -> str:
    """The BibTeX entry of the repository (see the module)."""
    owner, repo, ref = parse_url(url)
    info = _get(f"{owner}/{repo}")
    owner, repo = info["full_name"].split("/")                # as spelled on GitHub
    commits = _get(f"{owner}/{repo}/commits", sha=ref or info["default_branch"], per_page=100)
    if not commits:
        raise GitHubError(f"github.com/{owner}/{repo}: no commit")
    sha = commits[0]["sha"]                                    # the version read now
    names, more = _authors(owner, repo, commits)
    if not names:
        raise GitHubError(f"github.com/{owner}/{repo}: no contributor")
    authors = [_bibtex_name(n) for n in names]
    authors = authors[:1] + sorted(authors[1:], key=_sort_name)
    created = info["created_at"]                                # 2021-12-06T10:04:45Z
    entry: Dict[str, str] = {
        "ENTRYTYPE": "misc",
        "title": repo.replace("_", r"\_"),
        "author": " and ".join(authors),
        "howpublished": STRING,
        "year": created[:4],
        "month": time.strftime("%b", time.strptime(created[:7], "%Y-%m")).lower(),
        "note": _note(_version(owner, repo, sha, ref), time.strftime("%Y-%m-%d")),
        "url": f"https://github.com/{owner}/{repo}",
        "fb-version": FB_VERSION,
    }
    head = dict(entry, title=repo[:1].upper() + repo[1:])      # VanDroogenbroeck2021Vibe
    entry["ID"] = build_bibtex_key(head) + SUFFIX
    _CHANGED[entry["url"].lower()] = commits[0]["commit"]["committer"]["date"][:10]
    debug(2, f"GitHub repository read: {entry['url']} ({sha[:7]})")
    db = bibtexparser.bibdatabase.BibDatabase()
    db.entries = [entry]
    bib = format_as_bibtex(db, load_strings())
    if more:                                                   # author = {...} # etal,
        bib = bib.replace("\tauthor = {%s}," % entry["author"],
                          "\tauthor = {%s} # %s," % (entry["author"], ETAL), 1)
    return bib


# ---------------------------------------------------------------------------
# versions of the same repository among the local entries (lookup.py)
# ---------------------------------------------------------------------------
def _note(version: str, day: str) -> str:
    return f"{version}, last accessed on {day}" if version else f"Last accessed on {day}"


_CHANGED: Dict[str, str] = {}          # url -> date of the last commit read (YYYY-MM-DD)


def changed_on(url: str) -> str:
    """Date of the last commit of a repository read by fetch in this session, or ''."""
    return _CHANGED.get((url or "").rstrip("/").lower(), "")


def accessed_on(note: str) -> str:
    m = re.search(r"accessed on (\d{4}-\d{2}-\d{2})", note or "", re.I)
    return m[1] if m else ""


def version_of(note: str) -> str:
    """'Version 1.2' or 'Commit abc1234' read in a note, '' if none."""
    m = _NOTE.search(note or "")
    if not m:
        return ""
    return f"Version {m[1]}" if m[1] else f"Commit {m[2][:7].lower()}"


def next_key(key: str, taken) -> str:
    """VanDroogenbroeck2021Vibe-github -> VanDroogenbroeck2021Vibeb-github (c, d...)
    when the key is taken by another version of the repository."""
    base = key[:-len(SUFFIX)] if key.endswith(SUFFIX) else key
    for letter in "bcdefghijklmnopqrstuvwxyz":
        k = base + letter + (SUFFIX if key.endswith(SUFFIX) else "")
        if k.lower() not in taken:
            return k
    return key
