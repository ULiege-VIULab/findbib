# findbib: find a BibTeX entry in your own files, or get a clean one from its DOI

> **Version 0.1.0 (November 2026).** The shared bibliography server
> (`find.uliege.be/bib`) does not exist yet; it is described here as planned.

findbib is the successor of [doi2bib](https://github.com/vandroogenbroeckmarc/doi2bib),
written by **Marc Van Droogenbroeck** with **Renaud Vandeghen**, who helped
design and write doi2bib. It keeps everything doi2bib does and adds a search
in your own BibTeX files:

- type a few words (author, title, year, acronym, citation key, DOI, arXiv id…)
  in a single field: suggestions appear below it as you type;
- choose one with the arrow keys and press Enter to see its BibTeX entry;
- if nothing is found in your files, Enter fetches the entry online with the
  doi2bib pipeline, and saves it so that you will find it locally next time.

Everything runs on your computer: `findbib` alone starts a small local server
on 127.0.0.1 and opens your browser on it; `findbib` followed by a text or a
DOI prints the entry in the console.

## Features

### Search in your own bibliography (new)

- **One field for everything**: words of the title, author names (accents optional:
  `deliege` finds `Deli{\`e}ge`), year, journal or conference acronym (`tip`,
  `cvpr`), key, DOI. Every word must match; results are ranked (year, author,
  title and venue count more than other fields), then by most recent year.
- **Three ways to show an entry**: *as in the file* (`@string` macros kept,
  e.g. `booktitle = ieee-c-icvprx`), *full names* (macros expanded with
  `abbreviation.bib`) or *abbreviated names* (with `abbreviation-short.bib`).
- **Your own data folder**: findbib reads every `.bib` file of one folder (and
  its sub-folders). The folder can be changed in the page, on the command line
  (`--data-dir`) or with `FINDBIB_DATA_DIR`.
- **Shared bibliographies**: `findbib update` downloads bibliographies published
  by a server (raw `.bib`, zipped, gzipped, or a prebuilt index) and only
  downloads the files that changed (SHA-256 check). See
  [docs/manifest.md](https://github.com/ULiege-VIULab/findbib/blob/main/docs/manifest.md).

### Clean BibTeX from a DOI (the doi2bib features)

- corrects misformed Crossref fields given a DOI;
- replaces keys by a nomenclature containing the first author's name, the year of
  publication, the first word(s) of the title and the venue (`Barnich2011ViBe-ieee-tip`);
- substitutes journal/proceedings names by a `@string` macro if available, and
  can suggest a short abbreviation otherwise (if you have the ISSN LTWA, see below);
- transforms Unicode characters (UTF-8) into 7-bit ASCII LaTeX;
- protects capitalised words of the title (`{ViBe}`, `{Gaussian}`, `{3D}`) whenever possible;
- guesses page numbers when the web page mentions them or when the PDF is publicly available;
- works for many publishers (IEEE, Springer series such as LNCS, ACM, Elsevier,
  MDPI, SPIE, IOP) and preprint servers (arXiv, bioRxiv, PsyArXiv, SSRN,
  TechRxiv, Research Square, Zenodo…);
- accepts arXiv links (`https://arxiv.org/abs/2505.19175`) and, new in findbib,
  `arXiv:2505.19175`, `2505.19175` and `doi:10.xxxx/...`;
- conferences without DOIs: NeurIPS, ICLR, ICML/PMLR and OpenReview links;
- arXiv entries whose author list ends with "et al." are completed from arxiv.org.

The output for a given DOI is meant to be **identical** to doi2bib's, except for
a few corrections and for the abbreviations suggested from the ISSN LTWA, which
you have to provide (see [Abbreviations](#abbreviations-from-the-doi2bib-readme)).
This was
checked on 13 test cases (journal, IEEE/ACM/Springer/SPIE conferences, MDPI,
Elsevier, arXiv, Research Square, an unknown DOI) by running both programs on
the same recorded answers (`tests/`); it still has to be checked against the
live services.

## Installation

Python 3.9 or later.

```bash
pip install findbib
# optional: headless Chrome, used as a last resort for Springer's bot wall,
# MDPI/ACM page counts and the NeurIPS virtual site (needs Google Chrome)
pip install "findbib[browser]"
```

[pipx](https://pipx.pypa.io/) (`pipx install findbib`) keeps findbib and its
dependencies apart from your other Python packages. To install the development
version from a clone of the repository:

```bash
git clone https://github.com/ULiege-VIULab/findbib.git
cd findbib
pip install .
```

## Usage

```bash
findbib                                   # opens the search page in your browser
findbib 10.1109/TIP.2010.2101613          # print one entry: local if you have it, otherwise online
findbib vibe background                   # print the best local match (other matches: noted on stderr)
findbib search droogenbroeck vibe 2011    # list matching entries
findbib get Barnich2011ViBe --mode short  # print one entry
findbib get index                         # 'get' is only needed if the text is a command name
findbib doi 10.1109/TIP.2010.2101613      # always online, like doi2bib
findbib doi -vv https://doi.org/10.1145/3552437.3558545
findbib update                            # download the shared bibliographies
findbib info                              # folders, number of entries, parse problems
```

| doi2bib | findbib |
|---|---|
| `doi2bib 10.1109/TIP.2010.2101613` | `findbib doi 10.1109/TIP.2010.2101613` |
| `doi2bib -v …`, `-vv …` | `findbib doi -vv …`, `-vvv …` (`-v` only shows the decisions) |
| warnings mixed with the entry on stdout | entry on stdout, warnings on stderr, so `findbib doi X >> refs.bib` only appends the entry |

The command is called `findbib doi` rather than `doi2bib` because the name
`doi2bib` is already taken on PyPI by another package.

## Your data folder

| | default location ([platformdirs](https://platformdirs.readthedocs.io/)) |
|---|---|
| macOS | `~/Library/Application Support/findbib` |
| Linux | `~/.local/share/findbib` |
| Windows | `%LOCALAPPDATA%\findbib` |

Put your `.bib` files there, or point findbib at the folder where they already
are (`findbib --data-dir ~/Documents/biblio --set-default`, or *Library and
settings* at the bottom of the page). Rules:

- every `*.bib` file is searched; hidden files and folders are ignored;
- `abbreviation.bib` defines the full names of the `@string` macros, and
  `abbreviation-short.bib` the short ones. findbib ships the current copies
  from doi2bib, so the folder works without them; copies in your folder win;
- entries fetched online are appended to `findbib-fetched.bib` (you can edit
  it, or turn this off in the page);
- a file with a syntax error is read entry by entry: the broken entries are
  skipped and listed by `findbib info`;
- the index (a cache) lives in the user cache folder and can always be deleted.

## Network and privacy

findbib contacts the network only when you look up a DOI, an arXiv id or a
supported URL that is not in your files (in the page or in the console), or
when you run `findbib doi` or `findbib update`.

- doi.org (DOI content negotiation, as doi2bib),
  [Crossref](https://api.crossref.org/), Unpaywall, arxiv.org, OpenReview,
  DBLP and Nominatim (OpenStreetMap) receive a `User-Agent` that names findbib,
  its version and its web page, as asked by Crossref's
  [API etiquette](https://crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/).
  No e-mail address is sent unless you set one: `export FINDBIB_EMAIL=you@example.org`
  (the former `DOI2BIB_EMAIL` still works). Crossref then puts you in its
  "polite" pool, and Unpaywall gets your address instead of a placeholder.
- Publisher pages (Springer, IEEE Xplore, SPIE, NeurIPS proceedings) are
  fetched with a browser-like `User-Agent`, as in doi2bib, because some of
  them block other clients.
- The local page is served on 127.0.0.1 only and every request must carry a
  random token that only the page knows, so other web sites cannot use it.

## Abbreviations (from the doi2bib README)

findbib, like doi2bib, was initially tuned for electrical engineering and
computer science, but works for many other domains. To keep references
consistent, journal and conference names are replaced by the `@string`
macros of [abbreviation.bib](https://github.com/ULiege-VIULab/findbib/blob/main/src/findbib/data/abbreviation.bib), with its
companion [abbreviation-short.bib](https://github.com/ULiege-VIULab/findbib/blob/main/src/findbib/data/abbreviation-short.bib)
for short names. To switch from long to short names in a LaTeX document, only
replace `abbreviation` by `abbreviation-short` (the abbreviation file must come
first):

    \bibliography{bib/abbreviation,bib/myrefs}
    \bibliography{bib/abbreviation-short,bib/myrefs}

If no macro is found, findbib can suggest an abbreviation in the
`shortjournalproceedings` field, following the ISSN List of Title Word
Abbreviations (LTWA). It is up to you to keep it or to add it to your own copy
of the abbreviation files. The search page can also show any entry with full
or short names directly.

The LTWA belongs to the ISSN International Centre: findbib neither ships nor
downloads it. If you have a copy (the CSV published by ISSN, or doi2bib's
`abbrev.txt.gz`), set `FINDBIB_LTWA=/path/to/file`. Without it, entries simply
have no `shortjournalproceedings`; the `@string` macros do not depend on it.

Migrating from doi2bib: `BIBLIOGRAPHYDIR` is no longer required. If it is set
and `$BIBLIOGRAPHYDIR/bib/abbreviation.bib` exists, it is still used for DOI
lookups from the command line; otherwise the `abbreviation.bib` of your data
folder, then the copy shipped with findbib. The raw doi.org answers that
doi2bib saved in `$BIBLIOGRAPHYDIR/log` now go to the user log folder
(`.../findbib/doi-raw`), named after the percent-encoded DOI (`<DOI>.bib`).
Next to it, `<DOI>.json` records every answer received during the lookup (URL,
status code, headers, body); a URL without a DOI is recorded under a timestamp.
`findbib.doi.replay("<file>.json")` rebuilds the entry offline from a record.

## Some excellent reasons to prefer findbib (doi2bib) to what Google Scholar provides

(1) While Google Scholar gives an acceptable BibTeX entry, it usually needs
editing. For journal entries the month is missing; for conference entries the
month, address and publisher are missing; titles lose their capitals
(“Gaussian” should be `{Gaussian}`); long author lists are truncated with
“and others”; arXiv papers become `journal={arXiv preprint arXiv:1806.06519}`.
Compare with findbib:

```bibtex
@article{Deliege2018HitNet-arxiv,
	title = {{HitNet}: a neural network with capsules embedded in a {Hit-or-Miss} layer, extended with hybrid data augmentation and ghost capsules},
	author = {Deli{\`e}ge, Adrien and Cioppa, Anthony and Van Droogenbroeck, Marc},
	journal = arxiv,
	volume = {abs/1806.06519},
	year = {2018},
	publisher = {arXiv},
	eprint = {1806.06519},
	keywords = {},
	eprinttype = {arXiv},
	doi = {10.48550/arXiv.1806.06519},
	url = {https://doi.org/10.48550/arXiv.1806.06519}
}
```

Useful `doi` and `url` fields are not provided by Scholar either.

(2) Macro strings are not handled by "commercial" BibTeX generators. Macros
keep references consistent and let you replace long names ("IEEE/CVF
Conference on Computer Vision and Pattern Recognition (CVPR)") by short ones
("IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR)") in one place.

## Sharing a bibliography

A group can publish its bibliography as static files plus a `manifest.json`
listing each file with its size and SHA-256. `findbib update` installs them
in `<data folder>/<id>/`, downloads only what changed and never touches your
own files. The format is in
[docs/manifest.md](https://github.com/ULiege-VIULab/findbib/blob/main/docs/manifest.md); the default
source will be `https://find.uliege.be/bib/manifest.json` (not online yet).
Only publish files that may be redistributed.

## For developers

```
src/findbib/
  cli.py          command line            server.py   local web server
  search.py       in-memory search        static/     the page
  index.py        SQLite index (cache)    update.py   manifest downloads
  lookup.py       Enter: local, then online
  bibparse.py     lossless BibTeX parser  latex.py    LaTeX -> Unicode
  data/           abbreviation.bib, abbreviation-short.bib
  doi/            the former doi2bib, one module per concern:
    pipeline.py     doi.org content negotiation and the 13 steps of get_entry
    resolve.py      DOI / arXiv / conference URL dispatch
    publishers/     springer, ieee, acm, mdpi, spie, iop, elsevier, cvpr
    conferences/    neurips, openreview, iclr, pmlr (+ metadata tables)
    preprints.py authors.py keys.py matching.py formatting.py ltwa.py
    crossref.py geo.py pdf.py browser.py net.py settings.py log.py
    record.py       records the answers of a lookup and replays them offline
```

```bash
pip install -e ".[test]"
pytest
```

The tests run offline: network answers are recorded in `tests/conftest.py`.

Changes in the DOI code besides the split into modules: no global state (the
verbosity and paths are in `findbib.doi.settings`); errors raise exceptions
instead of calling `exit()`; warnings are collected so that the page can show
them; the LTWA and `abbreviation.bib` are loaded once instead of at every
call; Selenium and the PDF reader are optional or replaced
(`pypdf`, the maintained successor of [PyPDF2](https://pypi.org/project/PyPDF2/);
Selenium ≥ 4.6 finds chromedriver by itself with
[Selenium Manager](https://selenium.dev/documentation/selenium_manager), so
`webdriver-manager` is gone; ACM pages are rendered with Selenium instead of
the unmaintained `requests-html`); three crashes are fixed (an error message
with a wrong number of arguments, CVPR years missing from the city table, a
missing `shortjournalproceedings` field).

## Current version and future plans

0.1.0 (November 2026): first version of the package. Planned: the
shared bibliography server, live tests against doi.org, and a way to search
Crossref by title when no DOI is known.

## Use at your own risk

We did our best to limit manual corrections but, believe us, Crossref fields
given a DOI are quite often wrongly encoded (even by well-known publishers).
There will therefore be mistakes in some BibTeX entries, although in daily
practice more than 9 out of 10 references are right. Read the "VERIFY"
messages that findbib shows under an entry. Suggestions for improvement are
welcome!

## Credits and disclaimer

- **Marc Van Droogenbroeck** (University of Liège): doi2bib and findbib.
- **Renaud Vandeghen**: helped design and write doi2bib.

Some initial doi2bib code (largely modified since) came from a GitHub site
that we cannot trace back. If you wrote it, please tell us and we will credit
you. We are also grateful to all the developers who make their code available.

Licence: [GNU Affero General Public License v3.0](https://github.com/ULiege-VIULab/findbib/blob/main/LICENSE), like doi2bib.
