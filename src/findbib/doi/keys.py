"""Citation keys: ``AuthorYEARTitleWord[-acronym]``, with the acronym of the venue."""
from __future__ import annotations

import re
import unicodedata
from typing import List, Tuple

from .log import debug
from .strings import OWNERS, VENUE_TYPES, acronym_of_name, load_strings, string_type


# LaTeX-accent noise that must be stripped from the generated BibTeX key.
_KEY_REPLACEMENTS: List[Tuple[str, str]] = [
    (' ',  ''),   (':',  ''),   (',',  ''),   ('-',  ''),
    ('\u2019', ''), ('\"', ''),  ("'",  ''),
    ("{\\a}",   'a'), ("{\\`a}", 'a'), ("{\\~a}", 'a'), ("{\\aa}", 'a'),
    ("{\\c}",   'c'), ("{\\cc}", 'c'),
    ("{\\e}",   'e'), ("{\\'e}", 'e'), ("{\\`e}", 'e'),
    ('{\\i}',   'i'), ('{\\\\i}', 'i'),
    ('{\\"o}',  'o'), ('{\\o}',   'o'),
    ('{\\u}',   'u'), ('\\U',     'U'),
    ('{\\vc}',  'c'),
    ('{\\.z}',  'z'),
]


def sanitize_key(key: str) -> str:
    """A BibTeX key of letters and digits only (accents and LaTeX commands removed)."""
    # BUGFIX: a non-breaking space made the entry unreadable, and \'e left a
    # backslash in the key; LaTeX rejects the other characters.  Dots are
    # legal but odd in a key ("R.2018Divide", "Zhang2019AETVs."): removed too.
    key = re.sub(r'[\s#%&$~.]+', '', _plain(key))
    for needle, repl in _KEY_REPLACEMENTS:
        key = key.replace(needle, repl)
    # Only letters and digits: "(Optimal)", "Pl@ntNet", "M^4I", "SAVi++" broke \cite
    # or BibTeX tools (the "-acronym" of the venue is appended afterwards).
    return re.sub(r'[^A-Za-z0-9]', '', key)


_SMALL_WORDS = frozenset("a an and at by for from in into of on the to with de la le les des du "
                         "et der die das und el en di".split())


def _plain(text: str) -> str:
    """The text without accents, LaTeX commands or braces."""
    text = re.sub(r"\\(?:[`'^\"~=.]|[rvuckH](?=[\s{]))\s*\{?\\?([A-Za-z])\}?", r'\1', text)
    text = re.sub(r'\\(ss|o|O|l|L|i|ae|AE|oe|OE|aa|AA)\b\s*', r'\1', text)
    text = re.sub(r'\\[A-Za-z]+\s*|[\\{}]', '', text)
    text = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in text if not unicodedata.combining(c))


def venue_acronym(venue: str) -> str:
    """Acronym of a venue: from the name of its string (``j-ieee-tip`` -> ``tip``),
    else the one between parentheses, else the initials (one word: the word)."""
    if string_type(venue) in VENUE_TYPES and venue in load_strings():
        return acronym_of_name(venue)
    for name, value in load_strings().items():
        if value == venue and string_type(name) in VENUE_TYPES:
            return acronym_of_name(name)
    text = _plain(venue)
    m = re.search(r"\s[\u2013-]+\s+([A-Z][A-Za-z]*[A-Z])(?:\s+\d{4})?$", text)     # "... - ECCV 2024"
    if m:
        return m[1].lower()
    for found in reversed(re.findall(r"\(([A-Za-z0-9][A-Za-z0-9/&.+-]*)[^()]*\)", text)):
        letters = re.sub(r'[^A-Za-z]', '', found)
        if sum(c.isupper() for c in letters) >= 2:      # not "Sensors (Basel)"
            return letters.lower()
    text = re.sub(r'\([^()]*\)', ' ', text.split(':')[0])
    text = re.sub(r'(?i)^\s*proceedings of (the )?', '', text)
    text = re.sub(r'\b[IVX]{2,}\b|\s[IVX]\s*$', ' ', text)                          # Optics XI
    words = [w.lower() for w in re.findall(r"(?<![\w'\u2019])[A-Za-z]+", text)]
    words = [w for w in words if w not in _SMALL_WORDS]
    words = [w for w in words if w not in OWNERS and w != 'cvf'] or words
    return words[0] if len(words) == 1 else ''.join(w[0] for w in words)


def append_venue_to_key(entry: dict) -> None:
    """End the citation key with the acronym of the proceedings, journal or series."""
    for field in ('booktitle', 'journal', 'series'):
        venue = entry.get(field, '').strip()
        if not venue or venue == 'CHECK THIS BY HAND':
            continue
        suffix = venue_acronym(venue)
        if suffix:
            if not entry['ID'].lower().endswith('-' + suffix):
                entry['ID'] += '-' + suffix
            return


def clean_title(title: str) -> str:
    """Basic title clean-up that must happen before the key is built from it."""
    replacements = [
        ("{",              ''),
        ("}",              ''),
        ("\\textendash ",  '-'),
        ("\\textendash",   '-'),
        ("\\textemdash",   ' --- '),
        ("\\textdollar",   '$'),
        ('&amp;',          '&'),          # see 10.1109/access.2021.3108565
        ("  ",             ' '),
    ]
    for src, dst in replacements:
        title = title.replace(src, dst)
    return title


_GROUP_WORDS = (r"team|group|consortium|collaboration|project|labs?|ai|inc\.?|research|foundation|"
                r"institute|committee|society|initiative|contributors|community|organization|"
                r"organisation|alliance|network|corporation|company|ltd\.?|llc|gmbh")
_GROUP_RE = re.compile(r"^[^,{}]+\s(?:%s)$" % _GROUP_WORDS, re.I)


def brace_groups(author: str) -> str:
    """Brace the names of groups (``Gemini Team``, ``Meta AI``, ``Qwen Team``): without
    braces, BibTeX reads "Team" as a surname.  A group is a name without comma, of
    several words, whose last word is a group word; persons are written "Last, First".
    arXiv lists of a team ("NVIDIA: A. Basant, ..."; DataCite: "Workshop, BigScience and :
    and Scao, Teven Le"): the name before a punctuation-only name is the team, braced in its
    own order ({BigScience Workshop}, {NVIDIA}); the punctuation is dropped."""
    names = re.split(r"\s+and\s+", (author or "").strip())
    out = []
    for i, n in enumerate(names):
        if not re.search(r"\w", n):
            continue
        if i + 1 < len(names) and not re.search(r"\w", names[i + 1]) and not n.startswith("{"):
            last, _, first = n.partition(",")
            out.append("{" + (f"{first.strip()} {last.strip()}" if first.strip() else n.strip()) + "}")
        else:
            out.append("{" + n + "}" if _GROUP_RE.match(n.strip()) else n)
    return " and ".join(out)


def first_author_name(author: str) -> str:
    """Surname of the first author ("Last, First"), the group name of a braced
    group ({Gemini Team}), or the only name of a person known by one name (Najeebullah)."""
    first = re.split(r"\s+and\s+", (author or "").strip())[0].strip()
    if first.startswith("{") and first.endswith("}"):
        return first[1:-1]
    return first.split(",")[0]


def build_bibtex_key(entry: dict) -> str:
    """
    Compose a readable BibTeX key: ``AuthorYEARFirstTitleWord`` (with a second
    title word appended when the first one is too short).
    """
    entry['title'] = clean_title(entry['title'])

    first_author_lastname = first_author_name(entry['author'])
    first_title_word      = entry['title'].split()[0]
    new_key = first_author_lastname + entry['year'] + first_title_word

    # Extend the key if the first title word is too short (length <= 3).
    if len(first_title_word) <= 3:
        debug(2, "Current ID of this entry (" + new_key + ") is too short")
        words = entry['title'].split()
        # BUGFIX: the original checked ``len(words) >= 1`` but then indexed
        # ``words[1]``, which crashes when the title contains a single word.
        # We now correctly require at least two words before appending one.
        if len(words) >= 2:
            new_key = new_key + words[1].capitalize()
        else:
            debug(2, "Current title is too short to add some extra content")

    return sanitize_key(new_key)
