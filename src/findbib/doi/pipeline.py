"""The DOI pipeline: doi.org content negotiation, then publisher-specific fix-ups."""
from __future__ import annotations

import re

import bibtexparser
from bibtexparser.bparser import BibTexParser
from bibtexparser.customization import homogenize_latex_encoding

from .authors import (author_list_has_et_al, build_arxiv_etal_full, build_arxiv_etal_short,
                      fetch_arxiv_authors, fix_capitals_in_names,
                      organize_authors)
from .crossref import crossref_work, crossref_work_type
from .formatting import format_as_bibtex
from .geo import abbreviate_city
from .keys import append_venue_to_key, brace_groups, build_bibtex_key
from .log import debug, warn
from .matching import abbreviate_booktitle, abbreviate_field, abbreviate_journal
from .net import api_headers
from .pages import paper_number, wants_empty_pages
from .preprints import apply_preprint_handlers
from .publishers.acm import handle_ACM
from .editions import apply_library_edition
from .publishers.bmvc import apply_bmvc_special_case
from .publishers.cvpr import apply_cvpr_special_case
from .conferences.neurips import apply_neurips_special_case
from .publishers.ieee import handle_ieee
from .publishers.iop import handle_iop
from .publishers.spie import handle_spie
from .publishers.springer import apply_springer_cv_case, handle_springer
from .record import current, http_get
from .settings import FB_VERSION, settings
from .strings import load_strings
from .titles import fix_capitals_in_title


class DoiError(RuntimeError):
    """The DOI could not be resolved or its metadata could not be parsed."""


def _fetch_raw_bibtex(doi: str) -> str:
    """Retrieve the raw BibTeX payload for *doi* from ``doi.org``."""
    url = f"https://doi.org/{doi}"
    debug(2, "Fetching " + url)

    # DOI content negotiation (https://citation.crosscite.org/docs.html):
    # doi.org forwards the request to the registration agency of the DOI
    # (Crossref, DataCite, mEDRA...), which returns BibTeX.
    raw = http_get(
        url,
        headers=api_headers(Accept='text/x-bibliography;style=bibtex'),
        timeout=settings.doi_timeout,
    )

    if raw.status_code != 200:
        debug(
            2,
            "The returned status code of the metadata server is wrong: "
            + str(raw.status_code) + " instead of 200"
        )
    else:
        debug(
            2,
            "\treturn code of the fetched metadata is ok ("
            + str(raw.status_code) + "); proceeding with analysis",
        )
        debug(3, "Raw content is " + raw.content.decode('utf-8'))

    if not (raw.ok and raw.status_code == 200):
        # BUGFIX: the doi2bib message had one %s for two arguments, so it
        # raised a TypeError instead of this message.
        raise DoiError(
            "Could not get data for \"%s\" from doi.org (status code %s)" %
            (url, raw.status_code)
        )
    return raw.content.decode('utf-8')


def _parse_bibtex(content: str, doi: str):
    """Return a ``BibDatabase`` parsed from *content* with a few quirks applied."""
    parser = BibTexParser()
    parser.customization  = homogenize_latex_encoding
    parser.common_strings = True
    # Some arXiv IDs contain spaces -> replace the key by a placeholder.
    if doi.find("10.48550/") > -1:
        content = re.sub("{(.*), title", "{IDToBeReplaced, title", content)

    # Some IEEE references encode ``month=sep`` instead of ``month={sep}``.
    # See 10.1109/ICRCV59470.2023.10329030.
    content = re.sub("month=([a-z]+)", "month={\\1}", content)
    content = re.sub("month=June", "month=Jun", content)
    content = re.sub("month=July", "month=Jul", content)
    content = re.sub("month=Sept", "month=Sep", content)

    db = bibtexparser.loads(content, parser=parser)
    if len(db.entries) >= 1:
        return db

    debug(2, "\nRaw content is " + content + "\n")
    raise DoiError("This is a misformed BibTeX entry: " + content[:200])


def _normalise_base_entry(entry: dict) -> None:
    """Cleanup operations that happen on every entry, regardless of publisher."""
    # Springer (Crossref) puts non-breaking spaces in titles ("for\u00a0Dense ViT"):
    # plain spaces, in every field (they also hid words from the brace protection)
    for name, value in list(entry.items()):
        if isinstance(value, str) and '\u00a0' in value:
            entry[name] = value.replace('\u00a0', ' ')
    # Old IEEE proceedings: "IEEE Comput. Soc. Press", "IEEE Comput. Soc" ("Sco." too) ----
    if re.match(r"^IEEE Comput(?:er|\.)? S(?:oc|co)(?:\.|iety)?(?: Press)?$", entry.get('publisher', '').strip()):
        entry['publisher'] = "IEEE Computer Society"
    # Authors -----------------------------------------------------------------
    # Names in capitals (IEICE: "MAEJIMA, Ryoya"): "Maejima, Ryoya", before the key
    entry['author'] = fix_capitals_in_names(organize_authors(entry['author']))

    # Title: drop the leading { and trailing } around capitalised letters -----
    entry['title'] = re.sub(r'\{', '', entry['title'])
    entry['title'] = re.sub(r'\}', '', entry['title'])
    # Title in capitals ("DEEP LEARNING FOR ..."): in title case
    entry['title'] = fix_capitals_in_title(entry['title'])

    # Crossref occasionally returns ``http://dx.doi.org`` instead of HTTPS.
    if 'url' in entry:
        entry['url'] = re.sub(r'http://dx.doi.org', 'https://doi.org', entry['url'])

    # Journal -----------------------------------------------------------------
    if 'journal' in entry:
        if '&amp;' in entry['journal']:
            debug(2, "Replacing &amp by & in the journal name")
            entry['journal'] = entry['journal'].replace('&amp;', '&')

        # Crossref is not always well-formatted and sometimes tags
        # conference/workshop papers as ``journal``.
        #
        # BUGFIX: Springer DOIs (10.1007/...) are exempted here. This
        # generic check used to fire on any Springer series entry whose
        # CrossRef journal title contains "Conference" (e.g. LNEE chapters
        # in "Proceedings of the ... Conference"), deleting `journal`
        # *before* `handle_springer` runs. Since `handle_springer` only
        # acts when `journal` is still present, this silently skipped
        # series/volume/booktitle detection for every such entry, leaving
        # it as a plain inproceedings with the raw, unabbreviated CrossRef
        # title as booktitle and no series/volume at all.
        # `handle_springer` performs the equivalent (but more accurate,
        # meta-tag-driven) conversion itself further down the pipeline, so
        # Springer DOIs are left untouched here.
        is_springer_doi = entry.get('doi', '').find("10.1007/") > -1
        looks_like_proceedings = (
            ('onference' in entry['journal']) or ('orkshop' in entry['journal'])
        )

        # BUGFIX: the substring check above misses conference container
        # titles that don't literally contain "Conference"/"Workshop" (e.g.
        # "OCEANS 2024 - Singapore"). For those, ask CrossRef's own JSON
        # record directly: if it says ``type == "proceedings-article"``,
        # trust that over the mistyped bibtex CrossRef itself handed back.
        # Confirmed live for 10.1109/oceans51537.2024.10682154 (see
        # crossref_work_type docstring). Only queried when the cheap
        # substring check already missed and the entry isn't Springer
        # (Springer's own handler does this more accurately later), to
        # avoid an extra CrossRef hit on every single entry.
        if not is_springer_doi and not looks_like_proceedings:
            if crossref_work_type(entry.get('doi', '')) == "proceedings-article":
                debug(
                    2,
                    "\tCrossRef type is 'proceedings-article' but bibtex was "
                    "'article'; converting to inproceedings",
                )
                looks_like_proceedings = True

        if not is_springer_doi and looks_like_proceedings:
            entry['ENTRYTYPE'] = "inproceedings"
            entry['booktitle'] = entry['journal']
            del entry['journal']
            if entry.get('address') is None:
                entry['address'] = ''

    # Month -------------------------------------------------------------------
    if 'month' in entry:
        entry['month'] = entry['month'].lower()


def _sanitize_after_key(entry: dict) -> None:
    """Extra clean-up (doi / url / title / field removal) after the key is built."""
    entry['doi']   = entry['doi'].replace("\\",               "")
    entry['url']   = entry['url'].replace("\\",               "")
    entry['title'] = entry['title'].replace("\\textquotesingle ", "'")
    entry['title'] = entry['title'].replace("\\textquotedblleft",  "``")
    entry['title'] = entry['title'].replace("\\textquotedblright", "''")
    entry['title'] = entry['title'].replace("\n",                 "")
    entry['title'] = entry['title'].replace("\\&lt;title\\&gt;",  "")   # old SPIE
    entry['title'] = entry['title'].replace("\\&lt;/title\\&gt;", "")   # old SPIE

    # The words whose capitals must be kept get their braces when the entry is
    # formatted (formatting -> titles.protect).  BUGFIX: they were braced here by a
    # replace anywhere in the title, inside other words too ("{LLM}s", "{SARS}teer",
    # "{{SAR}L}").

    # Drop noisy fields.
    for stale in ('abstractnote', 'issn', 'isbn'):
        if stale in entry:
            del entry[stale]

    # Always ensure a ``keywords`` key exists.
    entry.setdefault('keywords', '')

    # Stamp the script version that produced this entry (see FB_VERSION).
    entry['fb-version'] = FB_VERSION


_MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')


def _issue_date(entry: dict) -> None:
    """Year and month of the issue of a journal article (Crossref ``published-print``),
    not of its online publication, which doi.org gives: an IJCV article of volume 132
    (2024) was online in August 2023.  As dblp and the findbib library, so the keys agree."""
    if entry.get('ENTRYTYPE', '').lower() != 'article' or not entry.get('volume') \
            or not entry.get('doi'):
        return
    message = crossref_work(entry['doi'], optional=True)
    if not message or message.get('type') != 'journal-article':
        return
    if message.get('article-number'):
        entry['_article_number'] = message['article-number']   # IJCV 2026: 62, IET: e70022
    parts = ((message.get('published-print') or {}).get('date-parts') or [[]])[0]
    if not parts or not parts[0]:
        return
    entry['year'] = str(parts[0])
    if len(parts) > 1 and 1 <= parts[1] <= 12:
        entry['month'] = _MONTHS[parts[1] - 1]


_IEEE_PROCEEDINGS_DOI = re.compile(r"^10\.1109/[a-z0-9-]+\.((?:19|20)\d{2})\.", re.I)


def _year_from_doi(entry: dict) -> None:
    """Some old IEEE proceedings have no date in Crossref (CVPR 2005: 10.1109/CVPR.2005.177);
    their DOI holds the year of the conference.  Not for journals: there, the year of the
    DOI is often that of the submission (10.1109/TIP.2010.2101613 was published in 2011)."""
    if entry.get('year') or entry.get('ENTRYTYPE', '').lower() != 'inproceedings':
        return
    m = _IEEE_PROCEEDINGS_DOI.match(entry.get('doi', '').strip())
    if m:
        entry['year'] = m[1]
        debug(1, f"year {m[1]} taken from the DOI (none registered)")


def get_entry(doi: str) -> str:
    """
    Return a fully-formatted BibTeX string for *doi*.

    This is the entry point used by the CLI; it orchestrates the end-to-end
    pipeline.  The steps below are numbered to make the pipeline easy to follow.
    """

    # 1. Fetch and parse ----------------------------------------------------
    content = _fetch_raw_bibtex(doi)
    tape = current()
    if tape is not None:
        tape.raw = content                        # saved by record.py
    db      = _parse_bibtex(content, doi)
    entry   = db.entries[0]

    debug(2, "Just fetched: ")
    debug(2, entry)
    missing = [f for f in ('title', 'author') if not entry.get(f, '').strip()]
    if missing:
        # The registration agency sometimes holds incomplete metadata
        # (seen: an IEEE CVPR 2025 DOI with only pages, year and publisher).
        raise DoiError("The metadata registered for " + doi + " has no "
                       + " and no ".join(missing) + ": " + content.strip()[:200])

    # 2. Base normalisation -------------------------------------------------
    _normalise_base_entry(entry)

    # 2b. A journal article: the year and month of its issue -----------------
    _issue_date(entry)

    # 2c. No year registered (old IEEE proceedings): the year of the DOI ----
    _year_from_doi(entry)

    # 3. Build a nice BibTeX key --------------------------------------------
    if 'year' not in entry:
        warn("Problem: no year in the fields of doi")
        debug(2, entry)
    else:
        old_key = str(entry['ID'])
        if entry.get('author'):
            entry['author'] = brace_groups(entry['author'])
        new_key = build_bibtex_key(entry)
        debug(2, "Replacing ID key " + old_key + " by " + new_key)
        entry['ID'] = new_key

    debug(3, "Before processing but after changing the ID key")
    debug(3, entry)

    # 4. Load the @string table ---------------------------------------------
    abbr = load_strings()

    # 5. Sanitize after key generation --------------------------------------
    _sanitize_after_key(entry)

    # 6. Publisher-specific post-processing ---------------------------------
    handle_springer(entry)
    handle_spie(entry)
    handle_iop(entry)

    # 7. Preprint-server handlers (dispatched by DOI prefix) ----------------
    entry = apply_preprint_handlers(entry)

    # 8. Abbreviation matching on the main fields ---------------------------
    abbreviate_journal(entry, abbr)
    abbreviate_booktitle(entry, abbr)

    # 9. CVPR / ACM / IEEE specific fine-grained fixes ----------------------
    apply_cvpr_special_case(entry)
    apply_neurips_special_case(entry)
    apply_springer_cv_case(entry)
    apply_bmvc_special_case(entry)
    apply_library_edition(entry)

    if entry['doi'].find("10.1145/") > -1:
        handle_ACM(entry)
    handle_ieee(entry, abbr)

    # 10. Abbreviate the address and the publisher --------------------------
    if 'address' in entry:
        debug(2, "\nTry to find abbreviated conference location for " + entry['address'])
        # the same city only, not a close name (geo.city_string)
        abbreviate_city(entry, 'address', abbr)
    abbreviate_field(entry, 'publisher', abbr, threshold=0.9)

    # 11. Small finishing touches -------------------------------------------
    if 'pages' in entry:
        entry['pages'] = entry['pages'].replace("--", "-")
    # a paper number (Elsevier 110765, MDPI 1234, IET e70022) is not a page: eid
    paper_number(entry, entry.pop('_article_number', ''))
    if wants_empty_pages(entry):      # to fill in by hand (not Elsevier, MDPI: no source)
        entry['pages'] = ''
    if 'copyright' in entry:
        debug(2, "Deleting copyright " + entry['copyright'])
        del entry['copyright']

    append_venue_to_key(entry)

    # 12. arXiv "et al." expansion -----------------------------------------
    # When the author list of an arXiv entry was truncated with "et al.",
    # emit two entries built from a SINGLE arXiv abs-page scrape so that
    # both use the canonical "Last, First and Last, First and ..." form:
    #   - a short one keyed "...-etal" whose list is the first K scraped
    #     authors followed by "et al" (K = number of named authors in
    #     the original entry before its "et al." marker);
    #   - a full one whose author list is every scraped author,
    #     ASCII-cleaned.
    if entry.get('eprinttype') == 'arXiv' and author_list_has_et_al(entry.get('author', '')):
        eprint  = entry.get('eprint')
        scraped = fetch_arxiv_authors(eprint) if eprint else None
        short = build_arxiv_etal_short(entry, scraped)
        full  = build_arxiv_etal_full(entry,  scraped)
        entries = [short]
        if full is not None:
            entries.append(full)
        else:
            debug(2, "arxiv-etal: full-list scrape failed; emitting short form only")
        db.entries = entries

    # 13. Serialize ---------------------------------------------------------
    return format_as_bibtex(db, abbr)
