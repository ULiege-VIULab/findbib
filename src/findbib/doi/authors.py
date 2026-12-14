"""Author-list utilities: "Last, First" normalisation and arXiv "et al." expansion."""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from .log import debug, warn
from .net import get_api_text


_PARTICLES = {"van", "von", "de", "der", "den", "del", "della", "degli", "di", "da", "dos",
              "das", "do", "du", "le", "la", "ten", "ter", "zu", "af", "av", "bin", "al",
              "el", "y", "st.", "dal", "lo"}
_SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}


def last_first(name: str) -> str:
    """'Marc Van Droogenbroeck' -> 'Van Droogenbroeck, Marc'; 'John Smith Jr.' ->
    'Smith, Jr., John'.  For a name given in one piece (dblp, NeurIPS): the
    particles before the last word are taken as part of the last name.  Shared
    with the findbib library, so that both give the same keys."""
    words = name.split()
    if len(words) < 2:
        return name
    suffix = ""
    if words[-1].lower() in _SUFFIXES and len(words) > 2:
        suffix = words.pop()
    i = len(words) - 1
    while i > 1 and words[i - 1].lower() in _PARTICLES:
        i -= 1
    last, first = " ".join(words[i:]), " ".join(words[:i])
    return f"{last}, {suffix}, {first}" if suffix else f"{last}, {first}"


def organize_authors(string: str) -> str:
    """
    Normalise an ``author`` field to the ``"Last, First and Last, First"`` form.

    If the string already contains commas the original form is preserved; if
    any entry is literally ``"et al."`` a warning is recorded (see log.warn).
    """
    if string.find('and et al.') != -1:
        warn("\nWARNING, there is an 'et al.' in the list of authors!!")

    # BUGFIX: "> 1" missed a one-letter last name in "Last, First" form ("M, SureshKumar"),
    # which was then split again into "SureshKumar, M," (a comma at the end of a name).
    if ',' in string:
        return string

    # BUGFIX: split on " and " (the word "and" inside "Alexander" cut the name),
    # and keep the particles in the last name: "van den Oord, A\"aron", not
    # "Oord, A\"aron van den".
    authors = re.split(r'\s+and\s+', string.strip())
    return " and ".join(last_first(a.strip()) for a in authors)


# Some arXiv entries truncate the author list with "... and et al.". For
# these, the pipeline produces TWO outputs:
#   1. short form: author ends with "et al" (no "and", no dot) and the
#      key gets a trailing "-etal".
#   2. full form: author list scraped from arxiv.org/abs/<eprint>, passed
#      through the utils/bib_ascii_fix.py substitution table so the names
#      look like the rest of bib/all.bib, and keyed with the normal key.
_ET_AL_TAIL_RE  = re.compile(r'\s*and\s+et\s+al\.?\s*$', re.IGNORECASE)


_ET_AL_ALONE_RE = re.compile(r'\bet\s+al\.?\s*$',        re.IGNORECASE)


_ARXIV_META_AUTHOR_RE = re.compile(
    r'<meta\s+name=["\']citation_author["\']\s+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)


_AUTHOR_ASCII_SUBSTITUTIONS: Dict[str, str] = {
    # Acute accent
    "á": r"{\'a}", "é": r"{\'e}", "í": r"{\'\i}", "ó": r"{\'o}", "ú": r"{\'u}",
    "ý": r"{\'y}", "ć": r"{\'c}", "ń": r"{\'n}", "ś": r"{\'s}", "ź": r"{\'z}",
    "Á": r"{\'A}", "É": r"{\'E}", "Í": r"{\'I}", "Ó": r"{\'O}", "Ú": r"{\'U}",
    "Ć": r"{\'C}", "Ń": r"{\'N}", "Ś": r"{\'S}", "Ź": r"{\'Z}",
    # Grave
    "à": r"{\`a}", "è": r"{\`e}", "ì": r"{\`\i}", "ò": r"{\`o}", "ù": r"{\`u}",
    "À": r"{\`A}", "È": r"{\`E}", "Ì": r"{\`I}", "Ò": r"{\`O}", "Ù": r"{\`U}",
    # Circumflex
    "â": r"{\^a}", "ê": r"{\^e}", "î": r"{\^\i}", "ô": r"{\^o}", "û": r"{\^u}",
    "ŵ": r"{\^w}", "ŷ": r"{\^y}",
    "Â": r"{\^A}", "Ê": r"{\^E}", "Î": r"{\^I}", "Ô": r"{\^O}", "Û": r"{\^U}",
    # Diaeresis / umlaut
    "ä": r'{\"a}', "ë": r'{\"e}', "ï": r'{\"\i}', "ö": r'{\"o}', "ü": r'{\"u}',
    "ÿ": r'{\"y}',
    "Ä": r'{\"A}', "Ë": r'{\"E}', "Ï": r'{\"I}', "Ö": r'{\"O}', "Ü": r'{\"U}',
    # Tilde
    "ã": r"{\~a}", "ñ": r"{\~n}", "õ": r"{\~o}",
    "Ã": r"{\~A}", "Ñ": r"{\~N}", "Õ": r"{\~O}",
    # Cedilla
    "ç": r"{\c{c}}", "Ç": r"{\c{C}}", "ş": r"{\c{s}}", "Ş": r"{\c{S}}", "ș": r"{\c{s}}", "Ș": r"{\c{S}}",
    "ţ": r"{\c{t}}", "Ţ": r"{\c{T}}", "ț": r"{\c{t}}", "Ț": r"{\c{T}}",
    # Caron / háček
    "č": r"{\v{c}}", "š": r"{\v{s}}", "ž": r"{\v{z}}", "ě": r"{\v{e}}",
    "ř": r"{\v{r}}", "ď": r"{\v{d}}", "ť": r"{\v{t}}", "ň": r"{\v{n}}",
    "ľ": r"{\v{l}}",
    "Č": r"{\v{C}}", "Š": r"{\v{S}}", "Ž": r"{\v{Z}}", "Ě": r"{\v{E}}",
    "Ř": r"{\v{R}}",
    # Breve
    "ă": r"{\u{a}}", "ĕ": r"{\u{e}}", "ğ": r"{\u{g}}", "ŭ": r"{\u{u}}",
    "Ă": r"{\u{A}}", "Ğ": r"{\u{G}}",
    # Ring
    "å": r"{\r{a}}", "Å": r"{\r{A}}", "ů": r"{\r{u}}", "Ů": r"{\r{U}}",
    # Double acute
    "ő": r"{\H{o}}", "ű": r"{\H{u}}", "Ő": r"{\H{O}}", "Ű": r"{\H{U}}",
    # Ogonek
    "ą": r"{\k{a}}", "ę": r"{\k{e}}", "Ą": r"{\k{A}}", "Ę": r"{\k{E}}",
    # Macron
    "ā": r"{\=a}", "ē": r"{\=e}", "ī": r"{\=\i}", "ō": r"{\=o}", "ū": r"{\=u}",
    "Ā": r"{\=A}", "Ē": r"{\=E}", "Ō": r"{\=O}", "Ū": r"{\=U}",
    # Stroke / slashed
    "ø": r"{\o}", "Ø": r"{\O}", "ł": r"{\l}", "Ł": r"{\L}",
    "đ": r"{\dj}", "Đ": r"{\DJ}",
    # Dot above
    "ż": r"{\.z}", "Ż": r"{\.Z}", "ė": r"{\.e}", "Ė": r"{\.E}",
    # Ligatures
    "æ": r"{\ae}", "Æ": r"{\AE}", "œ": r"{\oe}", "Œ": r"{\OE}", "ß": r"{\ss}",
    # Icelandic / other Latin
    "þ": r"{\th}", "Þ": r"{\TH}", "ð": r"{\dh}", "Ð": r"{\DH}",
    # Smart quotes / apostrophes (occasional in author middle names)
    "\u2018": "`",  "\u2019": "'",
    "\u201C": "``", "\u201D": "''",
    # Dashes occasionally used in hyphenated surnames
    "\u2013": "--", "\u2014": "---",
    "\u2010": "-",  "\u2011": "-", "\u2212": "-",
    # Spaces sometimes present in scraped HTML
    "\u00A0": "~",  "\u2009": " ",  "\u202F": "~",  "\u2007": " ",
    "\u200B": "",   "\u200C": "",   "\u200D": "",   "\uFEFF": "",
}


def author_list_has_et_al(author: str) -> bool:
    """True if *author* ends with an 'et al.' marker."""
    a = (author or '').strip()
    return bool(_ET_AL_TAIL_RE.search(a) or _ET_AL_ALONE_RE.search(a))


def normalise_et_al_tail(author: str) -> str:
    """Rewrite '... and et al.' / '... et al.' to '... et al'."""
    a = (author or '').strip()
    a = _ET_AL_TAIL_RE.sub(' et al', a)
    a = _ET_AL_ALONE_RE.sub('et al', a)
    return a


def fetch_arxiv_authors(eprint_id: str) -> Optional[List[str]]:
    """Return the full author list for arxiv.org/abs/<eprint_id>.

    Uses the per-author ``<meta name="citation_author">`` tags, which
    arXiv exposes on every abs page in canonical "Last, First" form.
    Returns ``None`` on any failure (network, parse).
    """
    url = f"https://arxiv.org/abs/{eprint_id}"
    try:
        html = get_api_text(url)
    except Exception as exc:
        debug(2, f"arxiv fetch failed for {url}: {exc}")
        return None
    authors = _ARXIV_META_AUTHOR_RE.findall(html)
    return authors or None


def apply_ascii_substitutions(text: str) -> str:
    """Replace every non-ASCII character in *text* with its LaTeX/BibTeX
    equivalent, using the inline ``_AUTHOR_ASCII_SUBSTITUTIONS`` table.

    This is a self-contained substitution loop — it never silently
    no-ops, so every scraped arXiv author written by
    :func:`build_arxiv_etal_full` is guaranteed to be ASCII-clean for
    every character in the table. Any code point that is *not* in the
    table is passed through unchanged and reported via ``printDEBUG`` so
    the user can add it.
    """
    if not text:
        return text
    out: List[str] = []
    missing: Dict[str, int] = {}
    for ch in text:
        if ord(ch) < 128:
            out.append(ch)
            continue
        repl = _AUTHOR_ASCII_SUBSTITUTIONS.get(ch)
        if repl is None:
            out.append(ch)
            missing[ch] = missing.get(ch, 0) + 1
        else:
            out.append(repl)
    if missing:
        for ch, n in sorted(missing.items(), key=lambda p: -p[1]):
            debug(2,
                f"ascii-fix: unhandled U+{ord(ch):04X} {ch!r} "
                f"(x{n}); add to _AUTHOR_ASCII_SUBSTITUTIONS")
    return "".join(out)


_AUTHOR_SPLIT_RE = re.compile(r'\s+and\s+', re.IGNORECASE)


def count_named_authors_before_et_al(author: str) -> int:
    """Count the explicitly-named authors in *author* before the 'et al.'
    marker.

    For example:
      "Cioppa and Deliège and et al."       -> 2
      "Smith, J. and Doe, J. and et al."    -> 2
      "Smith et al."                         -> 1  (single name before tail)
      "et al."                               -> 0
    """
    a = (author or '').strip()
    # Drop the tail in either of its forms.
    a = _ET_AL_TAIL_RE.sub('', a)
    a = _ET_AL_ALONE_RE.sub('', a)
    a = a.strip().rstrip(',').strip()
    if a.lower().endswith(' and'):
        a = a[:-4].rstrip()
    if not a:
        return 0
    parts = [p.strip() for p in _AUTHOR_SPLIT_RE.split(a) if p.strip()]
    return len(parts)


def build_arxiv_etal_short(entry: dict,
                           scraped: Optional[List[str]] = None) -> dict:
    """Return a *copy* of *entry* in which the author list is the first
    ``K`` scraped arXiv authors (canonical "Last, First" form, ASCII-
    cleaned) followed by ``et al``; the key gets ``-etal`` appended.

    ``K`` is the number of explicitly-named authors the original entry
    had before its "et al." marker, so the short form keeps the same
    visible length while gaining uniform "Last, First" formatting.

    If *scraped* is ``None`` (or empty), or if the original entry has
    no named authors, this falls back to the previous behaviour: the
    user-typed author list with its tail normalised to ``et al``. That
    way the short form is still emitted when the arXiv scrape fails.
    """
    short = dict(entry)
    k = count_named_authors_before_et_al(entry.get('author', ''))
    if scraped and k > 0:
        first_k = [apply_ascii_substitutions(a.strip())
                   for a in scraped[:k] if a and a.strip()]
        if first_k:
            short['author'] = ' and '.join(first_k) + ' et al'
        else:
            short['author'] = normalise_et_al_tail(entry.get('author', ''))
    else:
        short['author'] = normalise_et_al_tail(entry.get('author', ''))
    key = entry.get('ID', '')
    if not key.endswith('-etal'):
        key = key + '-etal'
    short['ID'] = key
    return short


def build_arxiv_etal_full(entry: dict,
                          scraped: Optional[List[str]] = None) -> Optional[dict]:
    """Return a *copy* of *entry* with only the ``author`` field replaced
    by the full arXiv author list in canonical "Last, First" form,
    joined by ``" and "``, and ASCII-cleaned via
    :func:`apply_ascii_substitutions`.

    *scraped* is the list previously obtained with
    :func:`fetch_arxiv_authors`; if ``None`` is supplied the function
    will scrape on its own. Returns ``None`` if scraping fails or the
    entry lacks an ``eprint`` field.

    All other fields — including ``ID``, ``title``, ``journal``, … —
    are preserved byte-for-byte; by the time this runs, the main
    pipeline has already finalised the key (with the ``-arxiv`` suffix)
    and the title braces, so rebuilding either one here would only
    undo that work.
    """
    if scraped is None:
        eprint = entry.get('eprint')
        if not eprint:
            return None
        scraped = fetch_arxiv_authors(eprint)
        if not scraped:
            return None
    if not scraped:
        return None
    cleaned = [apply_ascii_substitutions(a.strip())
               for a in scraped if a and a.strip()]
    if not cleaned:
        return None
    full = dict(entry)
    full['author'] = ' and '.join(cleaned)
    return full


# Names in capitals (IEICE gives "MAEJIMA, Ryoya"; some publishers the whole name):
# "Maejima, Ryoya".  Only a word whose letters are all capitals, with at least two
# letters; a given name without a vowel stays as it is (initials: "JM"), and so do
# the suffixes (II, III, IV).
_LATEX_LETTER_COMMANDS = {"O": "o", "AE": "ae", "OE": "oe", "L": "l", "AA": "aa",
                          "DJ": "dj", "TH": "th", "DH": "dh", "NG": "ng", "SS": "ss"}
_NAME_TOKEN = re.compile(r"\\[A-Za-z]+|\\.|[^\W\d_]|.", re.UNICODE)


def _letters(word: str) -> str:
    """The letters of *word*, without the LaTeX commands (\\"{U} -> U, \\O -> O)."""
    return "".join(t if t.isalpha() and len(t) == 1 else
                   (t[1:] if t[1:] in _LATEX_LETTER_COMMANDS else "")
                   for t in _NAME_TOKEN.findall(word))


def _is_capitals(word: str) -> bool:
    """A word in capitals: two letters or more, all capitals, no dot (an initial,
    "A.K.", "K.R", is not a word in capitals), not a suffix (II, III)."""
    letters = _letters(word)
    return ("." not in word and len(letters) >= 2 and letters.isupper()
            and word.lower().strip(",") not in _SUFFIXES)


def _has_vowel(word: str) -> bool:
    return any(c in "AEIOUY" for c in _letters(word).upper())


def _capitalise_word(word: str) -> str:
    """MAEJIMA -> Maejima, O'BRIEN -> O'Brien, JEAN-PIERRE -> Jean-Pierre,
    M{\\"U}LLER -> M{\\"u}ller, MCDONALD -> McDonald."""
    out, first = [], True
    for t in _NAME_TOKEN.findall(word):
        if t.startswith("\\") and len(t) > 1:
            if t[1:] in _LATEX_LETTER_COMMANDS:          # a letter: \O, \AE
                out.append(t if first else "\\" + _LATEX_LETTER_COMMANDS[t[1:]])
                first = False
            else:                                        # an accent: \", \H, \c
                out.append(t)
        elif t.isalpha():
            out.append(t.upper() if first else t.lower())
            first = False
        else:
            out.append(t)
            if t in "-'\u2019 ":
                first = True
    s = "".join(out)
    return re.sub(r"^Mc([a-z])", lambda m: "Mc" + m[1].upper(), s)


def fix_capitals_in_names(author: str) -> str:
    """The author field with the names in capitals written in the usual way
    ("MAEJIMA, Ryoya and SEI, Yuichi" -> "Maejima, Ryoya and Sei, Yuichi"), with a
    "VERIFY" warning that lists the changed names.

    Only a name divided as "Family, Given" (not an organisation between braces,
    {NVIDIA}, {NLLB Team}; not a name in one piece).  The family name is rewritten
    when all its words are in capitals and each has three letters or more and a vowel
    (MAEJIMA, LYU; not PVS, GNVV, AK, nor "LE Meur", "UR Rehman"); the given name only
    when the whole name is in capitals ("SMITH, GIDEON F."; not "Pang, Tony CY",
    "Moigne, Jacqueline LE"), and then its words of three letters or more with a vowel
    (not the initials JM, MY).  An initial with a dot (A.K., E.P) is never changed.  In
    a name all in capitals, a family name of two letters is rewritten too ("XU, MING")."""
    names = re.split(r"\s+and\s+", author.strip()) if author.strip() else []
    changed = []
    for i, name in enumerate(names):
        if name.lstrip().startswith("{") or "," not in name:
            continue
        parts = name.split(",")
        family, given = parts[0].split(" "), parts[-1].split(" ")
        fam_words = [w for w in family if _letters(w)]
        giv_words = [w for w in given if _letters(w) and "." not in w and len(_letters(w)) > 1]
        family_caps = bool(fam_words) and all(_is_capitals(w) for w in fam_words)
        whole_caps = family_caps and bool(giv_words) and all(_is_capitals(w) for w in giv_words)
        if not family_caps:
            continue
        if not whole_caps and not all(len(_letters(w)) >= 3 and _has_vowel(w) for w in fam_words):
            continue
        if whole_caps and not all(_has_vowel(w) for w in fam_words):
            continue
        parts[0] = " ".join(_capitalise_word(w) if _is_capitals(w) else w for w in family)
        if whole_caps:
            parts[-1] = " ".join(_capitalise_word(w) if _is_capitals(w) and len(_letters(w)) >= 3
                                 and _has_vowel(w) else w for w in given)
        new = ",".join(parts)
        if new != name:
            changed.append(f"{name} -> {new}")
            names[i] = new
    if not changed:
        return author
    warn("\nVERIFY if correct: names in capitals rewritten\n\t" + "\n\t".join(changed))
    return " and ".join(names)
