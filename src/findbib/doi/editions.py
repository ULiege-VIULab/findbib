"""The month and the city of the conferences of the findbib library (data/editions.tsv,
written by ``findbib-lib editions``): a conference paper gets those of its edition,
not the month of publication that Crossref gives (AAAI 2020: April, for February).
An edition without month (ICPR 2020, held in January 2021) has none.  The DOI prefix
of the edition finds a paper whose year is that of the publication (ICPR 2020: doi.org
gives 2021): it gets the year of the edition, in its key too.  No number with a volume
(the issue of the AAAI proceedings): BibTeX styles warn."""
from __future__ import annotations

from importlib import resources
from typing import Dict, List, Optional, Tuple

#: (booktitle, year) -> (month, address, DOI prefix)
_EDITIONS: Optional[Dict[Tuple[str, int], Tuple[str, str, str]]] = None


def _table() -> Dict[Tuple[str, int], Tuple[str, str, str]]:
    global _EDITIONS
    if _EDITIONS is None:
        _EDITIONS = {}
        try:
            text = (resources.files("findbib") / "data" / "editions.tsv").read_text("utf-8")
        except (FileNotFoundError, OSError):
            text = ""
        for line in text.splitlines():
            cells = line.split("\t") + [""]
            if line.startswith("#") or len(cells) < 5 or not cells[1].isdigit():
                continue
            _EDITIONS[(cells[0], int(cells[1]))] = (cells[2], cells[3], cells[4])
    return _EDITIONS


def edition_of(booktitle: str, year: str, doi: str = "") -> Optional[Tuple[int, str, str]]:
    """(year, month, address) of the edition, or None."""
    table = _table()
    if str(year).isdigit() and (booktitle, int(year)) in table:
        return (int(year),) + table[(booktitle, int(year))][:2]
    doi = doi.lower()
    found: List[Tuple[int, str, str]] = [
        (y, m, a) for (b, y), (m, a, prefix) in table.items()
        if b == booktitle and prefix and doi.startswith(prefix)]
    return found[0] if len(found) == 1 else None


def apply_library_edition(entry: dict) -> None:
    """Year, month and address of the conference edition, as in the findbib library."""
    if entry.get('ENTRYTYPE', '').lower() != 'inproceedings':
        return
    found = edition_of(entry.get('booktitle', ''), entry.get('year', ''), entry.get('doi', ''))
    if not found:
        return
    year, month, entry['address'] = str(found[0]), found[1], found[2]
    old_year = entry.get('year', '')
    if old_year != year:
        entry['year'] = year
        if old_year and 'ID' in entry:
            entry['ID'] = entry['ID'].replace(old_year, year, 1)
    if month:
        entry['month'] = month
    else:
        entry.pop('month', None)            # ICPR 2020: the month of 2021 would be wrong
    if entry.get('volume') and entry.get('number'):
        # BibTeX styles cannot print both in @inproceedings (AAAI: volume 34, issue 04)
        del entry['number']
