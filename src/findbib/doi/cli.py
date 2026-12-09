"""``findbib doi``: command line compatible with the doi2bib script.

    findbib doi 10.1109/TIP.2010.2101613
    findbib doi https://arxiv.org/abs/2505.19175
    findbib doi -vv https://doi.org/10.1145/3552437.3558545

The BibTeX entry goes to stdout, warnings ("VERIFY ...") and debug messages
to stderr, so that ``findbib doi X >> refs.bib`` only appends the entry.
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from .settings import settings


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("doi", nargs="+", help="DOI, doi.org / arXiv URL or conference URL")


def run(args: argparse.Namespace, data_dir: Optional[str] = None) -> int:
    """Always online.  For an arXiv preprint, the most trustworthy version: the
    published DOI recorded by arXiv (fetched), else the published version in the local
    files (*data_dir*: the user's and the library's), else the arXiv entry."""
    from .resolve import resolve_input
    status = 0
    for ident in args.doi:
        try:
            print(_most_trustworthy(ident, data_dir) or resolve_input(ident))
        except Exception as exc:           # same behaviour as doi2bib: message, exit 1
            print(f"{ident}: {exc}", file=sys.stderr)
            status = 1
    return status


def _most_trustworthy(ident: str, data_dir: Optional[str]) -> Optional[str]:
    """The published version of an arXiv preprint (BibTeX), or None."""
    from .. import published
    from .resolve import resolve_input
    aid = published.arxiv_id(ident)
    if not aid:
        return None
    paper = published.fetch_arxiv(aid)
    if paper is None:
        return None
    for note in published.withdrawn_note(paper):
        print(note, file=sys.stderr)
    if paper.doi and not paper.doi.startswith("10.48550/"):
        bib = resolve_input(paper.doi)
        print(f"arXiv:{aid} was published: {paper.doi}", file=sys.stderr)
        return bib
    if data_dir:
        from ..search import Library
        lib = Library(data_dir)
        lib.refresh(force=True)
        p = published.find_published(lib, paper.title, paper.authors)
        if p is not None:
            print(f"arXiv:{aid} was published as {p.key} ({p.file})", file=sys.stderr)
            return published.without_eprint(lib.render(p, "raw"))
    return None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="findbib doi", description=__doc__.splitlines()[0])
    add_arguments(parser)
    parser.add_argument("-v", "--verbose", "--verbosity", dest="verbose", action="count", default=0,
                        help="explain on stderr: -v decisions, -vv processing, -vvv data")
    args = parser.parse_args(argv)
    settings.verbosity = args.verbose
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
