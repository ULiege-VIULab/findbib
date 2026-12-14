"""Fuzzy (Levenshtein) matching of journal / proceedings / address / publisher names
against the strings of strings.bib that can be used in the field."""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, Optional, Tuple

import Levenshtein as lev

from .log import debug, warn
from .strings import acronym_of_name, strings_for


def best_match(name: str, abbr: Dict[str, str]) -> Tuple[float, str]:
    """Return ``(best_ratio, best_key)`` of the best Levenshtein match for *name*."""
    best_ratio = 0.0
    best_key   = ''
    for k, v in abbr.items():
        ratio = lev.ratio(name, v)
        if ratio > best_ratio:
            best_ratio = ratio
            best_key   = k
    return best_ratio, best_key


# Same cleaning as `make string` (suggest_strings.py) in the bibliography.
_ORDINAL = (r"(?:\d+\s*(?:st|nd|rd|th)|(?:(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[- ]?)?"
            r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)|tenth|eleventh|twelfth|"
            r"thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|"
            r"twentieth|thirtieth|fortieth|fiftieth|sixtieth)")
_EVENT = r"(?:conference|symposium|workshop|congress|meeting)"


def clean_booktitle(text: str) -> str:
    """The booktitle without year, ordinal, "Proceedings of the" or year after
    the acronym: "Proceedings of the 34th ACM International Conference on
    Multimedia (MM '26)" gives "ACM International Conference on Multimedia (MM)"."""
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?<!\w)['\u2019`]?(?:19|20)\d\d\b(?!\w)[\s:,-]*", "", text)
    text = re.sub(r"^(?:in\s+)?proceedings\s+of\s+(?:the\s+)?(?=.*%s)" % _EVENT, "", text, flags=re.I)
    if re.search(r"\b%s\s+(?:\w+\s+){0,4}?(?:annual|international|conference|symposium|workshop|"
                 r"congress|meeting|asian|european|ieee|acm)" % _ORDINAL, text, re.I):
        text = re.sub(r"\b%s\b\s*" % _ORDINAL, "", text, flags=re.I)
    text = re.sub(r"\(\s*([A-Za-z][\w\s/&-]*?)[\s'\u2019`-]*(?:\d\d)?\s*\)", r"(\1)", text)
    text = re.sub(r"[\s,]+(?:V|Vol|Volume)\.?\s*\d+$", "", text, flags=re.I)    # KDD 2025: "... V.1"
    return re.sub(r"\s+", " ", text).strip(" ,;")


def _norm(text: str, parentheses: bool = True) -> str:
    """Lower case, without accents, LaTeX, punctuation, "and" or leading "the"."""
    text = re.sub(r"\\[A-Za-z]+\s*|[\\{}]", "", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower().replace("&", " and ")
    if not parentheses:
        text = re.sub(r"\([^()]*\)", " ", text)
    text = re.sub(r"[^a-z0-9()]+", " ", text)
    text = re.sub(r"\band\b", " ", text).strip()
    return re.sub(r"\s+", " ", re.sub(r"^the ", "", text)).strip()


def _without_international(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\binternational\b", " ", text)).strip()


def same_name(value: str, abbr: Dict[str, str]) -> str:
    """The only string whose value is *value* once both are normalised (first
    with, then without the parentheses, then also without "International": KDD
    dropped it in 2023), or ''."""
    for parentheses, drop in ((True, False), (False, False), (False, True)):
        target = _norm(value, parentheses)
        if drop:
            target = _without_international(target)
        if not target:
            continue
        found = [k for k, v in abbr.items()
                 if (_without_international(_norm(v, parentheses)) if drop
                     else _norm(v, parentheses)) == target]
        if len(found) == 1:
            return found[0]
        if found:
            return ''
    return ''


def _trailing_acronym(text: str) -> str:
    """The acronym between parentheses at the end ("... Computing (CLOUD)" -> "CLOUD"),
    in capitals, without punctuation, "Workshops" as "W" ("ICCV Workshops" -> "ICCVW");
    '' if none."""
    m = re.search(r"\(([^()]*)\)\s*$", text)
    if not m:
        return ''
    inside = re.sub(r"\s+Workshops?$", "W", m[1].strip(), flags=re.I)
    # one to three words, each with two capitals at least (ICCE-Taiwan, BioRob, IJ-ICT,
    # EuroS\&P, ICSR+AI, ASIA CCS); not a catalogue number of IEEE ("Cat. No.PR00662"),
    # nor "Volume 1: Long Papers" (ACL)
    words = inside.split()
    if not (1 <= len(words) <= 3 and all(re.fullmatch(r"[A-Za-z0-9&'/+\\-]+", w)
                                         and sum(c.isupper() for c in w) >= 2 for w in words)):
        return ''
    return re.sub(r"[^A-Z0-9]", "", inside.upper())


def same_acronym(value: str, abbr: Dict[str, str]) -> Dict[str, str]:
    """The strings of *abbr* that a venue ending in "(ACRONYM)" may be: those whose value
    ends in the same acronym, or, without an acronym in their value, whose name has it
    (c-ieee-iscas-past for "(ISCAS)").  Otherwise "Cloud Computing (CLOUD)" became
    "Cluster Computing (CLUSTER)" and "Communications (ICC)" "Telecommunications (ICT)".
    All of *abbr* if *value* does not end in an acronym."""
    acronym = _trailing_acronym(value)
    if not acronym:
        return abbr
    kept = {}
    for name, text in abbr.items():
        other = _trailing_acronym(text) or re.sub(r"[^A-Z0-9]", "", acronym_of_name(name).upper())
        if other == acronym:
            kept[name] = text
    return kept


def use_exact_string(entry: dict, field_name: str, abbr: Dict[str, str]) -> None:
    """Replace the value by the name of the string that has exactly this value."""
    value = entry.get(field_name, '')
    if value and value not in abbr:
        for name, text in strings_for(field_name, abbr).items():
            if text == value:
                entry[field_name] = name
                return


def abbreviate_field(entry: dict,
                      field_name: str,
                      abbr: Dict[str, str],
                      threshold: float,
                      *,
                      warn_below: Optional[float] = None) -> None:
    """
    If ``entry[field_name]`` is close enough to one of the values in *abbr*,
    replace it with the matching key.

    * *threshold* is the minimum Levenshtein ratio required;
    * below *warn_below* a visible message is printed so the user can verify
      the substitution manually.
    """
    if field_name not in entry:
        return
    name = entry[field_name]
    if name in abbr:                          # set by one of the handlers
        return
    abbr = strings_for(field_name, abbr)
    best_ratio, best_key = best_match(name, abbr)
    if best_ratio > threshold:
        debug(3, "Changing " + name + " by ")
        debug(3, abbr[best_key])
        if warn_below is not None and best_ratio < warn_below:
            warn(
                "\nVERIFY if correct: substituting\n\t"
                + name + " by\n\t " + abbr[best_key]
            )
        entry[field_name] = best_key


def abbreviate_journal(entry: dict, abbr: Dict[str, str]) -> None:
    """Replace ``journal`` with the name of its string when a close match exists."""
    if 'journal' not in entry:
        return

    if entry['journal'] in abbr:              # set by one of the handlers
        return
    abbr = same_acronym(entry['journal'], strings_for('journal', abbr))
    if not abbr:
        return
    best_ratio, best_key = best_match(entry['journal'], abbr)
    if best_ratio > 0:
        debug(
            2,
            "Current best match for [" + entry['journal'] + "]: "
            + abbr[best_key] + " ( " + best_key + ") -> " + str(best_ratio),
        )

    if best_ratio > 0.95 or (best_ratio > 0.8 and len(abbr[best_key]) > 40):
        debug(3, "Changing " + entry['journal'] + " by ")
        debug(3, abbr[best_key])
        if best_ratio < 0.98:
            warn(
                "\nIMPORTANT NOTE -- VERIFY if this is correct: substituting\n\t"
                + entry['journal'] + " by\n\t " + abbr[best_key]
            )
        entry['journal'] = best_key
        if 'shortjournalproceedings' in entry:
            del entry['shortjournalproceedings']


def abbreviate_booktitle(entry: dict, abbr: Dict[str, str]) -> None:
    """Strip any year from the booktitle and match it against the strings."""
    if 'booktitle' not in entry:
        return

    year = entry.get('year', '') + " "
    if year.strip() and year in entry['booktitle']:
        debug(2, "Found year in booktitle; removing it")
        debug(2, "\tBefore removing it " + entry['booktitle'])
        entry['booktitle'] = entry['booktitle'].replace(year, '')
        debug(2, "\tAfter removing it " + entry['booktitle'] + "\n")

    before = entry['booktitle']
    if before not in abbr:
        # only the strings with the same acronym, if the booktitle ends in one
        venues = same_acronym(clean_booktitle(before), strings_for('booktitle', abbr))
        found = same_name(clean_booktitle(before), venues)
        if found:
            debug(2, "Booktitle " + before + " is " + found)
            entry['booktitle'] = found
        elif venues:
            abbreviate_field(entry, 'booktitle', venues, threshold=0.8, warn_below=0.9)
    # BUGFIX: mirror abbreviate_journal's cleanup. Once booktitle has been
    # replaced by its abbreviation macro (e.g. "Computer Vision - ECCV 2024"
    # -> eccv), a leftover shortjournalproceedings field is redundant -- and
    # for Springer/LNCS series entries it was left in place, causing entries
    # like Somers2024Keypoint to carry a stale shortjournalproceedings field
    # not present in any other LNCS entry in the bibliography.
    if entry['booktitle'] != before and 'shortjournalproceedings' in entry:
        del entry['shortjournalproceedings']
