"""Final serialisation of the entry (field order, months, macros, braces in titles)."""
from __future__ import annotations

import re
from typing import Dict

import bibtexparser
from bibtexparser.bwriter import BibTexWriter

from .constants import BIBTEX_FIELD_ORDER, FINAL_STRING_FIXES, MONTH_CAPITALISATION
from .titles import protect


def _strip_braces_around_strings(bibtex_str: str, abbr: Dict[str, str]) -> str:
    """Remove the braces that ``bibtexparser`` wraps around ``@string`` names."""
    for abbr_key in abbr:
        bibtex_str = bibtex_str.replace(
            '= {' + str(abbr_key) + '}',
            '= '  + str(abbr_key),
        )
    return bibtex_str


def _brace_special_words_in_title(bibtex_str: str) -> str:
    """Braces around the words of the *title* whose capitals must be kept ({ViT},
    {Bayesian}, {2D/3D}): titles.protect, the rule of the findbib library too.

    BUGFIX: every listed word was replaced anywhere in the line, inside other words
    too ("{Mali}gnant", "{Polish}ing", "Pix{Mamba}"), and words with inner capitals
    that are not listed ({LLMs}, {NeRF}, {LiDAR}) were not protected.
    """
    def fix(m: "re.Match[str]") -> str:
        return m[1] + protect(m[2]) + m[3]
    return re.sub(r"^(\ttitle = \{)(.*)(\},?)$", fix, bibtex_str, count=1, flags=re.M)


def format_as_bibtex(db, abbr: Dict[str, str]) -> str:
    """Serialise *db* to a canonical BibTeX string ready to be printed."""
    # A url that would only repeat the DOI (https://doi.org/<doi>) is not
    # written: shorter entries, and styles that print both show the link once.
    for entry in db.entries:
        if entry.get('doi') and 'url' in entry:
            del entry['url']

    writer = BibTexWriter()
    writer.indent         = '\t'
    writer.display_order  = BIBTEX_FIELD_ORDER
    bibtex_str = bibtexparser.dumps(db, writer)

    # Month literals
    for src, dst in MONTH_CAPITALISATION.items():
        bibtex_str = bibtex_str.replace(src, dst)

    # Remove {} around any @string name
    bibtex_str = _strip_braces_around_strings(bibtex_str, abbr)

    # Small string clean-ups
    for src, dst in FINAL_STRING_FIXES:
        bibtex_str = bibtex_str.replace(src, dst)

    # Add braces around acronyms / names / etc. on the title line
    bibtex_str = _brace_special_words_in_title(bibtex_str)
    return bibtex_str
