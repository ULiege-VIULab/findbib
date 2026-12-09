"""``findbib lib``: a local copy of part of the findbib library (findbib.uliege.be/lib).

The library publishes ``MANIFEST.json`` (format ``findbib-library``, made by
findbib-lib): its venues, the .bib file of each edition (path, size, SHA-256),
and *packages*, the venues of each subcategory of Google Scholar Metrics
(``cv``: Computer Vision & Pattern Recognition, ``ai``, ``sp``...).

The user chooses packages and single venues; that choice is what is stored, not
a list of files.  Each update works out the editions the choice needs from the
current manifest: new editions and new venues of a package are downloaded,
editions changed on the server (another SHA-256) are downloaded again, and
editions that are no longer needed, or no longer in the library, are deleted.
A venue that is in two chosen packages is downloaded once.  Nothing chosen:
the ``default`` of the manifest (the most cited venue of the library).

Files go to ``<data folder>/findbib-lib/``, at the paths of the server, with the
library's strings.bib; the state (``.findbib-lib.json``: the choice and the
SHA-256 of every installed file) and a copy of the last manifest
(``.manifest.json``) are kept there.  ``remove`` deletes at once, without going
online.  Only files listed in the state are ever deleted.  The search reads these
files with the user's own (search.py): the user's entries come first.

With the editions of a venue comes its search database when the server has one
(``<venue path>/<venue>.sqlite``, searchdb.py, not in the manifest): kept only if it
lists exactly the installed editions (SHA-256).  The search page uses it instead of
loading the venue in memory; the command line reads the .bib files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin

from .update import UpdateError, _open

LIB_DIR = "findbib-lib"
STATE_FILE = ".findbib-lib.json"
CACHE_FILE = ".manifest.json"
FORMAT, VERSION = "findbib-library", 1
MAX_MANIFEST = 8 << 20                       # 8 MiB
MAX_FILE = 256 << 20                         # 256 MiB per .bib
_PATH_RE = re.compile(r"^(?:(?:proceedings|journals)/(?:[a-z0-9-]+/){2,4}[a-z0-9-]+\.bib"   # arxiv/models/...
                      r"|strings(?:-short)?\.bib)$")
#: the search database of a venue, next to its editions (searchdb.py; not in the manifest)
_DB_RE = re.compile(r"^(?:proceedings|journals)/(?:[a-z0-9-]+/){1,3}[a-z0-9-]+\.sqlite$")


@dataclass
class Report:
    release: str = ""
    downloaded: List[str] = field(default_factory=list)
    unchanged: int = 0
    removed: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    target: str = ""
    choice: Dict[str, List[str]] = field(default_factory=dict)
    size: int = 0                            # bytes downloaded (or to download)


# ---------------------------------------------------------------------------
# Manifest and state
# ---------------------------------------------------------------------------
def target_dir(data_dir: str) -> str:
    return os.path.join(os.path.abspath(data_dir), LIB_DIR)


def fetch_catalog(url: str) -> dict:
    data = b""
    for chunk in _open(url):
        data += chunk
        if len(data) > MAX_MANIFEST:
            raise UpdateError("library manifest larger than 8 MiB")
    try:
        raw = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise UpdateError(f"library manifest is not valid JSON: {exc}") from exc
    return check_catalog(raw)


def check_catalog(raw: dict) -> dict:
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise UpdateError(f'not a findbib library manifest (format must be "{FORMAT}")')
    if raw.get("version") != VERSION:
        raise UpdateError(f"unsupported library manifest version {raw.get('version')!r} "
                          f"(this findbib reads version {VERSION}): update findbib")
    for f in _files_of(raw, [v.get("id") for v in raw.get("venues", [])]).values():
        if not _PATH_RE.match(f["path"]) or not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]):
            raise UpdateError(f"library manifest: invalid file {f.get('path')!r}")
    return raw


def _load_json(path: str) -> Optional[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def load_state(data_dir: str) -> dict:
    return _load_json(os.path.join(target_dir(data_dir), STATE_FILE)) or {}


def cached_catalog(data_dir: str) -> Optional[dict]:
    raw = _load_json(os.path.join(target_dir(data_dir), CACHE_FILE))
    try:
        return check_catalog(raw) if raw else None
    except UpdateError:
        return None


# ---------------------------------------------------------------------------
# Choice -> files
# ---------------------------------------------------------------------------
def _packages(cat: dict) -> Dict[str, dict]:
    return {p["id"]: p for p in cat.get("packages", [])}


def _venues(cat: dict) -> Dict[str, dict]:
    return {v["id"]: v for v in cat.get("venues", [])}


def default_choice(cat: dict) -> Dict[str, List[str]]:
    d = cat.get("default") or {}
    return {"packages": list(d.get("packages", [])), "venues": list(d.get("venues", []))}


def chosen_venues(cat: dict, choice: Dict[str, List[str]]) -> List[str]:
    pk, ve = _packages(cat), _venues(cat)
    out: List[str] = []
    for p in choice.get("packages", []):
        out += [v for v in pk.get(p, {}).get("venues", []) if v not in out]
    out += [v for v in choice.get("venues", []) if v in ve and v not in out]
    return out


def _files_of(cat: dict, venue_ids: Iterable[str]) -> Dict[str, dict]:
    """{path: {path, size, sha256}} of the editions of *venue_ids*, and the strings."""
    ve = _venues(cat)
    out = {s["path"]: s for s in cat.get("strings", [])}
    for vid in venue_ids:
        for e in ve.get(vid, {}).get("editions", []):
            out[e["path"]] = e
    return out


def classify(cat: dict, names: Iterable[str]) -> Tuple[List[str], List[str], List[str]]:
    """(packages, venues, unknown) of the names typed by the user (case ignored)."""
    pk, ve = _packages(cat), _venues(cat)
    packages, venues, unknown = [], [], []
    for n in names:
        low = n.strip().lower()
        if low in pk:
            packages.append(low)
        elif low in ve:
            venues.append(low)
        else:
            unknown.append(n)
    return packages, venues, unknown


# ---------------------------------------------------------------------------
# Download, delete
# ---------------------------------------------------------------------------
def _download(url: str, spec: dict, dst: str) -> None:
    h = hashlib.sha256()
    n = 0
    size = spec.get("size")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(dst), prefix=".part-", delete=False) as out:
        tmp = out.name
        try:
            for chunk in _open(url):
                n += len(chunk)
                if n > MAX_FILE or (size is not None and n > size):
                    raise UpdateError(f"{spec['path']}: larger than announced")
                h.update(chunk)
                out.write(chunk)
        except BaseException:
            out.close()
            os.remove(tmp)
            raise
    if (size is not None and n != size) or h.hexdigest() != spec["sha256"]:
        os.remove(tmp)
        raise UpdateError(f"{spec['path']}: size or SHA-256 differs from the manifest "
                          "(file changed during the update? try again)")
    os.replace(tmp, dst)


def _db_rel(venue: dict) -> str:
    return f"{venue['path']}/{venue['id']}.sqlite"


def _db_valid(path: str, target: str, venue: dict) -> bool:
    """The database lists exactly the editions of *venue*, as installed (size, SHA-256)."""
    from . import searchdb
    if not searchdb.is_search_db(path):
        return False
    have = {(p, sha) for p, _size, sha in searchdb.files_of(path)}
    want = {(e["path"], e["sha256"]) for e in venue.get("editions", [])}
    return have == want and all(searchdb.sha256_of(os.path.join(target, p)) == sha
                                for p, sha in want if os.path.exists(os.path.join(target, p)))


def _sync_databases(target: str, url: str, cat: dict, venue_ids: Iterable[str], before: List[str],
                    report: Report) -> List[str]:
    """The search databases of the chosen venues, used by the server (search page): kept when
    they match the installed editions, else downloaded; a venue without a database on the
    server (404) is searched in memory, as the files of the user.  Never an error."""
    venues = _venues(cat)
    out = []
    for vid in venue_ids:
        v = venues.get(vid)
        if v is None:
            continue
        rel = _db_rel(v)
        if not _DB_RE.match(rel):
            continue
        dst = os.path.join(target, rel)
        if os.path.exists(dst) and _db_valid(dst, target, v):
            out.append(rel)
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".part"
        try:
            n = 0
            with open(tmp, "wb") as f:
                for chunk in _open(urljoin(url, rel)):
                    n += len(chunk)
                    if n > MAX_FILE:
                        raise UpdateError(f"{rel}: too large")
                    f.write(chunk)
            if _db_valid(tmp, target, v):
                os.replace(tmp, dst)
                out.append(rel)
                report.downloaded.append(rel)
                report.size += n
            else:
                os.remove(tmp)
        except Exception:                   # no database for this venue (yet): in memory
            if os.path.exists(tmp):
                os.remove(tmp)
    for rel in sorted(set(before) - set(out)):
        if _DB_RE.match(rel):
            try:
                os.remove(os.path.join(target, rel))
            except FileNotFoundError:
                pass
    return out


def _delete(target: str, rel: str, report: Report) -> None:
    if not _PATH_RE.match(rel):
        return
    path = os.path.join(target, rel)
    try:
        os.remove(path)
        report.removed.append(rel)
    except FileNotFoundError:
        return
    folder = os.path.dirname(path)
    while os.path.abspath(folder) != os.path.abspath(target):     # empty folders go too
        try:
            os.rmdir(folder)
        except OSError:
            break
        folder = os.path.dirname(folder)


def _sync(data_dir: str, cat: dict, url: str, choice: Dict[str, List[str]], state: dict,
          check_only: bool = False, download: bool = True) -> Report:
    target = target_dir(data_dir)
    report = Report(release=str((cat.get("release") or cat.get("generated", ""))), target=target, choice=choice)
    wanted = _files_of(cat, chosen_venues(cat, choice))
    installed: Dict[str, str] = dict(state.get("files", {}))
    files: Dict[str, str] = {}
    for rel, spec in sorted(wanted.items()):
        have = installed.get(rel)
        if have == spec["sha256"] and os.path.exists(os.path.join(target, rel)):
            report.unchanged += 1
            files[rel] = have
            continue
        if not download:                    # remove: never downloads
            if have:
                files[rel] = have
            continue
        report.size += int(spec.get("size") or 0)
        if check_only:
            report.downloaded.append(rel)
            continue
        try:
            _download(urljoin(url, rel), spec, os.path.join(target, rel))
            files[rel] = spec["sha256"]
            report.downloaded.append(rel)
        except Exception as exc:            # keep the previous file, if any
            report.errors.append(f"{rel}: {exc}")
            if have:
                files[rel] = have
    for rel in sorted(set(installed) - set(wanted)):
        if check_only:
            report.removed.append(rel)
        else:
            _delete(target, rel, report)
    databases = list(state.get("databases", []))
    if not check_only:
        if download and url:
            databases = _sync_databases(target, url, cat, chosen_venues(cat, choice), databases, report)
        else:                               # remove: offline, the databases of the venues left
            venues = _venues(cat)
            keep = {_db_rel(venues[v]) for v in chosen_venues(cat, choice) if v in venues}
            for rel in sorted(set(databases) - keep):
                if _DB_RE.match(rel):
                    try:
                        os.remove(os.path.join(target, rel))
                    except FileNotFoundError:
                        pass
            databases = [r for r in databases if r in keep]
        _save_json(os.path.join(target, STATE_FILE),
                   {"url": url, "release": report.release, "choice": choice, "files": files,
                    "databases": databases})
        _save_json(os.path.join(target, CACHE_FILE), cat)
    return report


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def _choice(state: dict, cat: dict) -> Dict[str, List[str]]:
    c = state.get("choice")
    if c is None:
        return default_choice(cat)
    return {"packages": list(c.get("packages", [])), "venues": list(c.get("venues", []))}


def update(data_dir: str, url: str, check_only: bool = False) -> Report:
    """Bring the local copy up to date with the choice (the default if none yet)."""
    cat = fetch_catalog(url)
    state = load_state(data_dir)
    return _sync(data_dir, cat, url, _choice(state, cat), state, check_only=check_only)


def add(data_dir: str, url: str, names: List[str]) -> Report:
    cat = fetch_catalog(url)
    packages, venues, unknown = classify(cat, names)
    if unknown:
        raise UpdateError(f"not a package or venue of the library: {', '.join(unknown)} "
                          "(see: findbib lib list)")
    state = load_state(data_dir)
    choice = _choice(state, cat)
    choice["packages"] += [p for p in packages if p not in choice["packages"]]
    choice["venues"] += [v for v in venues if v not in choice["venues"]]
    return _sync(data_dir, cat, url, choice, state)


def remove(data_dir: str, names: List[str]) -> Report:
    """Remove packages or venues from the choice and delete their files now
    (offline: the copy of the last manifest says what the rest of the choice needs)."""
    state = load_state(data_dir)
    cat = cached_catalog(data_dir)
    if cat is None or "choice" not in state:
        raise UpdateError("nothing installed from the library")
    choice = _choice(state, cat)
    missing = [n for n in names if n.lower() not in choice["packages"] + choice["venues"]]
    if missing:
        in_pkg = [n for n in missing if n.lower() in chosen_venues(cat, choice)]
        hint = (f"; {', '.join(in_pkg)} comes with a package: remove the package"
                if in_pkg else "")
        raise UpdateError(f"not chosen: {', '.join(missing)}{hint} (see: findbib lib status)")
    low = [n.lower() for n in names]
    choice = {"packages": [p for p in choice["packages"] if p not in low],
              "venues": [v for v in choice["venues"] if v not in low]}
    return _sync(data_dir, cat, state.get("url", ""), choice, state, download=False)


def catalog_for_listing(data_dir: str, url: str) -> Tuple[dict, bool]:
    """(manifest, online): the current one, or the last copy when offline."""
    try:
        return fetch_catalog(url), True
    except Exception:
        cat = cached_catalog(data_dir)
        if cat is None:
            raise
        return cat, False


def listing(data_dir: str, cat: dict) -> dict:
    state = load_state(data_dir)
    choice = _choice(state, cat)
    installed = set(state.get("files", {}))
    venues = _venues(cat)

    def counts(vids):
        eds = [e for v in vids for e in venues.get(v, {}).get("editions", [])]
        return (len(eds), sum(e.get("entries", 0) for e in eds), sum(e.get("size", 0) for e in eds),
                sum(1 for e in eds if e["path"] in installed))

    packages = []
    for p in cat.get("packages", []):
        n, entries, size, have = counts(p["venues"])
        packages.append({"id": p["id"], "name": p["name"], "venues": p["venues"], "editions": n,
                         "entries": entries, "size": size, "installed": have,
                         "chosen": p["id"] in choice["packages"]})
    out_venues = []
    pk_of: Dict[str, List[str]] = {}
    for p in cat.get("packages", []):
        for v in p["venues"]:
            pk_of.setdefault(v, []).append(p["id"])
    for v in cat.get("venues", []):
        n, entries, size, have = counts([v["id"]])
        years = [e["year"] for e in v.get("editions", [])]
        out_venues.append({"id": v["id"], "acronym": v.get("acronym", ""), "title": v["title"],
                           "packages": pk_of.get(v["id"], []), "editions": n, "entries": entries,
                           "size": size, "installed": have,
                           "years": f"{min(years)}-{max(years)}" if years else "",
                           "chosen": v["id"] in choice["venues"]})
    return {"release": (cat.get("release") or cat.get("generated", "")), "choice": choice,
            "installed_release": state.get("release", ""),
            "default": "choice" not in state, "packages": packages, "venues": out_venues}


def size_text(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} kB"
