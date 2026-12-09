"""Debug messages and user-facing warnings.

doi2bib printed both on stdout, mixed with the BibTeX entry.  Here:

* ``debug(level, msg)`` is printed on stderr when ``settings.verbosity >= level``:
  1 = decisions (found locally or not, URLs and status codes, files written),
  2 = processing steps (``doi2bib -v``), 3 = data (``doi2bib -vv``);
* ``warn(msg)`` records a message that the user should read ("VERIFY if
  correct: ...", "WARNING: could not find the number of pages", ...).  The CLI
  prints them on stderr; the web page shows them under the entry.
"""
from __future__ import annotations

import contextvars
import sys
from contextlib import contextmanager
from typing import Iterator, List, Optional

from .record import current
from .settings import settings

_warnings: contextvars.ContextVar[Optional[List[str]]] = contextvars.ContextVar(
    "findbib_doi_warnings", default=None)


def debug(level: int, message: object) -> None:
    if settings.verbosity >= level:
        print(message, file=sys.stderr)


def warn(message: str) -> None:
    sink = _warnings.get()
    message = message.strip("\n")
    tape = current()
    if tape is not None:
        tape.warnings.append(message)
    if sink is not None:
        sink.append(message)
    else:
        print(message, file=sys.stderr)


@contextmanager
def collect_warnings() -> Iterator[List[str]]:
    """Collect every ``warn()`` issued inside the block into a list."""
    sink: List[str] = []
    token = _warnings.set(sink)
    try:
        yield sink
    finally:
        _warnings.reset(token)
