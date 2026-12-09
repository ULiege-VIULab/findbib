"""Conference locations: curated ``city-...`` macros first, Nominatim (OpenStreetMap) last."""
from __future__ import annotations

from typing import Dict, Optional

import Levenshtein as lev

from .keys import _plain
from .log import debug, warn
from .record import http_get
from .settings import settings


def lookup_curated_city(city: str, abbr: Dict[str, str]) -> Optional[str]:
    """Match *city* against every curated ``city-...`` value in
    ``strings.bib`` and return the full hand-verified value
    (e.g. ``"Honolulu, Hawaii, USA"``) on a confident match, else ``None``.

    Only the text before the first comma in each ``city-`` value is
    compared against *city*, so this matches regardless of how much (or
    how little) detail the caller's own string carries -- it is used both
    for genuinely bare city names (``"Cancun"``) and for CrossRef strings
    that already have a comma but are still incomplete (``"Honolulu, HI"``
    has no country; ``"Las Vegas, NV, USA"`` is complete but does not match
    the curated ``"Las Vegas, Nevada, USA"`` closely enough for the later
    whole-string abbreviation pass to catch on its own). Matching is
    fuzzy (Levenshtein) to tolerate minor spelling/accent differences
    (e.g. ``"Cancun"`` vs. ``"Cancún"``), but the threshold is high because
    every candidate comes from a hand-verified table, so a confident match
    is safe to reuse as-is, silently.
    """
    # accents removed on both sides: "Montreal, QC" matches "Montr{\\'e}al, Canada"
    city_norm = _plain(city).strip().lower()
    if not city_norm:
        return None

    best_ratio = 0.0
    best_value: Optional[str] = None
    for key, value in abbr.items():
        if not key.startswith("city-"):
            continue
        head = _plain(value.split(",", 1)[0]).strip().lower()
        ratio = 1.0 if head == city_norm else lev.ratio(city_norm, head)
        if ratio > best_ratio:
            best_ratio = ratio
            best_value = value

    if best_ratio >= 0.85 and best_value is not None:
        debug(2, f"\tResolved city '{city}' via strings.bib -> {best_value}")
        return best_value
    return None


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
