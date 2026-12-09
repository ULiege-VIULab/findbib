"""Headless Chrome (Selenium), used only as a last resort.

Selenium is an optional dependency (``pip install "findbib[browser]"``): it is
imported only when a handler really needs a browser, so that a plain
installation works without Chrome.  Since Selenium 4.6, Selenium Manager finds
or downloads a matching chromedriver by itself, so ``webdriver-manager`` is no
longer needed (https://www.selenium.dev/documentation/selenium_manager/).
"""
from __future__ import annotations

from .. import online


class BrowserUnavailable(RuntimeError):
    pass


def make_headless_chrome(headless_arg: str = "--headless", **prefs):
    """Return a configured headless Chrome driver; *prefs* go to ``prefs``."""
    online.check("headless Chrome")
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
    except ImportError as exc:  # pragma: no cover - depends on the extra
        raise BrowserUnavailable(
            'Selenium is not installed (pip install "findbib[browser]")') from exc
    options = Options()
    if prefs:
        options.add_experimental_option('prefs', prefs)
    options.add_argument(headless_arg)
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    return webdriver.Chrome(options=options)


def wait_for(driver, timeout: float, *, tag: str = None, css: str = None):
    """WebDriverWait until an element (by tag name or CSS selector) is present."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait
    locator = (By.TAG_NAME, tag) if tag else (By.CSS_SELECTOR, css)
    WebDriverWait(driver, timeout).until(EC.presence_of_element_located(locator))
