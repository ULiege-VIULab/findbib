"""IOP Publishing (10.1088/): Conference Series."""
from __future__ import annotations

from ..log import debug


def handle_iop(entry: dict) -> None:
    """In-place fix-up for IOP Publishing DOIs (``10.1088/...``)."""
    if entry['doi'].find("10.1088/") <= -1:
        return

    debug(2, "Found IOP publisher -> check for article Conference Series")
    if 'booktitle' not in entry:
        return

    if 'Conference Series' in entry['booktitle']:
        debug(2, "Found IOP Conference Series")
        entry['series'] = "s-iop-jpcs"

    # These are intentionally left for manual inspection by the user.
    entry['booktitle'] = "CHECK THIS BY HAND"
    entry['pages']     = "CHECK THIS BY HAND"
    for stale in ('number', 'address', 'shortjournalproceedings'):
        if stale in entry:
            del entry[stale]
