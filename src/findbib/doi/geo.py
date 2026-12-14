"""Conference locations: curated ``city-...`` macros first, Nominatim (OpenStreetMap) last."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Set


from .constants import CITY_ALIASES, REGION_NAMES
from .keys import _plain
from .log import debug, warn
from .record import http_get
from .settings import settings


def _city_key(text: str) -> str:
    """Lowercase letters and digits only, without accents: "Xi'an" -> "xian",
    "Montr{\\'e}al" -> "montreal"."""
    return re.sub(r"[^a-z0-9]", "", _plain(text).lower())


def _regions(text: str) -> Set[str]:
    """The parts after the city ("MA, USA" -> {"massachusetts", "usa"})."""
    keys = (_city_key(part) for part in text.split(","))
    return {REGION_NAMES.get(k, k) for k in keys if k}


def _country(location: str) -> str:
    """The last part of a location: "Cambridge, MA, USA" -> "usa"."""
    last = _city_key(location.rsplit(",", 1)[-1]) if "," in location else ""
    return REGION_NAMES.get(last, last)


def city_string(location: str, abbr: Dict[str, str]) -> Optional[str]:
    """The name of the ``city-`` string of *location*, or None.

    The city (before the first comma) must be the city of the string once both are
    without accents, spaces and punctuation ("Xi'an" is "Xian"), or one of its other
    names (constants.CITY_ALIASES: Bengaluru, Torino), or without a final "City"
    ("Taichung City").  Not a close name: Levenshtein made Bruges of Brussels, Toulon of
    Toulouse, Bamberg of Hamburg (the country weighs much in "Toulon, France").  Several
    strings of the same city (Cambridge, Massachusetts or England): the one whose
    state or country is in *location*; none if *location* does not say which."""
    head, _, rest = location.partition(",")
    key = _city_key(head)
    if not key:
        return None
    cities = {name: value for name, value in abbr.items() if name.startswith("city-")}
    found: List[str] = []
    for k in (key, CITY_ALIASES.get(key, ""),
              re.sub(r"city$", "", key) if key.endswith("city") else ""):
        if k:
            found = [n for n, v in cities.items() if _city_key(v.split(",", 1)[0]) == k]
            if found:
                break
    if len(found) > 1:
        regions = _regions(rest)
        found = [n for n in found if regions & _regions(cities[n].partition(",")[2])]
    elif found and rest.strip():
        # one string of this name, but in another country: "Cambridge, Massachusetts,
        # USA" is not city-cambridge-uk, "Plymouth, England, United Kingdom" not
        # city-plymouth-usa (a state alone, "Montreal, QC", does not say the country)
        countries = {_country(v) for v in cities.values()}
        country = _country(location)
        if country in countries and country != _country(cities[found[0]]):
            found = []
    if len(found) == 1:
        debug(2, f"\tCity of '{location}' -> {found[0]}")
        return found[0]
    return None


def lookup_curated_city(location: str, abbr: Dict[str, str]) -> Optional[str]:
    """The hand-verified value of the ``city-`` string of *location* (the city alone,
    "Cancun", or with a state or a country, "Honolulu, HI"): "Honolulu, Hawaii, USA";
    None if there is none (see city_string)."""
    name = city_string(location, abbr)
    return abbr[name] if name else None


def abbreviate_city(entry: dict, field_name: str, abbr: Dict[str, str]) -> None:
    """Replace the address (or location) by the name of its ``city-`` string."""
    value = entry.get(field_name, "")
    if value and value not in abbr:
        name = city_string(value, abbr)
        if name:
            entry[field_name] = name


def geocode_bare_city(city: str) -> Optional[str]:
    """Best-effort Nominatim (OpenStreetMap) lookup turning a bare city name
    into ``"City, Country"``. Not hand-verified -- short or generic city
    names are genuinely ambiguous to a geocoder (e.g. a query for "Rhodes
    Island" can match a tiny island in the Philippines rather than Rhodes,
    Greece) -- so a hit is flagged with a "VERIFY" message, the same
    convention used elsewhere in this script for low-confidence
    substitutions. Returns ``None`` on any failure or empty result.
    """
    try:
        geo = http_get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": city,
                "format": "jsonv2",
                "addressdetails": 1,
                "limit": 1,
                "accept-language": "en",
            },
            headers={"User-Agent": settings.user_agent(contact=True)},
            timeout=10,
        )
        geo.raise_for_status()
        results = geo.json()
        if results:
            country = results[0].get("address", {}).get("country")
            if country:
                located = f"{city}, {country}"
                warn(
                    "\nVERIFY if correct: geocoded bare conference location\n\t"
                    + city + " to\n\t " + located
                )
                return located
    except Exception as exc:
        debug(2, f"\tGeocoding lookup failed for {city!r}: {exc}")
    return None
