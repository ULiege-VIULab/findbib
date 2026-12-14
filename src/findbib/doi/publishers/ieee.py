"""IEEE (10.1109/) conferences: missing pages and location."""
from __future__ import annotations

import re
from typing import Dict

from ..crossref import crossref_event_location
from ..geo import geocode_bare_city, lookup_curated_city
from ..log import debug
from ..net import get_content


def handle_ieee(entry: dict, abbr: Dict[str, str]) -> None:
    """Fill in missing ``pages`` / ``address`` for IEEE conferences (``10.1109/...``)."""
    is_ieee_conf = (
        entry['doi'].find("10.1109/") > -1
        and 'booktitle' in entry
    )
    if not is_ieee_conf:
        return
    debug(2, "\nThis is an IEEE conference")

    # 1. Extract the start / end pages from the landing page ----------------
    if 'pages' not in entry or len(entry['pages']) < 1:
        debug(2, "\tTry to find missing pages of an IEEE conference")
        page = get_content(entry['url'])
        if re.search(r'startPage', page) and re.search(r'endPage', page):
            start = re.search(r'startPage\":\"(\d+)\"', page)
            end   = re.search(r'endPage\":\"(\d+)\"',   page)
            debug(3, start)
            debug(3, end)
            entry['pages'] = start[1] + "-" + end[1]
            debug(2, "\tFound page range = " + entry['pages'])
        else:
            debug(2, "\tCould not find missing page range")

    # 2. Extract the conference location ------------------------------------
    # Primary source: CrossRef's ``event.location`` field (see
    # crossref_event_location). Falls back to scraping ``confLoc`` off the
    # IEEE Xplore landing page -- the original approach -- for the rare
    # record that has no CrossRef event block but a reachable page. The
    # generic whole-string lookup against strings.bib
    # (``city-...`` strings) still runs later in get_entry(), but it is a
    # blunt instrument (Levenshtein on the *whole* address), so it is not
    # enough on its own: CrossRef city-only fragments like "Honolulu, HI"
    # are too far (ratio 0.667) from the curated "Honolulu, Hawaii, USA" to
    # clear that step's 0.8 threshold. So the city name is always matched
    # against the curated table here first, regardless of whether CrossRef's
    # string already has a comma -- only a fully bare city with no curated
    # match falls through to geocoding.
    if 'address' not in entry or len(entry['address']) < 1:
        debug(2, "\tTry to find missing conference location of an IEEE conference")
        location = crossref_event_location(entry['doi'])
        if location:
            # the whole location: its state or country tells apart the cities of the
            # same name (Cambridge, MA)
            curated = lookup_curated_city(location, abbr)
            if curated:
                location = curated
            elif ',' not in location:
                # Fully bare city (no curated match either) -- last resort.
                debug(2, f"\tCrossRef location '{location}' has no country; geocoding")
                geocoded = geocode_bare_city(location)
                if geocoded:
                    location = geocoded
            entry['address'] = location
            debug(2, "\tFound conference location (CrossRef) = " + entry['address'])
        else:
            debug(2, "\tCrossRef had no event location; trying the landing page")
            page = get_content(entry['url'])
            if re.search(r'confLoc', page):
                debug(2, "\tTrying to extract the confLoc data")
                loc = re.search(r'confLoc\":\"([\w,\s]+)\"', page)
                if loc:
                    entry['address'] = loc[1]
                    debug(2, "\tFound conference location (landing page) = " + entry['address'])
                else:
                    debug(2, "\tCould not find conference location")
            else:
                debug(2, "\tCould not find conference location")
