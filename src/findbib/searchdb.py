"""Search databases of the findbib library: one SQLite file per venue, for the server.

findbib-lib writes them next to the .bib files of each venue (``<venue>.sqlite``); the server
of findbib (the search page, locally or on findbib.uliege.be) searches them instead of
loading every entry in memory.  The command line keeps reading the .bib files.

What is searched: a DOI, a doi.org link or a URL as such (by the DOI or the url of the
entries); otherwise the key, the names (authors, else editors), the title, the year, the
*name* of the venue string as written (``c-ieee-cvpr``: "cvpr" finds CVPR, never its
expansion "Computer Vision...") and, last, the keywords.  Never the expanded venue, the
address or the other fields.  The ranking is the one of :meth:`search.Library.search`.

Byte for byte: every file is stored as the ordered blocks of the lossless parser
(bibparse.py: entries, @string and the text between them); their concatenation gives the
.bib file back exactly, which :func:`build` checks against the SHA-256 of the source.

Schema (``meta.format = findbib-search``, ``meta.schema = 1``)::

    meta   (key PRIMARY KEY, value)
    file   (id PRIMARY KEY, path UNIQUE, size, sha256)
    block  (file, seq, kind, raw)                  kind: entry, string, text
    entry  (id PRIMARY KEY, file, seq, key, type, year, author, title, venue,
            venue_string, keywords, doi, url)       author, title, venue: plain text
            n_key, n_names, n_title, n_venue, n_year, n_keywords)   n_: normalised, searched
    search FTS5 on the n_ columns of entry (external content: the text is stored once)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from typing import Dict, Iterable, List, Optional, Tuple

from .bibparse import parse
from .latex import latex_to_text

FORMAT = "findbib-search"
SCHEMA = "1"
#: candidates read from one database, the best first for SQLite (bm25): only a broad query
#: ("deep": 17,000 entries) has more, and the ranking then sees these only
CAP = 300
VENUE_FIELDS = ('journal', 'booktitle', 'series', 'howpublished', 'school', 'institution')
YEAR_RE = re.compile(r'^(1[5-9]|20)\d\d$')

_DDL = """
CREATE TABLE meta  (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE file  (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, size INTEGER, sha256 TEXT);
CREATE TABLE block (file INTEGER NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL, raw TEXT NOT NULL,
                    PRIMARY KEY (file, seq)) WITHOUT ROWID;
CREATE TABLE entry (id INTEGER PRIMARY KEY, file INTEGER NOT NULL, seq INTEGER NOT NULL,
                    key TEXT NOT NULL, type TEXT, year TEXT, author TEXT, title TEXT, venue TEXT,
                    venue_string TEXT, keywords TEXT, doi TEXT, url TEXT,
                    n_key TEXT, n_names TEXT, n_title TEXT, n_venue TEXT, n_year TEXT, n_keywords TEXT);
CREATE INDEX entry_key ON entry (key COLLATE NOCASE);
CREATE INDEX entry_doi ON entry (doi);
CREATE VIRTUAL TABLE search USING fts5(n_key, n_names, n_title, n_venue, n_year, n_keywords,
    content='entry', content_rowid='id', tokenize='unicode61', prefix='2 3 4', detail='column');
"""


def norm(s: Optional[str]) -> str:
    from .search import norm as _norm            # one normalisation for the query and the data
    return _norm(s)


def _text(parts) -> str:
    return ''.join(t for kind, t in parts if kind != 'macro')


def _strings() -> Dict[str, str]:
    """The long names of the strings packaged with findbib (for the venue shown)."""
    from .search import MacroTable, _packaged_macro_files, is_short_file
    table = MacroTable()
    for label, text in _packaged_macro_files():
        for blk in parse(text):
            if blk[0] == 'string':
                table.define(blk[2]['name'], blk[2]['parts'], is_short_file(label))
    return table.long


def _row(e: dict, strings: Dict[str, str]) -> dict:
    from .search import expand
    low: Dict[str, list] = {}
    for name, parts in e['fields']:
        low.setdefault(name.lower(), parts)
    names = low.get('author') or low.get('editor') or []
    names = [p for p in names if p[0] != 'macro']          # {Paszke, Adam} # etal
    venue = next((low[n] for n in VENUE_FIELDS if n in low), None)
    return {"key": e['key'], "type": e['type'].lower(), "year": _text(low.get('year', [])),
            "author": latex_to_text(_text(names)), "title": latex_to_text(_text(low.get('title', []))),
            "venue": latex_to_text(expand(venue, strings)[0]) if venue else '',
            "venue_string": ' '.join(t for kind, t in (venue or []) if kind == 'macro'),
            "keywords": latex_to_text(_text(low.get('keywords', []))),
            "doi": (_text(low.get('doi', [])).strip().lower() or None),
            "url": (_text(low.get('url', [])).strip() or None)}


def build(out_path: str, files: Iterable[Tuple[str, str]], meta: Optional[Dict[str, str]] = None) -> dict:
    """Writes the search database *out_path* for *files*: (path as published, path on disk).
    Returns {files, entries, bytes}.  Raises ValueError if a file does not come back byte for
    byte from its blocks (never written then)."""
    from . import __version__
    tmp = out_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.executescript(_DDL)
    info = {"format": FORMAT, "schema": SCHEMA, "findbib": __version__,
            "generated": time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()), **(meta or {})}
    con.executemany("INSERT INTO meta VALUES (?, ?)", sorted(info.items()))
    strings = _strings()
    n_entries = n_bytes = n_files = 0
    for fid, (rel, disk) in enumerate(files, 1):
        raw = open(disk, 'rb').read()
        text = raw.decode('utf-8')
        con.execute("INSERT INTO file VALUES (?, ?, ?, ?)", (fid, rel, len(raw), hashlib.sha256(raw).hexdigest()))
        for seq, blk in enumerate(parse(text)):
            con.execute("INSERT INTO block VALUES (?, ?, ?, ?)", (fid, seq, blk[0], blk[1]))
            if blk[0] != 'entry':
                continue
            r = _row(blk[2], strings)
            n = (norm(r["key"]), norm(r["author"]), norm(r["title"]), norm(r["venue_string"]),
                 norm(r["year"]), norm(r["keywords"]))
            cur = con.execute("INSERT INTO entry (file, seq, key, type, year, author, title, venue, venue_string,"
                              " keywords, doi, url, n_key, n_names, n_title, n_venue, n_year, n_keywords)"
                              " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (fid, seq, r["key"], r["type"], r["year"], r["author"], r["title"], r["venue"],
                               r["venue_string"], r["keywords"], r["doi"], r["url"], *n))
            con.execute("INSERT INTO search (rowid, n_key, n_names, n_title, n_venue, n_year, n_keywords)"
                        " VALUES (?,?,?,?,?,?,?)", (cur.lastrowid, *n))
            n_entries += 1
        n_bytes += len(raw)
        n_files += 1
    con.commit()
    for fid, rel, sha in con.execute("SELECT id, path, sha256 FROM file").fetchall():
        if hashlib.sha256(_file_bytes(con, fid)).hexdigest() != sha:
            con.close()
            os.remove(tmp)
            raise ValueError(f"{rel}: not rebuilt byte for byte from its blocks")
    con.execute("INSERT INTO search(search) VALUES ('optimize')")
    con.commit()
    con.execute("VACUUM")
    con.close()
    os.replace(tmp, out_path)
    return {"files": n_files, "entries": n_entries, "bytes": n_bytes}


def _file_bytes(con: sqlite3.Connection, fid: int) -> bytes:
    return ''.join(r[0] for r in con.execute("SELECT raw FROM block WHERE file = ? ORDER BY seq", (fid,))).encode('utf-8')


def is_search_db(path: str) -> bool:
    """A search database (meta.format), not a findbib index or another SQLite file."""
    try:
        with open(path, 'rb') as f:
            if f.read(16) != b'SQLite format 3\x00':
                return False
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM meta WHERE key = 'format'").fetchone()
        finally:
            con.close()
        return bool(row) and row[0] == FORMAT
    except (OSError, sqlite3.DatabaseError):
        return False


def files_of(path: str) -> List[Tuple[str, int, str]]:
    """The .bib files a database was built from: (path as published, size, sha256)."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return [tuple(r) for r in con.execute("SELECT path, size, sha256 FROM file")]
    finally:
        con.close()


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def rebuild_file(db_path: str, rel: str) -> bytes:
    """The .bib file *rel* (path as published), byte for byte, from the database."""
    con = sqlite3.connect(db_path)
    try:
        row = con.execute("SELECT id FROM file WHERE path = ?", (rel,)).fetchone()
        if row is None:
            raise KeyError(rel)
        return _file_bytes(con, row[0])
    finally:
        con.close()


class Hit(dict):
    """An entry found: key, type, year, author, title, venue, doi, url, file, db, score."""


def _score(tokens: List[str], h: dict, n: tuple) -> float:
    """The ranking of Library.search on the fields searched here (n: the n_ columns)."""
    n_key, n_author, n_title, n_venue, _n_year, n_kw = n
    yr = re.sub(r'\D', '', h['year'] or '')[:4]
    score = 0.0
    for t in tokens:
        w = ' ' + t
        if YEAR_RE.match(t) and yr == t:
            score += 6
        elif w in n_author:
            score += 5 if (w + ' ') in n_author else 4
        elif w in n_title:
            score += 4 if (w + ' ') in n_title else 3
        elif w in n_venue:
            score += 4 if (w + ' ') in n_venue else 3
        elif t in n_key:
            score += 2
        elif w in n_kw:
            score += 0.5
        else:
            score += 1
    return score


class SearchDBs:
    """The search databases of a data folder (``*.sqlite`` written by :func:`build`)."""

    def __init__(self, paths: Iterable[str]) -> None:
        self.cons: List[Tuple[str, sqlite3.Connection]] = []
        for p in sorted(paths):
            con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, check_same_thread=False)
            try:
                meta = dict(con.execute("SELECT key, value FROM meta"))
            except sqlite3.DatabaseError:
                con.close()
                continue
            if meta.get('format') == FORMAT and meta.get('schema') == SCHEMA:
                self.cons.append((p, con))
            else:
                con.close()

    def close(self) -> None:
        for _p, con in self.cons:
            con.close()
        self.cons = []

    def __len__(self) -> int:
        return len(self.cons)

    def counts(self) -> Tuple[int, int]:
        """(entries, files) of the databases."""
        n = f = 0
        for _db, con in self.cons:
            n += con.execute("SELECT count(*) FROM entry").fetchone()[0]
            f += con.execute("SELECT count(*) FROM file").fetchone()[0]
        return n, f

    _COLS = "e.key, e.type, e.year, e.author, e.title, e.venue, e.venue_string, e.keywords, e.doi, e.url, f.path"
    _NCOLS = "e.n_key, e.n_names, e.n_title, e.n_venue, e.n_year, e.n_keywords"

    def _hit(self, row, db: str) -> Hit:
        h = Hit(zip(("key", "type", "year", "author", "title", "venue", "venue_string", "keywords",
                     "doi", "url", "file"), row))
        h["db"] = db
        return h

    def _by_ids(self, sql: str, args: tuple, limit: int) -> List[Hit]:
        out = []
        for db, con in self.cons:
            for row in con.execute(f"SELECT {self._COLS} FROM entry e JOIN file f ON f.id = e.file WHERE {sql} "
                                   "LIMIT ?", (*args, limit)):
                out.append(self._hit(row, db))
        out.sort(key=lambda h: (-int(re.sub(r'\D', '', h['year'] or '')[:4] or 0), h['key'].lower()))
        return out[:limit]

    def search(self, q: str, limit: int = 8) -> List[Hit]:
        """As Library.search: a DOI (or doi.org link) or a URL is looked up as such, never word by
        word; a DOI being typed finds the entries whose DOI starts with it."""
        from .search import identifier_of
        ident = identifier_of(q)
        if ident is not None:
            kind, value = ident
            if kind == 'url':
                return self._by_ids("e.url = ? OR e.url = ?", (value.rstrip('/'), value.rstrip('/') + '/'), limit)
            v = value.lower()
            exact = self._by_ids("e.doi = ?", (v,), limit)
            return exact or self._by_ids("e.doi >= ? AND e.doi < ?", (v, v + '\uffff'), limit)
        tokens = norm(q).split()
        if not tokens or max(map(len, tokens)) < 2:     # "a": most of the library
            return []
        match = ' AND '.join(f'"{t}"*' for t in tokens)
        exact = q.strip().lower()
        found: Dict[str, tuple] = {}                    # key -> (score, year, db, rowid)
        for db, con in self.cons:
            rows = con.execute(f"SELECT e.id, e.key, e.year, {self._NCOLS} FROM search JOIN entry e "
                               "ON e.id = search.rowid WHERE search MATCH ? ORDER BY rank LIMIT ?", (match, CAP))
            for rid, key, year, *n in rows:
                k = key.lower()
                if k not in found:
                    yr = re.sub(r'\D', '', year or '')[:4]
                    found[k] = (_score(tokens, {"year": year}, n) + (1000 if k == exact else 0),
                                int(yr or 0), db, rid)
            if exact not in found:                       # the key typed in full
                row = con.execute("SELECT id, year FROM entry WHERE key = ? COLLATE NOCASE", (q.strip(),)).fetchone()
                if row:
                    found[exact] = (1000.0, int(re.sub(r'\D', '', row[1] or '')[:4] or 0), db, row[0])
        best = sorted(found.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))[:limit]
        cons = dict(self.cons)
        out = []
        for _k, (score, _yr, db, rid) in best:
            row = cons[db].execute(f"SELECT {self._COLS} FROM entry e JOIN file f ON f.id = e.file "
                                   "WHERE e.id = ?", (rid,)).fetchone()
            h = self._hit(row, db)
            h["score"] = score
            out.append(h)
        return out

    def get(self, key: str) -> Optional[Tuple[Hit, str]]:
        """The entry *key* and its BibTeX text exactly as in its .bib file."""
        for db, con in self.cons:
            row = con.execute(f"SELECT {self._COLS}, b.raw FROM entry e JOIN file f ON f.id = e.file "
                              "JOIN block b ON b.file = e.file AND b.seq = e.seq WHERE e.key = ? COLLATE NOCASE",
                              (key,)).fetchone()
            if row:
                return self._hit(row[:-1], db), row[-1]
        return None

    def find_doi(self, doi: str) -> Optional[Tuple[Hit, str]]:
        for db, con in self.cons:
            row = con.execute("SELECT key FROM entry WHERE doi = ?", (doi.strip().lower(),)).fetchone()
            if row:
                return self.get(row[0])
        return None
