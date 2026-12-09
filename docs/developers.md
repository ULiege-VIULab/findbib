# findbib for developers

```
src/findbib/
  cli.py        command line             server.py    local web server, static/ the page
  search.py     search in memory         searchdb.py  search databases of the library
  index.py      SQLite index (cache)     lookup.py    Enter: local, then online
  packages.py   findbib lib              update.py    shared bibliographies
  published.py  arXiv -> published       online.py    every request to another server
  bibparse.py   lossless BibTeX parser   latex.py     LaTeX -> Unicode
  config.py     folders and settings     data/        strings, legacy, editions
  doi/          entries from a DOI or a link:
    pipeline.py   doi.org content negotiation and the steps of an entry
    resolve.py    DOI / arXiv / conference / GitHub dispatch
    publishers/   ieee, springer, acm, spie, iop, cvpr, bmvc
    conferences/  neurips, iclr, pmlr, jmlr, openreview
    github.py preprints.py authors.py keys.py strings.py titles.py pages.py
    editions.py matching.py formatting.py crossref.py geo.py browser.py net.py
    settings.py log.py
    record.py     records the answers of a lookup and replays them offline
```

```bash
pip install -e ".[test]"
pytest            # offline: the network answers are recorded in tests/
```
