"""SQLite index of the .bib files of a data folder.

The index is a cache: it stores, for every .bib file, its parsed entries and
``@string`` definitions, so that start-up does not re-parse unchanged files.
Files are re-indexed one by one when their size or modification time
changes; deleting the index file is always safe.

Macros are stored unexpanded (as parser *parts*) and expanded when the
library is loaded, so that changing strings.bib never requires
re-indexing the other files.

``crossref`` is resolved when a file is indexed, within that file (the
libraries of findbib end each proceedings file with its ``@proceedings``
entry): an entry gets the fields of its parent that it does not have (as
BibTeX does, except title, doi, url...) and loses its ``crossref`` field, so
that it is shown, copied and saved complete.  A parent in another file is
left alone.  ``meta.rows`` tells which rows a cache holds: a cache written
before crossref was resolved is rebuilt.

Schema (``meta.format = findbib-index``, ``meta.schema = 1``)::

    meta  (key PRIMARY KEY, value)
    file  (path PRIMARY KEY, size, mtime_ns, n_entries, error)
    entry (file, seq, citekey, type, year, author, title, doi, url, bibtex, fields)
    macro (file, seq, name, parts)

``fields`` and ``parts`` are JSON: ``[[name, [[kind, text], ...]], ...]`` where
*kind* is ``braced``, ``quoted``, ``number`` or ``macro`` (see bibparse.py).
The same schema is used for prebuilt ``.sqlite`` files distributed through
``findbib update`` (see docs/manifest.md).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Tuple

from .bibparse import ParseError, parse, render_value
from .latex import latex_to_text

FORMAT = "findbib-index"
SCHEMA = 1
ROWS = "2"                      # 2: crossref resolved

#: Fields of a crossref parent that are never given to the child.
NOT_INHERITED = {'title', 'crossref', 'doi', 'url', 'eprint', 'eprinttype', 'dblp',
                 'keywords', 'fb-version', 'd2b-version', 'isbn', 'issn', 'key'}

_DDL = """
CREATE TABLE IF NOT EXISTS meta  (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS file  (path TEXT PRIMARY KEY, size INTEGER, mtime_ns INTEGER,
                                  n_entries INTEGER, error TEXT);
CREATE TABLE IF NOT EXISTS entry (file TEXT NOT NULL, seq INTEGER NOT NULL, citekey TEXT NOT NULL,
                                  type TEXT NOT NULL, year TEXT, author TEXT, title TEXT,
                                  doi TEXT, url TEXT, bibtex TEXT NOT NULL, fields TEXT NOT NULL,
                                  PRIMARY KEY (file, seq));
CREATE TABLE IF NOT EXISTS macro (file TEXT NOT NULL, seq INTEGER NOT NULL, name TEXT NOT NULL,
                                  parts TEXT NOT NULL, PRIMARY KEY (file, seq));
CREATE INDEX IF NOT EXISTS entry_key ON entry (citekey);
CREATE INDEX IF NOT EXISTS entry_doi ON entry (doi);
"""


@dataclass
class IndexReport:
    added: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)
    unchanged: int = 0
    errors: Dict[str, str] = field(default_factory=dict)


def discover(data_dir: str) -> Tuple[List[str], List[str]]:
    """Return (.bib files, .sqlite files) under *data_dir*, relative paths,
    sorted; hidden files and folders are skipped, and so are the
    ``abbreviation*.bib`` files of doi2bib and findbib 0.1.0, whose names are
    replaced by strings.bib and legacy.bib."""
    bibs, dbs = [], []
    if not os.path.isdir(data_dir):
        return bibs, dbs
    for root, dirs, files in os.walk(data_dir):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        for name in sorted(files):
            if name.startswith('.'):
                continue
            rel = os.path.relpath(os.path.join(root, name), data_dir)
            low = name.lower()
            if low.endswith('.bib'):
                if not low.startswith('abbreviation'):
                    bibs.append(rel)
            elif low.endswith('.sqlite'):
                dbs.append(rel)
    return bibs, dbs


def parse_tolerant(text: str) -> Tuple[List[tuple], List[str]]:
    """Parse *text*; if the whole file does not parse, parse it entry by entry
    (split before each line starting with '@') and skip the broken ones."""
    try:
        return parse(text), []
    except (ParseError, AssertionError, IndexError, AttributeError) as exc:
        first_error = str(exc) or exc.__class__.__name__
    blocks, errors = [], []
    chunks = re.split(r'(?m)^(?=[ \t]*@)', text)
    for chunk in chunks:
        try:
            blocks.extend(parse(chunk))
        except (ParseError, AssertionError, IndexError, AttributeError) as exc:
            head = chunk.strip().splitlines()[0][:80] if chunk.strip() else ''
            errors.append('%s: %s' % (head, exc or exc.__class__.__name__))
    if not errors:
        errors.append(first_error)
    return blocks, errors


def _value_text(parts) -> str:
    return ''.join(v for _, v in parts)


def _field_rank():
    from .doi.constants import BIBTEX_FIELD_ORDER
    order = [n.lower() for n in BIBTEX_FIELD_ORDER if n != 'ENTRYTYPE'] + ['dblp']
    return {n: i for i, n in enumerate(order)}


def resolve_crossrefs(entries: List[dict]) -> None:
    """Merge into each entry the fields of its crossref parent among *entries*
    (parsed entries of one file), in place; see the module docstring."""
    by_key = {e['key'].lower(): e for e in entries}
    rank = None
    for e in entries:
        names = {n.lower(): parts for n, parts in e['fields']}
        target = names.get('crossref')
        if target is None:
            continue
        parent = by_key.get(_value_text(target).strip().lower())
        if parent is None or parent is e:
            continue
        pnames = {n.lower(): (n, parts) for n, parts in parent['fields']}
        fields = [(n, p) for n, p in e['fields'] if n.lower() != 'crossref']
        for low, (n, parts) in pnames.items():
            if low not in names and low not in NOT_INHERITED:
                fields.append((n, parts))
        if 'booktitle' not in names and 'booktitle' not in pnames and 'title' in pnames:
            fields.append(('booktitle', pnames['title'][1]))     # biblatex's rule
        rank = rank or _field_rank()
        fields = [f for _i, f in sorted(enumerate(fields), key=lambda x: (
            rank.get(x[1][0].lower(), len(rank)), x[0]))]
        e['fields'] = fields
        e['raw'] = '@%s{%s,\n%s\n}' % (e['type'], e['key'], ',\n'.join(
            '\t%s = %s' % (n, render_value(p)) for n, p in fields))


def _rows_for(rel: str, text: str):
    blocks, errors = parse_tolerant(text)
    found = [b[2] for b in blocks if b[0] == 'entry']
    if any(n.lower() == 'crossref' for e in found for n, _p in e['fields']):
        for b in blocks:
            if b[0] == 'entry':
                b[2]['raw'] = b[1]
        resolve_crossrefs(found)
        blocks = [(b[0], b[2]['raw'], b[2]) if b[0] == 'entry' else b for b in blocks]
    entries, macros = [], []
    for blk in blocks:
        if blk[0] == 'string':
            p = blk[2]
            macros.append((rel, len(macros), p['name'], json.dumps(p['parts'], ensure_ascii=False)))
        elif blk[0] == 'entry':
            e = blk[2]
            f: Dict[str, str] = {}
            for name, parts in e['fields']:
                if name.lower() in ('author', 'editor'):     # {Paszke, Adam} # etal: the names
                    parts = [p for p in parts if p[0] != 'macro']
                f.setdefault(name.lower(), _value_text(parts))
            author = f.get('author') or f.get('editor') or ''
            entries.append((rel, len(entries), e['key'], e['type'], f.get('year'),
                            latex_to_text(author), latex_to_text(f.get('title', '')),
                            (f.get('doi') or '').strip().lower() or None,
                            (f.get('url') or '').strip() or None,
                            blk[1], json.dumps(e['fields'], ensure_ascii=False)))
    return entries, macros, errors


def connect(path: str, create: bool = True) -> sqlite3.Connection:
    if create:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        con = sqlite3.connect(path)
    else:
        con = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    return con


def _meta(con: sqlite3.Connection) -> Dict[str, str]:
    try:
        return dict(con.execute('SELECT key, value FROM meta'))
    except sqlite3.Error:
        return {}


def is_index(con: sqlite3.Connection) -> bool:
    meta = _meta(con)
    return meta.get('format') == FORMAT and meta.get('schema') == str(SCHEMA)


def update_index(data_dir: str, index_file: str, skip: Iterable[str] = ()) -> IndexReport:
    """Bring *index_file* up to date with the .bib files of *data_dir*, except *skip*
    (relative paths: the library files that a search database covers, searchdb.py)."""
    skip = set(skip)
    report = IndexReport()
    con = connect(index_file)
    try:
        if not is_index(con) or _meta(con).get('rows') != ROWS:
            con.executescript('DROP TABLE IF EXISTS meta; DROP TABLE IF EXISTS file; '
                              'DROP TABLE IF EXISTS entry; DROP TABLE IF EXISTS macro;')
        con.executescript(_DDL)
        con.execute("INSERT OR REPLACE INTO meta VALUES ('format', ?)", (FORMAT,))
        con.execute("INSERT OR REPLACE INTO meta VALUES ('schema', ?)", (str(SCHEMA),))
        con.execute("INSERT OR REPLACE INTO meta VALUES ('rows', ?)", (ROWS,))
        con.execute("INSERT OR REPLACE INTO meta VALUES ('data_dir', ?)", (os.path.abspath(data_dir),))
        known = {p: (s, m) for p, s, m in con.execute('SELECT path, size, mtime_ns FROM file')}
        bibs, _ = discover(data_dir)
        for rel in bibs:
            if rel in skip:
                continue
            st = os.stat(os.path.join(data_dir, rel))
            if known.pop(rel, None) == (st.st_size, st.st_mtime_ns):
                report.unchanged += 1
                continue
            with open(os.path.join(data_dir, rel), encoding='utf-8', errors='replace', newline='') as fh:
                text = fh.read()
            entries, macros, errors = _rows_for(rel, text)
            _delete(con, rel)
            con.executemany('INSERT INTO entry VALUES (?,?,?,?,?,?,?,?,?,?,?)', entries)
            con.executemany('INSERT INTO macro VALUES (?,?,?,?)', macros)
            con.execute('INSERT INTO file VALUES (?,?,?,?,?)',
                        (rel, st.st_size, st.st_mtime_ns, len(entries), '\n'.join(errors) or None))
            report.added.append(rel)
            if errors:
                report.errors[rel] = '\n'.join(errors[:20])
        for rel in known:                     # files that disappeared
            _delete(con, rel)
            report.removed.append(rel)
        con.commit()
    finally:
        con.close()
    return report


def _delete(con: sqlite3.Connection, rel: str) -> None:
    con.execute('DELETE FROM entry WHERE file = ?', (rel,))
    con.execute('DELETE FROM macro WHERE file = ?', (rel,))
    con.execute('DELETE FROM file WHERE path = ?', (rel,))


def read_index(path: str, prefix: str = '') -> Tuple[List[tuple], List[tuple], Dict[str, str]]:
    """Return (entries, macros, file errors) of an index; *prefix* is added to
    the file names (used for prebuilt .sqlite files)."""
    con = connect(path, create=False)
    try:
        if not is_index(con):
            raise ValueError('%s is not a findbib index' % path)
        entries = [(prefix + r[0],) + tuple(r[1:]) for r in con.execute(
            'SELECT file, seq, citekey, type, year, author, title, doi, url, bibtex, fields '
            'FROM entry ORDER BY file, seq')]
        macros = [(prefix + r[0],) + tuple(r[1:]) for r in con.execute(
            'SELECT file, seq, name, parts FROM macro ORDER BY file, seq')]
        errors = {prefix + p: e for p, e in con.execute('SELECT path, error FROM file WHERE error IS NOT NULL')}
    finally:
        con.close()
    return entries, macros, errors


def export_index(bib_files: Iterable[str], out_path: str) -> IndexReport:
    """Build a standalone index from explicit .bib files (for distribution)."""
    if os.path.exists(out_path):
        os.remove(out_path)
    report = IndexReport()
    con = connect(out_path)
    try:
        con.executescript(_DDL)
        con.execute("INSERT INTO meta VALUES ('format', ?)", (FORMAT,))
        con.execute("INSERT INTO meta VALUES ('schema', ?)", (str(SCHEMA),))
        con.execute("INSERT INTO meta VALUES ('rows', ?)", (ROWS,))
        for path in bib_files:
            rel = os.path.basename(path)
            with open(path, encoding='utf-8', errors='replace', newline='') as fh:
                entries, macros, errors = _rows_for(rel, fh.read())
            st = os.stat(path)
            con.executemany('INSERT INTO entry VALUES (?,?,?,?,?,?,?,?,?,?,?)', entries)
            con.executemany('INSERT INTO macro VALUES (?,?,?,?)', macros)
            con.execute('INSERT INTO file VALUES (?,?,?,?,?)',
                        (rel, st.st_size, st.st_mtime_ns, len(entries), '\n'.join(errors) or None))
            report.added.append(rel)
            if errors:
                report.errors[rel] = '\n'.join(errors[:20])
        con.commit()
    finally:
        con.close()
    return report

