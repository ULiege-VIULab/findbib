"""Preprint servers, dispatched by DOI prefix (arXiv, bioRxiv, SSRN, Zenodo...)."""
from __future__ import annotations

from typing import Callable, List, Tuple

from .log import debug


def _tag_as_preprint(entry: dict,
                     id_suffix: str,
                     journal:   str,
                     eprinttype: str) -> dict:
    """Shared body for every "tag this entry as preprint server X" handler."""
    entry['ID']         = entry['ID'] + "-" + id_suffix
    entry['ENTRYTYPE']  = "article"
    entry['journal']    = journal
    entry['keywords']   = ''
    entry['eprinttype'] = eprinttype
    return entry


def handle_arXiV(entry: dict) -> dict:
    debug(2, "arXiv entry")
    number = entry['doi'].replace("10.48550/ARXIV.", "")
    _tag_as_preprint(entry, "arxiv", "e-arxiv", "arXiv")
    entry['volume'] = "abs/" + number
    entry['eprint'] = number
    entry['doi']    = entry['doi'].replace("ARXIV", "arXiv")
    entry['url']    = "https://doi.org/" + entry['doi']
    return entry


def handle_bioRxiv(entry: dict) -> dict:
    debug(2, "bioRxiv entry")
    _tag_as_preprint(entry, "bioRxiv", "e-biorxiv", "bioRxiv")
    entry['publisher'] = "Cold Spring Harbor Laboratory"
    return entry


def handle_PREPRINT(entry: dict) -> dict:
    debug(2, "PREPRINT entry")
    return _tag_as_preprint(entry, "preprint", "e-preprint", "PREPRINT")


def handle_preprintMDPI(entry: dict) -> dict:
    debug(2, "Preprint entry")
    return _tag_as_preprint(entry, "preprint", "e-preprint", "Preprint")


def handle_PsyArXiv(entry: dict) -> dict:
    debug(2, "PsyArXiv entry")
    return _tag_as_preprint(entry, "psyarxiv", "e-psyarxiv", "PsyArXiv")


def handle_ssrn(entry: dict) -> dict:
    debug(2, "SSRN entry")
    return _tag_as_preprint(entry, "ssrn", "e-ssrn", "SSRN")


def handle_sportRxiv(entry: dict) -> dict:
    debug(2, "SportRxiv entry")
    return _tag_as_preprint(entry, "sportrxiv", "e-sportrxiv", "SportRxiv")


def handle_TechRxiv(entry: dict) -> dict:
    debug(2, "TechRxiv entry")
    return _tag_as_preprint(entry, "techrxiv", "e-techrxiv", "TechRxiv")


def handle_research_archive(entry: dict) -> dict:
    debug(2, "Research Archive of Rising Scholars entry")
    return _tag_as_preprint(
        entry,
        "rars",
        "e-rars",
        "Research Archive of Rising Scholars",
    )


def handle_zenodo(entry: dict) -> dict:
    debug(2, "Zenodo entry")
    _tag_as_preprint(entry, "zenodo", "Zenodo", "zenodo")
    entry['publisher'] = "Zenodo"
    return entry


# Mapping ``DOI prefix -> preprint handler`` used by the main pipeline.
PREPRINT_HANDLERS: List[Tuple[str, Callable[[dict], dict]]] = [
    ("10.48550/", handle_arXiV),            # arXiv
    ("10.1101/",  handle_bioRxiv),          # bioRxiv
    ("10.58445/", handle_research_archive), # Research Archive of Rising Scholars
    ("10.21203/", handle_PREPRINT),         # Research Square
    ("10.20944/", handle_preprintMDPI),     # MDPI Preprints
    ("10.31234/", handle_PsyArXiv),         # PsyArXiv
    ("10.51224/", handle_sportRxiv),        # SportRxiv
    ("10.2139/",  handle_ssrn),             # SSRN
    ("10.36227/", handle_TechRxiv),         # TechRxiv
    ("10.5281/",  handle_zenodo),           # Zenodo
]


def apply_preprint_handlers(entry: dict) -> dict:
    """Run every preprint-server handler whose DOI prefix matches."""
    for prefix, handler in PREPRINT_HANDLERS:
        if prefix in entry['doi']:
            entry = handler(entry)
    return entry
