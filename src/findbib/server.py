"""Local web interface: ``findbib`` starts it and opens the browser.

The server listens on 127.0.0.1 only.  Because any web page open in the same
browser could send requests to 127.0.0.1, every API call must carry a random
token that is only written into the page served by findbib, requests whose
``Host`` is not 127.0.0.1/localhost are refused (DNS rebinding), and requests
coming from another origin are refused.

Routes
    GET  /                       the page
    GET  /api/suggest?q=&scope=  up to 8 suggestions {key, title, year, author, venue, file,
                                 origin: mine|library, also: the library file that has it too};
                                 scope: all (default), mine or library (findbib lib)
    GET  /api/entry?key=&mode=   {key, bibtex, file}
    POST /api/lookup  {q, mode}  what Enter does (see lookup.py)
    GET  /api/status             library and settings
    POST /api/settings {data_dir?, save_fetched?, mode?}
    POST /api/update             run ``findbib update``
    POST /api/reindex            re-read every .bib file
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Optional
from urllib.parse import parse_qs, urlsplit

import requests

from . import __version__, doi, online
from .config import Config, save_config
from .lookup import NotFound, lookup
from .search import MODES, Library
from .update import update as run_update

MAX_QUERY = 500
MAX_BODY = 1 << 16


class App:
    def __init__(self, cfg: Config, data_dir: str) -> None:
        self.cfg = cfg
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.RLock()
        self.set_data_dir(data_dir, persist=False)
        page = (resources.files("findbib") / "static" / "index.html").read_text(encoding="utf-8")
        self.page = page.replace("__FINDBIB_TOKEN__", self.token).replace(
            "__FINDBIB_VERSION__", __version__).encode("utf-8")

    def set_data_dir(self, data_dir: str, persist: bool = True) -> None:
        data_dir = os.path.abspath(os.path.expanduser(data_dir))
        os.makedirs(data_dir, exist_ok=True)
        lib = Library(data_dir, search_dbs=True)      # the server: the search databases of the library
        lib.refresh(force=True)
        with self.lock:
            self.lib = lib
            doi.settings.strings_path = strings_in(data_dir)
            if persist:
                self.cfg.data_dir = data_dir
                save_config(self.cfg)

    def status(self) -> dict:
        s = self.lib.stats()
        s.update(version=__version__, save_fetched=self.cfg.save_fetched, mode=self.cfg.mode,
                 update_urls=self.cfg.update_urls)
        return s


def strings_in(data_dir: str) -> Optional[str]:
    """strings.bib of the data folder (or of a sub-folder), for the DOI pipeline; not
    the library's (findbib lib), which is the one findbib ships."""
    from .packages import LIB_DIR
    for root, dirs, files in os.walk(data_dir):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.')
                         and not (root == data_dir and d == LIB_DIR))
        if "strings.bib" in files:
            return os.path.join(root, "strings.bib")
    return None


def make_handler(app: App, port_holder: dict):
    class Handler(BaseHTTPRequestHandler):
        server_version = "findbib/" + __version__
        sys_version = ""

        def log_message(self, fmt, *args):
            if os.environ.get("FINDBIB_LOG"):
                sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

        # -- helpers ------------------------------------------------------
        def send(self, code: int, body, ctype: str = "application/json; charset=utf-8") -> None:
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            if ctype.startswith("text/html"):
                self.send_header("Content-Security-Policy",
                                 "default-src 'self'; script-src 'unsafe-inline'; "
                                 "style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, api: bool) -> bool:
            host = (self.headers.get("Host") or "").lower()
            port = port_holder["port"]
            if host not in ("127.0.0.1:%d" % port, "localhost:%d" % port):
                self.send(403, {"error": "bad host"})
                return False
            origin = self.headers.get("Origin")
            if origin and origin.lower() not in ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port):
                self.send(403, {"error": "bad origin"})
                return False
            if api and not secrets.compare_digest(self.headers.get("X-Findbib-Token", ""), app.token):
                self.send(403, {"error": "missing token: reload the page"})
                return False
            return True

        def body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("request too large")
            raw = self.rfile.read(n) if n else b"{}"
            data = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(data, dict):
                raise ValueError("JSON object expected")
            return data

        # -- routes -------------------------------------------------------
        def do_GET(self):
            url = urlsplit(self.path)
            if not self.allowed(api=url.path.startswith("/api/")):
                return
            qs = parse_qs(url.query)
            arg = lambda k, d="": (qs.get(k) or [d])[0][:MAX_QUERY]  # noqa: E731
            lib = app.lib
            if url.path in ("/", "/index.html"):
                return self.send(200, app.page, "text/html; charset=utf-8")
            if url.path == "/api/suggest":
                lib.refresh()
                scope = arg("scope", "all")
                return self.send(200, [e.summary() for e in
                                       lib.search(arg("q"), scope=scope if scope in
                                                  ("all", "mine", "library") else "all")])
            if url.path == "/api/entry":
                e = lib.get(arg("key"))
                if not e:
                    return self.send(404, {"error": 'No entry with key "%s".' % arg("key")})
                mode = arg("mode", "raw")
                return self.send(200, {"key": e.key, "file": e.file,
                                       "bibtex": lib.render(e, mode if mode in MODES else "raw")})
            if url.path == "/api/status":
                return self.send(200, app.status())
            return self.send(404, {"error": "not found"})

        def do_POST(self):
            url = urlsplit(self.path)
            if not self.allowed(api=True):
                return
            try:
                data = self.body()
            except ValueError as exc:
                return self.send(400, {"error": str(exc)})
            try:
                if url.path == "/api/lookup":
                    mode = data.get("mode") if data.get("mode") in MODES else "raw"
                    r = lookup(app.lib, str(data.get("q", ""))[:MAX_QUERY], mode, save=app.cfg.save_fetched)
                    return self.send(200, r.__dict__)
                if url.path == "/api/settings":
                    if "save_fetched" in data:
                        app.cfg.save_fetched = bool(data["save_fetched"])
                    if data.get("mode") in MODES:
                        app.cfg.mode = data["mode"]
                    if data.get("data_dir"):
                        app.set_data_dir(str(data["data_dir"]))
                    else:
                        save_config(app.cfg)
                    return self.send(200, app.status())
                if url.path == "/api/update":
                    reports = [run_update(app.lib.data_dir, u).as_dict() for u in app.cfg.update_urls]
                    app.lib.refresh(force=True)
                    return self.send(200, {"reports": reports, "status": app.status()})
                if url.path == "/api/reindex":
                    try:
                        os.remove(app.lib.index_file)
                    except FileNotFoundError:
                        pass
                    app.lib.refresh(force=True)
                    return self.send(200, app.status())
            except NotFound as exc:
                return self.send(404, {"error": str(exc)})
            except online.Offline as exc:
                return self.send(503, {"error": str(exc)})
            except requests.ConnectionError as exc:
                host = getattr(getattr(exc, "request", None), "url", "") or ""
                return self.send(502, {"error": "Could not connect to %s. Check the internet connection "
                                                "(or proxy). Details: %s" % (urlsplit(host).hostname or "the server", exc)})
            except Exception as exc:          # network errors, unknown DOI, bad folder...
                return self.send(502, {"error": "%s" % exc})
            return self.send(404, {"error": "not found"})

    return Handler


def serve(cfg: Config, data_dir: str, port: int = 0, open_browser: bool = True) -> None:
    app = App(cfg, data_dir)
    holder = {"port": 0}
    ThreadingHTTPServer.daemon_threads = True
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, holder))
    except OSError:                      # port in use (another findbib?): take a free one
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, holder))
    holder["port"] = httpd.server_address[1]
    url = "http://127.0.0.1:%d/" % holder["port"]
    s = app.lib.stats()
    print("findbib %s: %d entries from %s" % (__version__, s["entries"], s["data_dir"]), file=sys.stderr)
    print("Open %s  (Ctrl+C to stop)" % url, file=sys.stderr)
    if open_browser:
        threading.Timer(0.3, webbrowser.open, (url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nfindbib stopped.", file=sys.stderr)
    finally:
        httpd.server_close()
