"""Lossless BibTeX parser (from the findbib prototype, unchanged).

Splits a .bib file into an ordered list of blocks:
  - ('text',  raw)            : anything outside an @-command (comments, blank lines)
  - ('entry', raw, parsed)    : an @type{key, field = value, ...}
  - ('string', raw, parsed)   : an @string{name = value}
Concatenating every block's raw text gives back the file byte for byte.

A value is parsed into parts, each part being one of
  ('braced', inner) ('quoted', inner) ('number', text) ('macro', name)
joined by '#'.
"""
import re

NAME_RE = re.compile(r'[^\s"#%\'(),={}]+')


class ParseError(Exception):
    pass


def _skip_ws(s, i):
    n = len(s)
    while i < n and s[i] in ' \t\r\n':
        i += 1
    return i


def _read_braced(s, i):
    """s[i] == '{'; return (inner, index after closing brace)."""
    assert s[i] == '{'
    depth = 0
    j = i
    n = len(s)
    while j < n:
        c = s[j]
        if c == '\\' and j + 1 < n:      # \{ and \} do not count
            j += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    raise ParseError(f'unbalanced braces starting at {i}')


def _read_quoted(s, i):
    assert s[i] == '"'
    depth = 0
    j = i + 1
    n = len(s)
    while j < n:
        c = s[j]
        if c == '\\' and j + 1 < n:
            j += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        elif c == '"' and depth == 0:
            return s[i + 1:j], j + 1
        j += 1
    raise ParseError(f'unterminated quote starting at {i}')


def _read_value(s, i):
    """Return (parts, index after value)."""
    parts = []
    while True:
        i = _skip_ws(s, i)
        c = s[i]
        if c == '{':
            inner, i = _read_braced(s, i)
            parts.append(('braced', inner))
        elif c == '"':
            inner, i = _read_quoted(s, i)
            parts.append(('quoted', inner))
        else:
            m = NAME_RE.match(s, i)
            if not m:
                raise ParseError(f'bad value at {i}: {s[i:i+40]!r}')
            tok = m.group(0)
            parts.append(('number' if tok.isdigit() else 'macro', tok))
            i = m.end()
        j = _skip_ws(s, i)
        if j < len(s) and s[j] == '#':
            i = j + 1
            continue
        return parts, i


def _parse_body(s, i, close):
    """Parse 'key, f = v, ...' (entry) up to the closing delimiter."""
    i = _skip_ws(s, i)
    m = re.compile(r'[^,\s}]+').match(s, i)
    if not m:
        raise ParseError(f'missing key at {i}')
    key = m.group(0)
    i = m.end()
    fields = []
    trailing_comma = False
    while True:
        i = _skip_ws(s, i)
        if s[i] == close:
            return key, fields, trailing_comma, i + 1
        if s[i] != ',':
            raise ParseError(f'expected , or {close} at {i}: {s[i:i+40]!r} (entry {key})')
        i = _skip_ws(s, i + 1)
        if s[i] == close:
            trailing_comma = True
            return key, fields, trailing_comma, i + 1
        m = NAME_RE.match(s, i)
        if not m:
            raise ParseError(f'bad field name at {i}: {s[i:i+40]!r} (entry {key})')
        fname = m.group(0)
        i = _skip_ws(s, m.end())
        if s[i] != '=':
            raise ParseError(f'expected = at {i} (entry {key}, field {fname})')
        parts, i = _read_value(s, i + 1)
        fields.append((fname, parts))


def parse(text):
    blocks = []
    i = 0
    n = len(text)
    last = 0
    at_re = re.compile(r'@[ \t]*([A-Za-z]+)[ \t]*([{(])')
    while True:
        m = at_re.search(text, i)
        if not m:
            break
        # in BibTeX, '@' starts a command anywhere outside entries
        start = m.start()
        kind = m.group(1)
        opener = m.group(2)
        close = '}' if opener == '{' else ')'
        j = m.end()
        lk = kind.lower()
        if lk == 'comment':
            # @comment{...}: keep verbatim as text
            if opener == '{':
                _, j = _read_braced(text, j - 1)
            i = j
            continue
        if start > last:
            blocks.append(('text', text[last:start]))
        # BibTeX does NOT treat '%' as a comment: '% @STRING{...}' is active.
        line_start = text.rfind('\n', 0, start) + 1
        percent_line = text[line_start:start].lstrip().startswith('%')
        if lk == 'string':
            j = _skip_ws(text, j)
            mm = NAME_RE.match(text, j)
            name = mm.group(0)
            j = _skip_ws(text, mm.end())
            assert text[j] == '=', (start, text[start:start+80])
            parts, j = _read_value(text, j + 1)
            j = _skip_ws(text, j)
            assert text[j] == close
            j += 1
            blocks.append(('string', text[start:j], {'kind': kind, 'name': name, 'parts': parts, 'percent_line': percent_line}))
        elif lk == 'preamble':
            parts, j = _read_value(text, j)
            j = _skip_ws(text, j)
            assert text[j] == close
            j += 1
            blocks.append(('preamble', text[start:j], {'kind': kind, 'parts': parts}))
        else:
            key, fields, tc, j = _parse_body(text, j, close)
            blocks.append(('entry', text[start:j], {
                'type': kind, 'key': key, 'fields': fields, 'trailing_comma': tc, 'percent_line': percent_line}))
        last = i = j
    if last < n:
        blocks.append(('text', text[last:]))
    assert ''.join(b[1] for b in blocks) == text
    return blocks


def render_value(parts):
    out = []
    for k, v in parts:
        if k == 'braced':
            out.append('{' + v + '}')
        elif k == 'quoted':
            out.append('"' + v + '"')
        else:
            out.append(v)
    return ' # '.join(out)
