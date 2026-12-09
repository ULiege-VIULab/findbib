"""Command line.

    findbib [--data-dir DIR]        start the local page and open the browser
    findbib TEXT...                 print the entry in the console (same as get)
    findbib get TEXT...             a key, words, DOI, arXiv id or URL: local, else online
    findbib search WORDS...         list matching entries (key, year, title)
    findbib doi DOI|URL...          the former doi2bib (always online)
    findbib serve [--port N] [--no-browser]
    findbib update [--url U] [--check]
    findbib index [--rebuild] [--export OUT.sqlite FILE.bib...]
    findbib info                    folders, number of entries, parse problems

The first word that is not an option decides: a command name runs that command,
anything else is a text to look up (``findbib get index`` looks up "index").

Options accepted before or after the command: ``--data-dir DIR`` selects another
data folder, ``--set-default`` stores it in the configuration, ``-v``, ``-vv``
and ``-vvv`` explain on stderr what is done (decisions, processing, data).
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from typing import List, Optional

from . import __version__
from .config import config_path, load_config, save_config


COMMANDS = ("serve", "search", "get", "doi", "update", "lib", "index", "info")
#: Options followed by a value, which must not be mistaken for the text.
_WITH_VALUE = ("--data-dir", "--mode", "--port", "--url", "--export", "-n")


def _with_command(argv: List[str]) -> List[str]:
    """Add the command that was left out: ``get`` if there is a text to look
    up, otherwise ``serve``."""
    args = iter(argv)
    for a in args:
        if a == "--":                    # everything after it is text
            return ["get", *argv]
        if a in ("-h", "--help", "--version"):
            return argv
        if a in _WITH_VALUE:
            next(args, None)
        elif not a.startswith("-") or a == "-":
            return argv if a in COMMANDS else ["get", *argv]
    return ["serve", *argv]


def _common(where: str) -> argparse.ArgumentParser:
    """Options accepted before and after the command.  ``-v`` is counted
    separately in both places, because argparse lets the second overwrite the
    first."""
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument("--data-dir", default=argparse.SUPPRESS,
                   help="folder with your .bib files (default: see 'findbib info')")
    p.add_argument("--set-default", action="store_true", default=argparse.SUPPRESS,
                   help="remember --data-dir for next time")
    p.add_argument("-v", "--verbose", "--verbosity", dest="verbose_" + where, action="count", default=0,
                   help="explain on stderr: -v decisions, -vv processing, -vvv data")
    return p


def _parser() -> argparse.ArgumentParser:
    common = _common("after")
    p = argparse.ArgumentParser(prog="findbib", parents=[_common("before")], allow_abbrev=False,
                                usage="findbib [options] [TEXT... | COMMAND ...]",
                                description="Find a BibTeX entry in your own .bib files, "
                                            "or fetch it from its DOI.  With a TEXT, print the "
                                            "entry; with nothing, open the local page.")
    p.add_argument("--version", action="version", version="findbib " + __version__)
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND", prog="findbib")

    s = sub.add_parser("serve", parents=[common], allow_abbrev=False, help="start the local web page (default)")
    s.add_argument("--port", type=int, help="port on 127.0.0.1 (default 8517, 0 = any free port)")
    s.add_argument("--no-browser", action="store_true", help="do not open the browser")

    s = sub.add_parser("search", parents=[common], allow_abbrev=False, help="search your .bib files")
    s.add_argument("words", nargs="+")
    s.add_argument("-n", type=int, default=8, help="number of results (default 8)")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("get", parents=[common], allow_abbrev=False, help="print one entry (local first, then online)")
    s.add_argument("text", nargs="+", help="key, words, DOI, arXiv id or URL")
    s.add_argument("--mode", choices=("raw", "long", "short"), default="raw",
                   help="raw: @string macros kept; long/short: expanded")
    s.add_argument("--offline", action="store_true", help="never go online")
    s.add_argument("--no-save", action="store_true", help="do not save fetched entries")

    from .doi import cli as doi_cli
    s = sub.add_parser("doi", parents=[common], allow_abbrev=False, help="fetch from a DOI or URL (the former doi2bib)")
    doi_cli.add_arguments(s)

    s = sub.add_parser("update", parents=[common], allow_abbrev=False, help="download shared bibliographies")
    s.add_argument("--url", action="append", help="manifest URL (default: from the configuration)")
    s.add_argument("--check", action="store_true", help="only list what would be downloaded")

    s = sub.add_parser("lib", parents=[common], allow_abbrev=False,
                       help="download packages of the findbib library (findbib.uliege.be/lib)",
                       description="Packages (Google Scholar Metrics subcategories: cv, ai, sp...) "
                                   "and single venues (cvpr, icassp...) of the findbib library, "
                                   "copied into <data folder>/findbib-lib/ and searched with your "
                                   "own files.  Nothing chosen yet: the default (cvpr).")
    s.add_argument("action", choices=("list", "status", "update", "add", "remove"),
                   help="list: packages and venues; status: what update would do; update: "
                        "download what changed; add/remove NAME...: change the choice")
    s.add_argument("names", nargs="*", metavar="NAME", help="package (cv, ai...) or venue (cvpr...)")
    s.add_argument("--url", help="library manifest (default: from the configuration)")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("index", parents=[common], allow_abbrev=False, help="re-read the .bib files or export an index")
    s.add_argument("--rebuild", action="store_true", help="forget the index and re-read every file")
    s.add_argument("--export", metavar="OUT.sqlite", help="write a standalone index of FILES")
    s.add_argument("files", nargs="*", help=".bib files for --export")

    sub.add_parser("info", parents=[common], allow_abbrev=False, help="show folders and library statistics")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    argv = _with_command(list(sys.argv[1:] if argv is None else argv))
    args = _parser().parse_args(argv)
    from .doi.log import debug
    from .doi.settings import settings
    settings.verbosity = args.verbose_before + getattr(args, "verbose_after", 0)
    cfg = load_config()
    args.data_dir = getattr(args, "data_dir", None)
    data_dir = cfg.resolved_data_dir(args.data_dir)
    if getattr(args, "set_default", False) and args.data_dir:
        cfg.data_dir = data_dir
        save_config(cfg)
    cmd = args.cmd

    if cmd == "doi":
        from .doi import cli as doi_cli
        return doi_cli.run(args, data_dir=data_dir)

    if cmd == "update":
        from .update import update
        status = 0
        for url in args.url or cfg.update_urls:
            try:
                r = update(data_dir, url, check_only=args.check)
            except Exception as exc:
                print(f"{url}: {exc}", file=sys.stderr)
                status = 1
                continue
            verb = "to download" if args.check else "downloaded"
            print(f"{url} (release {r.release or '?'}) -> {r.target}")
            print(f"  {verb}: {', '.join(r.downloaded) or 'nothing'}; unchanged: {len(r.unchanged)}"
                  + (f"; removed: {', '.join(r.removed)}" if r.removed else ""))
            for e in r.errors:
                print("  error: " + e, file=sys.stderr)
                status = 1
        return status

    if cmd == "lib":
        return _lib(args, data_dir, args.url or cfg.lib_url)

    if cmd == "index" and args.export:
        from .index import export_index
        if not args.files:
            print("--export needs .bib files", file=sys.stderr)
            return 2
        r = export_index(args.files, args.export)
        print(f"{args.export}: {len(r.added)} file(s)")
        for f, e in r.errors.items():
            print(f"  {f}: {e}", file=sys.stderr)
        return 0

    from .search import Library
    from . import doi
    from .server import strings_in
    doi.settings.strings_path = strings_in(data_dir)

    if cmd == "serve":
        from .server import serve
        port = getattr(args, "port", None)
        serve(cfg, data_dir, port=cfg.port if port is None else port,
              open_browser=not getattr(args, "no_browser", False))
        return 0

    debug(1, "data folder: " + data_dir)
    # search, get, info: the library files covered by a search database are searched
    # there (as by the local page), not read into memory; index re-reads every file
    lib = Library(data_dir, search_dbs=(cmd != "index"))
    if cmd == "index" and args.rebuild:
        try:
            os.remove(lib.index_file)
        except FileNotFoundError:
            pass
    lib.refresh(force=True)

    debug(1, f"{len(lib.entries)} entries in {len(lib.files)} file(s)")

    if cmd == "search":
        hits = lib.search(" ".join(args.words), limit=args.n)
        if args.json:
            print(json.dumps([e.summary() for e in hits], ensure_ascii=False, indent=1))
        for e in hits if not args.json else []:
            print(f"{e.key}\t{e.year}\t{e.title}")
        return 0 if hits else 1

    if cmd == "get":
        from .lookup import NotFound, lookup
        try:
            r = lookup(lib, " ".join(args.text), args.mode,
                       save=cfg.save_fetched and not args.no_save, online=not args.offline)
        except NotFound as exc:
            print(exc, file=sys.stderr)
            return 1
        except Exception as exc:
            print(exc, file=sys.stderr)
            return 1
        print(r.bibtex)
        for w in r.warnings + r.notes:
            print(w, file=sys.stderr)
        if r.others:
            print(f"findbib: {r.others} other {'entry matches' if r.others == 1 else 'entries match'}; "
                  "list with: findbib search " + shlex.join(args.text), file=sys.stderr)
        return 0

    # info / index
    s = lib.stats()
    print(f"findbib {__version__}")
    print(f"config file : {config_path()}")
    print(f"data folder : {s['data_dir']}")
    print(f"index       : {s['index']}")
    print(f"entries     : {s['entries'] - s['library_entries']} in {len(s['files'])} file(s); "
          f"{s['macros']} @string macros")
    for f in s["files"]:
        print(f"  {f}")
    if s["library_files"]:
        print(f"library     : {s['library_entries']} entries in {s['library_files']} file(s) "
              "of the findbib library (findbib lib list)")
    for f, e in s["errors"].items():
        print(f"parse problems in {f}:\n  " + e.replace("\n", "\n  "))
    if s["n_duplicates"]:
        print(f"{s['n_duplicates']} duplicate key(s) (first kept), e.g. " + "; ".join(s["duplicates"][:5]))
    print(f"strings.bib used for DOIs: {doi.settings.strings_file()}")
    return 0


def _lib(args, data_dir: str, url: str) -> int:
    from . import packages as pk
    act = args.action
    if act in ("add", "remove") and not args.names:
        print(f"findbib lib {act}: name a package or a venue (see: findbib lib list)", file=sys.stderr)
        return 2
    if act not in ("add", "remove") and args.names:
        print(f"findbib lib {act} takes no name", file=sys.stderr)
        return 2
    try:
        if act == "list":
            cat, online = pk.catalog_for_listing(data_dir, url)
            data = pk.listing(data_dir, cat)
            if args.json:
                print(json.dumps(data, ensure_ascii=False, indent=1))
                return 0
            print(f"findbib library, release {data['release']}"
                  + ("" if online else " (offline: last copy)"))
            print("\nPackages (Google Scholar Metrics subcategories):")
            for p in data["packages"]:
                mark = "*" if p["chosen"] else " "
                n = len(p["venues"])
                print(f" {mark} {p['id']:<8} {p['name']}: {n} venue{'s' if n > 1 else ''}, "
                      f"{p['entries']} entries, {pk.size_text(p['size'])}")
            print("\nVenues:")
            for v in data["venues"]:
                mark = "*" if v["chosen"] else ("+" if v["installed"] else " ")
                print(f" {mark} {v['id']:<8} {v['acronym']:<8} {v['years']:<10} {v['entries']:>6} "
                      f"entries  [{', '.join(v['packages'])}]  {v['title']}")
            print("\n* chosen, + installed with a package" + ("; nothing chosen yet: "
                  "'findbib lib update' installs the default ("
                  + ", ".join(pk.default_choice(cat)["packages"] + pk.default_choice(cat)["venues"])
                  + ")" if data["default"] else ""))
            return 0
        if act == "remove":
            r = pk.remove(data_dir, args.names)
        elif act == "add":
            r = pk.add(data_dir, url, args.names)
        else:
            r = pk.update(data_dir, url, check_only=(act == "status"))
    except Exception as exc:
        print(f"findbib lib {act}: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(r.__dict__, ensure_ascii=False, indent=1))
        return 1 if r.errors else 0
    chosen = ", ".join(r.choice.get("packages", []) + r.choice.get("venues", [])) or "nothing"
    print(f"findbib library {r.release or ''} -> {r.target}")
    print(f"  chosen: {chosen}")
    if act == "status":
        print(f"  to download: {len(r.downloaded)} file(s), {pk.size_text(r.size)}; "
              f"to delete: {len(r.removed)}; up to date: {r.unchanged}")
    else:
        print(f"  downloaded: {len(r.downloaded)} file(s), {pk.size_text(r.size)}; "
              f"deleted: {len(r.removed)}; unchanged: {r.unchanged}")
    for e in r.errors:
        print("  error: " + e, file=sys.stderr)
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
