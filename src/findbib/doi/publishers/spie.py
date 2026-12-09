"""SPIE (10.1117/): proceedings wrongly typed as journal articles."""
from __future__ import annotations

import re

from ..log import debug
from ..net import get_content


def handle_spie(entry: dict) -> None:
    """In-place fix-up for SPIE Proceedings DOIs (``10.1117/...``)."""
    is_spie = (
        entry['doi'].find("10.1117/") > -1
        and 'booktitle' not in entry
        and entry['doi'].find("jei") <= -1
    )
    if not is_spie:
        return

    debug(2, "Found SPIE entry wrongly considered as a journal instead of proceedings")
    entry['ENTRYTYPE'] = "inproceedings"
    entry['booktitle'] = entry['journal']
    debug(2, "\tdeleting journal entry")
    del entry['journal']
    entry['publisher'] = "SPIE"
    entry['series']    = "s-spie-proc"
    entry['keywords']  = ''
    page = get_content(entry['url'])
    volume_match = re.search(r'citation_volume\"\scontent=\"(.+)\"', page)
    # BUGFIX: guard against a missing ``citation_volume`` meta tag instead of
    # unconditionally calling ``.group(1)`` (which would raise AttributeError).
    if volume_match:
        entry['volume'] = volume_match.group(1)
