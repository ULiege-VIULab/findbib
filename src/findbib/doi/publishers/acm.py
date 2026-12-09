"""ACM (10.1145/): page range scraped from the landing page.

doi2bib rendered the page with ``requests_html`` (unmaintained since 2019; it
downloads its own Chromium through pyppeteer).  findbib uses the same
optional headless Chrome as the other handlers; the regular expressions are
unchanged.  Without Selenium, ``pages`` is left empty, as when the range is
not found.
"""
from __future__ import annotations

import re

from ..browser import make_headless_chrome, wait_for
from ..log import debug
from ..record import recorded


@recorded
def _rendered_page(url: str) -> str:
    try:
        driver = make_headless_chrome()
    except Exception as exc:
        debug(2, f"\tHeadless Chrome unavailable: {exc}")
        return ''
    try:
        driver.set_page_load_timeout(30)
        driver.get(url)
        wait_for(driver, 20, tag="body")
        return driver.page_source or ''
    except Exception as exc:
        debug(2, f"\tCould not render the ACM page: {exc}")
        return ''
    finally:
        try:
            driver.quit()
        except Exception:
            pass


def handle_ACM(entry: dict) -> dict:
    """Scrape ``pages`` from the ACM landing page when missing.  Crossref names the
    publisher "ACM": the string p-acm, as in the findbib library (KDD)."""
    if str(entry.get('publisher', '')).strip() in ('ACM', 'ACM Press'):
        entry['publisher'] = 'p-acm'
    if 'pages' not in entry.keys():
        page = _rendered_page(entry['url'])
        if re.search(r'Pages ', page):
            page_range_full = re.search(r'>Pages\s+\d+–\d+<', page)
            page_range      = re.search(r'\d+–\d+', page_range_full[0]) if page_range_full else None
            entry['pages']  = page_range[0] if page_range else ""
            debug(2, "Found page range = " + entry['pages'])
        else:
            entry['pages'] = ""

    return entry
