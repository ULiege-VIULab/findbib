"""The searchable library: every entry of the data folder, kept in memory.

Search rules (same as the findbib web prototype): every word typed must
appear (case- and accent-insensitive) somewhere in the entry; matches are
scored (year 6, author 5/4, title or venue 4/3, key 2, anything else 1),
ties are broken by most recent year, then by key.

Files with ``@string`` definitions.  ``strings.bib`` defines the *long* names
and ``strings-short.bib`` the *short* ones; ``legacy.bib`` and
``legacy-short.bib`` define the names used before strings.bib.  Files whose
name starts with ``abbreviation`` (doi2bib, findbib 0.1.0) are ignored (see
index.discover).  The copies shipped with findbib are loaded first, so that a
data folder without them still works; files of the data folder override them,
legacy before strings; definitions found in ordinary .bib files are added last.  As in BibTeX, the
last definition of a name wins.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
from importlib import resources
from typing import Dict, List, Optional, Tuple

from . import index as idx
from .bibparse import parse
from .config import FETCHED_FILE, index_path
from .latex import latex_to_text
from .packages import LIB_DIR

YEAR_RE = re.compile(r'^(1[5-9]|20)\d\d$')
VENUE_FIELDS = ('journal', 'booktitle', 'series', 'howpublished', 'school', 'institution')
SEARCHED_FIELDS = ('journal', 'booktitle', 'series', 'howpublished', 'school', 'institution',
                   'publisher', 'eprinttype', 'doi', 'eprint', 'editor', 'note')
#: Searched last: a word found only there ranks below every other match ("DINO", the
#: name of a model whose paper does not give it in its title: findbib library).
KEYWORD_FIELDS = ('keywords',)
MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
MODES = ('raw', 'long', 'short')
_STRING_FILES = ('legacy.bib', 'legacy-short.bib', 'strings.bib', 'strings-short.bib')


def norm(s: Optional[str]) -> str:
    """lower case, no accents, only letters and digits separated by single spaces."""
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace('ø', 'o').replace('ł', 'l').replace('ß', 'ss').replace('æ', 'ae').replace('œ', 'oe')
    return ' ' + ' '.join(re.findall(r'[a-z0-9]+', s)) + ' '


def is_macro_file(path: str) -> bool:
    name = os.path.basename(path).lower()
    return name in _STRING_FILES


def is_library_file(path: str) -> bool:
    """A file of the findbib library copied by ``findbib lib`` (packages.py)."""
    return path.split(':')[-1].replace(os.sep, '/').startswith(LIB_DIR + '/')


def _macro_file_order(path: str) -> Tuple[int, int, str]:
    """legacy, then strings, the library's before the user's: the last definition wins."""
    name = os.path.basename(path).lower()
    return (1 if name.startswith('strings') else 0), (0 if is_library_file(path) else 1), path


def is_short_file(path: str) -> bool:
    return is_macro_file(path) and 'short' in os.path.basename(path).lower()


class Entry:
    __slots__ = ('key', 'type', 'file', 'title', 'year', 'author', 'venue', 'doi', 'url',
                 'raw', 'fields', 'n_key', 'n_author', 'n_title', 'n_venue', 'n_kw', 'n_all', 'yr',
                 'origin', 'also')

    def summary(self) -> dict:
        out = {'key': self.key, 'title': self.title, 'year': self.year or '',
               'author': self.author, 'venue': self.venue, 'file': self.file,
               'origin': self.origin}
        if self.also:
            out['also'] = self.also
        return out


class MacroTable:
    """Long and short expansions of every ``@string``, keys in lower case."""

    def __init__(self) -> None:
        self.long: Dict[str, str] = {}
        self.short: Dict[str, str] = {}
        self.names: Dict[str, str] = {}      # lower -> name as written

    def define(self, name: str, parts, short: bool) -> None:
        low = name.lower()
        self.names.setdefault(low, name)
        if short:
            self.short[low] = expand(parts, self.short, self.long)[0]
        else:
            value = expand(parts, self.long)[0]
            self.long[low] = value


def expand(parts, table: Dict[str, str], fallback: Optional[Dict[str, str]] = None) -> Tuple[str, bool]:
    """Expand macros of a parsed value; returns (text, every macro was known)."""
    out, ok = [], True
    for kind, value in parts:
        if kind == 'macro':
            low = value.lower()
            if low in table:
                out.append(table[low])
            elif fallback is not None and low in fallback:
                out.append(fallback[low])
            else:
                out.append(value)
                ok = False
        else:
            out.append(value)
    return ''.join(out), ok


def _packaged_macro_files() -> List[Tuple[str, str]]:
    base = resources.files('findbib') / 'data'
    out = []
    for name in _STRING_FILES:
        p = base / name
        if p.is_file():
            out.append(('[findbib]/' + name, p.read_text(encoding='utf-8')))
    return out


class Library:
    """Entries of one data folder (plus prebuilt indexes found in it)."""

    def __init__(self, data_dir: str, index_file: Optional[str] = None,
                 max_suggestions: int = 8, search_dbs: bool = False) -> None:
        """*search_dbs*: the library files covered by a search database
        (``findbib-lib/<venue path>/<venue>.sqlite``, searchdb.py) are searched there,
        never loaded in memory (the local page, and search, get and info); without it
        (findbib index) every .bib file is read."""
        self.search_dbs = search_dbs
        self.sdb = None                 # searchdb.SearchDBs of the valid databases
        self._db_entries: Dict[str, Entry] = {}
        self.data_dir = os.path.abspath(data_dir)
        self.index_file = index_file or index_path(self.data_dir)
        self.max_suggestions = max_suggestions
        self.entries: List[Entry] = []
        self.by_key: Dict[str, Entry] = {}
        self.by_doi: Dict[str, Entry] = {}
        self.by_url: Dict[str, Entry] = {}
        self.macros = MacroTable()
        self.errors: Dict[str, str] = {}
        self.duplicates: List[str] = []
        self.files: List[str] = []
        self.loaded_at = 0.0
        self._signature: Optional[tuple] = None
        self._checked_at = 0.0
        self._lock = threading.RLock()

    # -- loading --------------------------------------------------------
    def _disk_signature(self) -> tuple:
        bibs, dbs = idx.discover(self.data_dir)
        sig = []
        for rel in bibs + dbs:
            try:
                st = os.stat(os.path.join(self.data_dir, rel))
            except OSError:
                continue
            sig.append((rel, st.st_size, st.st_mtime_ns))
        return tuple(sig)

    def refresh(self, force: bool = False, min_interval: float = 2.0) -> bool:
        """Reload if a file of the data folder changed (checked at most every
        *min_interval* seconds).  Returns True if the library was reloaded."""
        with self._lock:
            now = time.monotonic()
            if not force and self._signature is not None and now - self._checked_at < min_interval:
                return False
            self._checked_at = now
            sig = self._disk_signature()
            if not force and sig == self._signature:
                return False
            self._load()
            self._signature = sig
            return True

    def _search_databases(self, dbs: List[str]) -> Tuple[List[str], set]:
        """The valid search databases among *dbs* and the library files they cover: a
        database is valid if every file it was built from is on disk, same size and SHA-256."""
        from . import searchdb
        valid, covered = [], set()
        for rel in dbs:
            path = os.path.join(self.data_dir, rel)
            if not searchdb.is_search_db(path) or not rel.replace(os.sep, '/').startswith(LIB_DIR + '/'):
                continue
            files = searchdb.files_of(path)
            ok = bool(files)
            for frel, size, sha in files:
                disk = os.path.join(self.data_dir, LIB_DIR, frel)
                if not os.path.isfile(disk) or os.path.getsize(disk) != size or searchdb.sha256_of(disk) != sha:
                    ok = False
                    break
            if ok:
                valid.append(path)
                covered |= {os.path.join(LIB_DIR, f[0]).replace('/', os.sep) for f in files}
        return valid, covered

    def _load(self) -> None:
        from . import searchdb
        _, dbs = idx.discover(self.data_dir)
        sdb_files = [r for r in dbs if searchdb.is_search_db(os.path.join(self.data_dir, r))]
        covered: set = set()
        if self.sdb is not None:
            self.sdb.close()
            self.sdb = None
        self._db_entries = {}
        if self.search_dbs and sdb_files:
            valid, covered = self._search_databases(sdb_files)
            self.sdb = searchdb.SearchDBs(valid) if valid else None
        report = idx.update_index(self.data_dir, self.index_file, skip=covered)
        rows, macro_rows, errors = idx.read_index(self.index_file)
        rows = [r for r in rows if r[0] not in covered]
        errors.update(report.errors)
        for rel in dbs:
            if rel in sdb_files:        # a search database, not a prebuilt index
                continue
            try:
                r, m, e = idx.read_index(os.path.join(self.data_dir, rel), prefix=rel + ':')
            except Exception as exc:          # not an index, or unreadable
                errors[rel] = str(exc)
                continue
            rows.extend(r)
            macro_rows.extend(m)
            errors.update(e)

        macros = MacroTable()
        for label, text in _packaged_macro_files():
            for blk in parse(text):
                if blk[0] == 'string':
                    macros.define(blk[2]['name'], blk[2]['parts'], is_short_file(label))
        # macro files of the data folder: long first, then short, then the others
        groups = {0: [], 1: [], 2: []}
        for row in macro_rows:
            f = row[0].split(':')[-1]
            groups[1 if is_short_file(f) else 0 if is_macro_file(f) else 2].append(row)
        for g in (0, 1):
            groups[g].sort(key=lambda r: _macro_file_order(r[0].split(':')[-1]))
        for g in (0, 1, 2):
            for f, _seq, name, parts in groups[g]:
                macros.define(name, json.loads(parts), is_short_file(f.split(':')[-1]))

        entries, by_key, by_doi, by_url, dups = [], {}, {}, {}, []
        rows.sort(key=lambda r: is_library_file(r[0]))      # the user's entries first (stable)
        for (f, _seq, key, typ, year, author, title, doi, url, raw, fields_json) in rows:
            if is_macro_file(f.split(':')[-1]):
                continue
            library = is_library_file(f)
            if library:                 # the user has it already: theirs is kept, marked
                mine = by_key.get(key.lower()) or (by_doi.get(doi.lower()) if doi else None)
                if mine is not None:
                    if mine.origin == 'mine' and not mine.also:
                        mine.also = f
                    continue
            e = Entry()
            e.key, e.type, e.file, e.raw = key, typ, f, raw
            e.origin, e.also = ('library' if library else 'mine'), None
            e.fields = json.loads(fields_json)
            e.author, e.title, e.year = author or '', title or '', year or ''
            e.doi, e.url = doi, url
            low = {}
            for name, parts in e.fields:
                low.setdefault(name.lower(), parts)
            venue = next((low[n] for n in VENUE_FIELDS if n in low), None)
            e.venue = latex_to_text(expand(venue, macros.long)[0]) if venue else ''
            extra = []
            for n in SEARCHED_FIELDS:
                if n in low:
                    parts = low[n]
                    extra.append(_value(parts))
                    extra.append(expand(parts, macros.long)[0])
                    extra.append(expand(parts, macros.short, macros.long)[0])
            e.n_key = norm(key)
            e.n_author = norm(e.author)
            e.n_title = norm(e.title)
            e.n_venue = norm(latex_to_text(' '.join(extra)) + ' ' + e.venue)
            try:
                e.yr = int(re.sub(r'\D', '', e.year)[:4] or 0)
            except ValueError:
                e.yr = 0
            e.n_kw = norm(latex_to_text(' '.join(_value(low[n]) for n in KEYWORD_FIELDS if n in low)))
            e.n_all = e.n_key + e.n_author + e.n_title + e.n_venue + e.n_kw + norm(e.year)
            k = key.lower()
            if k in by_key:
                dups.append('%s (%s and %s)' % (key, by_key[k].file, f))
                continue
            by_key[k] = e
            if doi:
                by_doi.setdefault(doi.lower(), e)
            if url:
                by_url.setdefault(url.rstrip('/'), e)
            entries.append(e)

        self.entries, self.by_key, self.by_doi, self.by_url = entries, by_key, by_doi, by_url
        self.macros, self.errors, self.duplicates = macros, errors, dups
        self.files = sorted({e.file for e in entries})
        self.loaded_at = time.time()

    # -- queries ----------------------------------------------------------
    def search(self, q: str, limit: Optional[int] = None, scope: str = 'all') -> List[Entry]:
        """*scope*: ``all``, ``mine`` (the user's files) or ``library`` (findbib lib)."""
        limit = limit or self.max_suggestions
        ident = identifier_of(q)
        if ident is not None:
            # A DOI, arXiv id or URL is never matched word by word: its pieces
            # ("10", "1109", "2020"...) occur in many unrelated entries.
            hits = self._search_identifier(*ident, limit=limit)
            if not hits and self.sdb is not None and scope != 'mine':
                hits = [self._from_db(h) for h in self.sdb.search(q, limit)]
                hits = [e for e in hits if e is not None]
            return [e for e in hits if scope in ('all', e.origin)][:limit]
        scored = self._scored(q, scope)
        if self.sdb is not None and scope != 'mine':
            for h in self.sdb.search(q, limit):
                e = self._from_db(h)
                if e is not None:
                    scored.append((-h['score'], -e.yr, e.key.lower(), e))
            scored.sort(key=lambda x: x[:3])
        return [x[3] for x in scored[:limit]]

    def _from_db(self, h) -> Optional[Entry]:
        """An entry of a search database, unless the user has it (theirs is kept, marked)."""
        k = h['key'].lower()
        mine = self.by_key.get(k) or (self.by_doi.get(h['doi']) if h['doi'] else None)
        if mine is not None:
            if mine.origin == 'mine' and not mine.also:
                mine.also = os.path.join(LIB_DIR, h['file'])
            return None
        e = self._db_entries.get(k)
        if e is None:
            e = Entry()
            e.key, e.type, e.file = h['key'], h['type'], os.path.join(LIB_DIR, h['file'])
            e.title, e.author, e.year, e.venue = h['title'] or '', h['author'] or '', h['year'] or '', h['venue'] or ''
            e.doi, e.url, e.origin, e.also = h['doi'], h['url'], 'library', None
            e.raw, e.fields = None, None
            try:
                e.yr = int(re.sub(r'\D', '', e.year)[:4] or 0)
            except ValueError:
                e.yr = 0
            self._db_entries[k] = e
        return e

    def _complete(self, e: Entry) -> Entry:
        """The text and the fields of an entry of a search database (read when shown)."""
        if e.raw is None and self.sdb is not None:
            found = self.sdb.get(e.key)
            if found:
                e.raw = found[1]
                blk = next((b for b in parse(e.raw) if b[0] == 'entry'), None)
                e.fields = blk[2]['fields'] if blk else []
        return e

    def _scored(self, q: str, scope: str) -> list:
        """The entries in memory that match every word of *q*, ranked: (-score, -year, key, e)."""
        tokens = norm(q).split()
        if not tokens:
            return []
        exact = self.by_key.get(q.strip().lower())
        scored = []
        for e in self.entries:
            if scope != 'all' and e.origin != scope:
                continue
            hay = e.n_all
            score = 0
            for t in tokens:
                if t not in hay:
                    break
                w = ' ' + t           # match at the start of a word
                if YEAR_RE.match(t) and str(e.yr) == t:
                    score += 6
                elif w in e.n_author:
                    score += 5 if (w + ' ') in e.n_author else 4
                elif w in e.n_title:
                    score += 4 if (w + ' ') in e.n_title else 3
                elif w in e.n_venue:
                    score += 4 if (w + ' ') in e.n_venue else 3
                elif t in e.n_key:
                    score += 2
                elif w in e.n_kw:     # keywords last (and only at the start of a word)
                    score += 0.5
                else:
                    score += 1
            else:
                if e is exact:
                    score += 1000
                scored.append((-score, -e.yr, e.key.lower(), e))
        scored.sort(key=lambda x: x[:3])
        return scored

    def _search_identifier(self, kind: str, value: str, limit: int) -> List[Entry]:
        if kind == 'url':
            e = self.by_url.get(value.rstrip('/'))
            return [e] if e else []
        v = value.lower()
        exact = self.by_doi.get(v)
        if exact:
            return [exact]
        # DOI still being typed: entries whose DOI starts with it
        hits = [e for d, e in self.by_doi.items() if d.startswith(v)]
        hits.sort(key=lambda e: (-e.yr, e.key.lower()))
        return hits[:limit]

    def get(self, key: str) -> Optional[Entry]:
        e = self.by_key.get(key.strip().lower())
        if e is None and self.sdb is not None:
            found = self.sdb.get(key.strip())
            if found:
                e = self._from_db(found[0])
                if e is not None:
                    e.raw = None
                    self._complete(e)
        return e

    def find_identifier(self, doi: Optional[str] = None, url: Optional[str] = None) -> Optional[Entry]:
        if doi and doi.lower() in self.by_doi:
            return self.by_doi[doi.lower()]
        if url and url.rstrip('/') in self.by_url:
            return self.by_url[url.rstrip('/')]
        if self.sdb is not None:
            hits = self.sdb.search(doi, 1) if doi else (self.sdb.search(url, 1) if url else [])
            if hits:
                e = self._from_db(hits[0])
                return self._complete(e) if e is not None else None
        return None

    def render(self, e: Entry, mode: str = 'raw') -> str:
        """``raw``: the entry exactly as in its file (macros kept);
        ``long`` / ``short``: macros replaced by full / abbreviated names.
        Unknown macros (e.g. month names) are kept as macros."""
        self._complete(e)
        if mode not in ('long', 'short'):
            return e.raw
        lines = ['@%s{%s,' % (e.type, e.key)]
        n = len(e.fields)
        for i, (name, parts) in enumerate(e.fields):
            lines.append('\t%s = %s%s' % (name, self._render_value(parts, mode), ',' if i < n - 1 else ''))
        lines.append('}')
        return '\n'.join(lines)

    def _render_value(self, parts, mode: str) -> str:
        table = self.macros.short if mode == 'short' else self.macros.long
        fallback = self.macros.long if mode == 'short' else None
        out: List[Tuple[str, str]] = []          # merged literal/macro parts
        for kind, value in parts:
            if kind == 'macro':
                low = value.lower()
                hit = table.get(low, fallback.get(low) if fallback else None)
                if hit is None:
                    out.append(('macro', value))
                    continue
                kind, value = 'braced', hit
            if kind == 'number':
                kind = 'braced'
            if out and out[-1][0] == 'braced':
                out[-1] = ('braced', out[-1][1] + value)
            else:
                out.append(('braced', value))
        if not out:
            return '{}'
        return ' # '.join('{%s}' % v if k == 'braced' else v for k, v in out)

    # -- fetched entries --------------------------------------------------
    def save_fetched(self, bibtex: str, source: str) -> List[str]:
        """Append entries fetched online to <data_dir>/findbib-fetched.bib;
        returns the keys added (keys already present are not added again)."""
        blocks = [b for b in parse(bibtex) if b[0] == 'entry']
        new = [b for b in blocks if b[2]['key'].lower() not in self.by_key]
        if not new:
            return []
        os.makedirs(self.data_dir, exist_ok=True)
        path = os.path.join(self.data_dir, FETCHED_FILE)
        header = not os.path.exists(path)
        with open(path, 'a', encoding='utf-8', newline='\n') as f:
            if header:
                f.write('% findbib-fetched.bib: entries fetched online by findbib '
                        '(from their DOI or URL).\n% You may edit or delete this file.\n')
            stamp = time.strftime('%Y-%m-%d')
            for b in new:
                f.write('\n%% fetched %s from %s\n%s\n' % (stamp, source, b[1].strip()))
        self.refresh(force=True)
        return [b[2]['key'] for b in new]

    def stats(self) -> dict:
        mine = [f for f in self.files if not is_library_file(f)]
        n_lib = sum(1 for e in self.entries if e.origin == 'library')
        db_entries, db_files = self.sdb.counts() if self.sdb is not None else (0, 0)
        return {'data_dir': self.data_dir, 'entries': len(self.entries) + db_entries, 'files': mine,
                'library_entries': n_lib + db_entries,
                'library_files': len(self.files) - len(mine) + db_files,
                'search_databases': len(self.sdb) if self.sdb is not None else 0,
                'macros': len(self.macros.long), 'errors': self.errors,
                'duplicates': self.duplicates[:50], 'n_duplicates': len(self.duplicates),
                'index': self.index_file}


def identifier_of(q: str) -> Optional[Tuple[str, str]]:
    """('doi', doi) or ('url', url) if *q* is a DOI, arXiv id or URL, else None."""
    from .doi import normalise_identifier
    from .doi.resolve import _extract_doi_from_url
    text = normalise_identifier(q or '')
    if not text:
        return None
    d = _extract_doi_from_url(text)
    if d is not None:
        return ('doi', d)
    if text.lower().startswith(('http://', 'https://')):
        return ('url', text)
    return None


def _value(parts) -> str:
    return ' '.join(v for _, v in parts)
