"""CVPR / CVPRW: conference city from the yearly table."""
from __future__ import annotations

import re

from ..constants import CVPR_CITY_BY_YEAR
from ..log import debug, warn

# Strings that denote CVPR or CVPR Workshops, with their variants (-past, -society...).
CVPR_STRINGS = ('c-ieee-cvpr', 'w-ieee-cvprw', 'w-ieee-cvsports')


def is_cvpr(booktitle: str) -> bool:
    return any(booktitle == s or booktitle.startswith(s + '-') for s in CVPR_STRINGS)


def apply_cvpr_special_case(entry: dict) -> None:
    """Populate the ``address`` of CVPR(W) entries from the yearly lookup."""
    if 'booktitle' not in entry:
        return
    if re.fullmatch(r"CVPR (?:19|20)\d{2}", entry['booktitle'].strip()):
        entry['booktitle'] = 'c-ieee-cvpr-past'       # Crossref names CVPR 2011 "CVPR 2011"
    if is_cvpr(entry['booktitle']) and 'year' in entry:
        # BUGFIX: doi2bib raised KeyError for a year missing from the table
        # (e.g. 2026) and when shortjournalproceedings was absent.
        city = CVPR_CITY_BY_YEAR.get(int(entry['year']))
        if city:
            entry['address'] = city
            debug(2, "Found CVPR(W) and adding address " + entry['address'])
        else:
            warn("VERIFY: no CVPR city known for " + entry['year']
                 + " (add it to CVPR_CITY_BY_YEAR)")
        entry['keywords'] = ''
        entry.pop('shortjournalproceedings', None)
        entry.setdefault('pages', '')
