"""Record every answer received during an online lookup, and replay it offline.

Files, in ``settings.log_dir`` (``None`` disables recording):

* ``<DOI>.bib``   raw doi.org answer, as received (DOI lookups only);
* ``<DOI>.json``  the record: identifier, every HTTP answer (URL, status code,
  headers, body), results obtained through headless Chrome, and the output.

The DOI is lower-cased (DOIs are case-insensitive) and percent-encoded ("/" is
``%2F``, "(" is ``%28``); the exact spelling is in the record.  A URL without a
DOI is recorded as ``<UTC timestamp>.json``.  A lookup that failed goes to
``<name>.incomplete.json``, and so does one that met a temporary error (429,
5xx, network) when a record already exists: a good record is never replaced by
a worse one.

The contact e-mail, cookies and User-Agent are not stored.
"""
from __future__ import annotations

import base64
import contextvars
import functools
import hashlib
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterator, List, Optional
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import requests

from .. import __version__, online
from .settings import settings

FORMAT = "findbib-doi-record"
FORMAT_VERSION = 1
_SECRET_HEADERS = {"set-cookie", "set-cookie2", "cookie", "authorization"}
_EMAIL_PLACEHOLDER = "EMAIL"


class ReplayError(RuntimeError):
    """The code asked for something that the record does not contain."""


class _NotRecorded(requests.ConnectionError):
    pass


class Tape:
    """State of the lookup in progress (recording or replaying)."""

    def __init__(self, identifier: str, doi: Optional[str],
                 replay_from: Optional[dict] = None) -> None:
        self.identifier, self.doi = identifier, doi
        self.started = datetime.now(timezone.utc)
        self.replaying = replay_from is not None
        self.exchanges: List[dict] = list(replay_from["exchanges"]) if replay_from else []
        self.calls: List[dict] = list(replay_from["calls"]) if replay_from else []
        self.raw: Optional[str] = None
        self.warnings: List[str] = []
        self.missing: List[str] = []
        #: Crossref answers of this lookup (see crossref.py), so that each
        #: record is complete whatever was looked up before in the process.
        self.crossref: Dict[str, Optional[dict]] = {}

    def has(self, url: str) -> bool:
        """True if a request of *url* is in the record."""
        clean = _clean_url(url)
        return any(x.get("url") == clean for x in self.exchanges)

    def take(self, items: List[dict], match: Callable[[dict], bool], what: str) -> dict:
        """Next recorded item; the last one is served again if asked again."""
        found = [i for i in items if match(i)]
        if not found:
            self.missing.append(what)
            raise _NotRecorded("not in the record: " + what)
        if len(found) > 1:
            items[:] = [i for i in items if i is not found[0]]
        return found[0]


_tape: contextvars.ContextVar[Optional[Tape]] = contextvars.ContextVar(
    "findbib_doi_tape", default=None)


def current() -> Optional[Tape]:
    return _tape.get()


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
def _clean_url(url: str, params: Optional[dict] = None) -> str:
    """Full URL without the ``email`` parameter (Unpaywall)."""
    parts = urlsplit(url)
    if not params and "email=" not in parts.query:
        return url
    query = parse_qsl(parts.query, keep_blank_values=True) + list((params or {}).items())
    return urlunsplit(parts._replace(
        query=urlencode([(k, v) for k, v in query if k.lower() != "email"])))


def _headers(response) -> Dict[str, str]:
    return {k: v for k, v in dict(getattr(response, "headers", None) or {}).items()
            if k.lower() not in _SECRET_HEADERS}


def _body(content: bytes) -> dict:
    if content[:4] == b"%PDF":
        return {"body_omitted": "pdf", "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest()}
    try:
        return {"body": content.decode("utf-8")}
    except UnicodeDecodeError:
        return {"body_base64": base64.b64encode(content).decode("ascii")}


def http_get(url: str, **kwargs: Any):
    """``requests.get``, recorded (or answered from the record)."""
    from .log import debug               # log.py imports this module
    tape = current()
    clean = _clean_url(url, kwargs.get("params"))
    try:
        r = _get(tape, url, clean, kwargs)
    except Exception as exc:
        debug(1, f"GET {clean} -> {type(exc).__name__}")
        raise
    debug(1, f"GET {clean} -> {r.status_code}" + (" (replayed)" if tape and tape.replaying else ""))
    return r


def _get(tape: Optional[Tape], url: str, clean: str, kwargs: dict):
    if tape is None or not tape.replaying:
        online.check(url)
    if tape is None:
        return requests.get(url, **kwargs)
    accept = (kwargs.get("headers") or {}).get("Accept")
    if tape.replaying:
        return _replayed(tape.take(
            tape.exchanges, lambda x: x["url"] == clean and x["accept"] == accept, clean))

    item: dict = {"url": clean, "accept": accept,
                  "time": datetime.now(timezone.utc).isoformat()}
    tape.exchanges.append(item)
    try:
        r = requests.get(url, **kwargs)
    except Exception as exc:
        item["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    item.update(status=r.status_code, reason=getattr(r, "reason", None),
                final_url=_clean_url(r.url or clean),
                redirects=[{"status": h.status_code, "url": _clean_url(h.url)}
                           for h in getattr(r, "history", [])],
                encoding=getattr(r, "encoding", "utf-8"), headers=_headers(r))
    item.update(_body(r.content))
    return r


def _raise_recorded(error: dict) -> None:
    cls = getattr(requests.exceptions, error["type"], None)
    if not (isinstance(cls, type) and issubclass(cls, Exception)):
        cls = RuntimeError
    raise cls(error["message"])


def _replayed(item: dict) -> requests.Response:
    if "error" in item:
        _raise_recorded(item["error"])
    r = requests.Response()
    r.status_code, r.reason, r.url = item["status"], item["reason"], item["final_url"]
    r.headers.update(item["headers"])
    r.encoding = item["encoding"]
    r._content = (base64.b64decode(item["body_base64"]) if "body_base64" in item
                  else item.get("body", "").encode("utf-8"))
    return r


def recorded(func: Callable[[str], Any]) -> Callable[[str], Any]:
    """Record the result of ``func(url)``: headless Chrome, which cannot be replayed
    from HTTP answers."""
    name = func.__module__.rsplit(".", 1)[-1] + "." + func.__name__

    @functools.wraps(func)
    def wrapper(url: str) -> Any:
        tape = current()
        if tape is None:
            return func(url)
        clean = _clean_url(url)
        from .log import debug
        debug(1, f"{name}({clean})" + (" (replayed)" if tape.replaying else ""))
        if tape.replaying:
            item = tape.take(tape.calls, lambda c: c["call"] == name and c["url"] == clean,
                             f"{name}({clean})")
            if "error" in item:
                _raise_recorded(item["error"])
            return item["result"]
        item = {"call": name, "url": clean}
        tape.calls.append(item)
        try:
            item["result"] = func(url)
        except Exception as exc:
            item["error"] = {"type": type(exc).__name__, "message": str(exc)}
            raise
        return item["result"]
    return wrapper


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------
def record_name(doi: Optional[str], when: datetime) -> str:
    """File name (without extension) of a lookup."""
    if not doi:
        return when.strftime("%Y%m%dT%H%M%S.%fZ")
    name = quote(doi.lower(), safe="")
    if len(name) > 200:                  # file systems stop at 255 bytes
        name = name[:180] + "-" + hashlib.sha256(doi.lower().encode()).hexdigest()[:16]
    return name


def _temporary_error(tape: Tape) -> bool:
    return any("error" in x or x.get("status") == 429 or x.get("status", 0) >= 500
               for x in tape.exchanges)


def _file_sha256(path: str) -> Optional[str]:
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _write(path: str, text: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def _without_email(value: Any) -> Any:
    """Replace the contact address wherever a server echoed it."""
    if not settings.email:
        return value
    if isinstance(value, str):
        pattern = "|".join(re.escape(e) for e in
                           {settings.email, quote(settings.email, safe="")})
        return re.sub(pattern, _EMAIL_PLACEHOLDER, value, flags=re.IGNORECASE)
    if isinstance(value, list):
        return [_without_email(v) for v in value]
    if isinstance(value, dict):
        return {k: _without_email(v) for k, v in value.items()}
    return value


def _save(tape: Tape, bibtex: Optional[str], error: Optional[Exception]) -> None:
    folder = settings.log_dir
    if not folder:
        return
    from .log import debug
    try:
        os.makedirs(folder, exist_ok=True)
        base = os.path.join(folder, record_name(tape.doi, tape.started))
        if error is not None or (_temporary_error(tape) and os.path.exists(base + ".json")):
            base += ".incomplete"
        record = {
            "format": FORMAT, "version": FORMAT_VERSION,
            "identifier": tape.identifier, "doi": tape.doi,
            "url": tape.identifier if tape.identifier.startswith(("http://", "https://")) else None,
            "time": tape.started.isoformat(),
            "findbib": __version__,
            "strings_sha256": _file_sha256(settings.strings_file()),
            "exchanges": tape.exchanges, "calls": tape.calls,
            "bibtex": bibtex, "warnings": tape.warnings,
            "error": error and {"type": type(error).__name__, "message": str(error)},
        }
        _write(base + ".json", json.dumps(_without_email(record), ensure_ascii=False, indent=1))
        debug(1, "record written: " + base + ".json")
        if tape.raw is not None:
            _write(base + ".bib", tape.raw)
    except Exception as exc:             # never lose an entry because of the log
        debug(1, "Could not save the record: %s" % exc)


@contextmanager
def _active(tape: Tape) -> Iterator[Tape]:
    token = _tape.set(tape)
    try:
        yield tape
    finally:
        _tape.reset(token)


def run(identifier: str, doi: Optional[str], lookup: Callable[[], str]) -> str:
    """Call ``lookup()`` and record it (unless a replay is in progress)."""
    if current() is not None or not settings.log_dir:
        return lookup()
    with _active(Tape(identifier, doi)) as tape:
        try:
            bibtex = lookup()
        except Exception as exc:
            _save(tape, None, exc)
            raise
        _save(tape, bibtex, None)
        return bibtex


def load_record(path) -> dict:
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    if record.get("format") != FORMAT or record.get("version") != FORMAT_VERSION:
        raise ValueError(f"{path} is not a findbib record (version {FORMAT_VERSION})")
    return record


def replay(path, lookup: Callable[[str], str]) -> str:
    """Run ``lookup`` on the recorded answers, without any network access.

    Raises :class:`ReplayError` if the code asked for something that was not
    recorded, even if a handler swallowed the failed request: the result would
    not be comparable.
    """
    record = load_record(path)
    with _active(Tape(record["identifier"], record["doi"], record)) as tape:
        try:
            bibtex = lookup(record["identifier"])
        except Exception as exc:
            if tape.missing:
                raise ReplayError("not in the record: " + ", ".join(tape.missing)) from exc
            raise
        if tape.missing:
            raise ReplayError("not in the record: " + ", ".join(tape.missing))
        return bibtex
