"""BMVC (British Machine Vision Association, DOIs 10.5244/C.<volume>.<paper>, up to 2015).

Crossref names the proceedings "Procedings of the British Machine Vision Conference
2015" (sic), which no string matches: the booktitle is c-bmvc, with the month and city
of the edition as in the findbib library.  Since 2016, BMVC papers have no DOI."""
from __future__ import annotations

BMVC_EDITIONS = {2015: ('sep', 'city-swansea')}


def apply_bmvc_special_case(entry: dict) -> None:
    if not entry.get('doi', '').lower().startswith('10.5244/c.'):
        return
    entry['booktitle'] = 'c-bmvc'
    entry['ENTRYTYPE'] = 'inproceedings'
    entry.pop('journal', None)
    year = str(entry.get('year', ''))
    if year.isdigit() and int(year) in BMVC_EDITIONS:
        entry['month'], entry['address'] = BMVC_EDITIONS[int(year)]
    # the key ends with the acronym of the venue, from the booktitle
    entry['ID'] = entry.get('ID', '').rsplit('-', 1)[0] if entry.get('ID', '').endswith('-pbmvc') \
        else entry.get('ID', '')
