"""Run-time settings of the doi module (formerly the global constants of doi2bib).

The original script read everything at import time (``BIBLIOGRAPHYDIR`` was
mandatory and the script exited without it).  Here every setting has a
default, can be changed by the caller (the findbib server sets
``strings_path`` to the user's data directory) and is read when it is
used, not when the module is imported.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from importlib import resources
from typing import Optional

from .. import __version__

#: Stamped onto every generated entry as the ``fb-version`` field (the version of
#: findbib), so that entries produced by an older version can be found and regenerated.
FB_VERSION: str = __version__

PROJECT_URL = "https://github.com/ULiege-VIULab/findbib"


def _packaged(name: str) -> str:
    return str(resources.files("findbib") / "data" / name)


def _default_log_dir() -> Optional[str]:
    try:
        from platformdirs import user_log_dir
    except ImportError:  # pragma: no cover - platformdirs is a dependency
        return None
    return os.path.join(user_log_dir("findbib", appauthor=False), "doi-raw")


@dataclass
class Settings:
    #: 0 = silent, 1 = decisions, 2 = processing steps, 3 = data (see log.py).
    verbosity: int = 0
    #: Contact address sent to the Crossref REST API and Nominatim, only if the
    #: user sets FINDBIB_EMAIL (or the former DOI2BIB_EMAIL).  Never guessed.
    email: Optional[str] = field(
        default_factory=lambda: os.environ.get("FINDBIB_EMAIL")
        or os.environ.get("DOI2BIB_EMAIL"))
    #: Explicit path to strings.bib (``@string`` definitions).  ``None`` means:
    #: $BIBLIOGRAPHYDIR/bib/strings.bib if it exists, else the copy shipped
    #: with findbib.
    strings_path: Optional[str] = None
    #: Where the answers received online are saved (see record.py).
    #: ``None`` disables it.
    log_dir: Optional[str] = field(default_factory=_default_log_dir)
    #: HTTP timeout (seconds) for doi.org content negotiation (doi2bib: 200).
    doi_timeout: float = 200

    # ------------------------------------------------------------------
    def strings_file(self) -> str:
        if self.strings_path and os.path.isfile(self.strings_path):
            return self.strings_path
        legacy = os.environ.get("BIBLIOGRAPHYDIR")
        if legacy:
            p = os.path.join(legacy, "bib", "strings.bib")
            if os.path.isfile(p):
                return p
        return _packaged("strings.bib")

    def user_agent(self, contact: bool = False) -> str:
        """Polite, identifying User-Agent for public APIs: application name, version
        and URL.  With *contact*, the mailto of the user (if FINDBIB_EMAIL is set), only
        for the services that ask for one: the Crossref REST API (etiquette, polite
        pool) and Nominatim.  Never to doi.org, OpenReview or the other sites."""
        ua = f"findbib/{__version__} (+{PROJECT_URL}"
        if contact and self.email:
            ua += f"; mailto:{self.email}"
        return ua + ")"


settings = Settings()
