# findbib: clean, normalized BibTeX entries

> **Version 1.0.0 (December 2026)**

findbib has two purposes:

1. **Provide a clean BibTeX entry** from a DOI, an arXiv id or the link of a paper, ready to
   cite, without the hand corrections that most sources need.
2. **Print normalized entries.** The same paper gets different entries from Google
   Scholar, dblp, OpenReview, Crossref or the publisher, and they change over time.
   findbib always writes them the same way: the same rules for keys, titles, authors
   and pages, and the same names of journals, conferences, publishers and cities,
   taken from `strings.bib` (see [Names of journals and conferences](#names-of-journals-and-conferences)).

It works in two modes:

- **(A) Command line**: convert a DOI or a URL into a BibTeX entry
  (`findbib 10.1109/TIP.2010.2101613`).
- **(B) Web page**: the same page as https://findbib.uliege.be, run on your own
  computer (`findbib` alone), to search interactively in the findbib library and your
  own `.bib` files, and fetch online what is not there.

findbib succeeds [doi2bib](https://github.com/vandroogenbroeckmarc/doi2bib).

## Installation

Python 3.9 or later.

```bash
pip install findbib
pip install "findbib[browser]"   # optional: headless Chrome, a last resort for a few publisher pages
```

[pipx](https://pipx.pypa.io/) (`pipx install findbib`) keeps findbib apart from your
other Python packages.

## Mode A: the command line

```bash
findbib 10.1109/TIP.2010.2101613          # an entry: from your files if there, otherwise online
findbib https://arxiv.org/abs/2505.19175  # a DOI, an arXiv id, a doi.org, arXiv, conference or GitHub link
findbib doi 10.1109/TIP.2010.2101613      # always online
findbib vibe background                   # words: the best match in your files (others on stderr)
findbib search droogenbroeck vibe 2011    # list the matching entries
findbib get Barnich2011ViBe --mode short  # one entry, with short names
findbib lib add cv icassp                 # add a package and a venue of the findbib library
findbib lib update                        # download what changed in the library
findbib info                              # folders, number of entries, parse problems
```

The entry goes to stdout and the warnings to stderr, so `findbib doi X >> refs.bib`
only appends the entry. `findbib get` is needed only when the text is a command name
(`findbib get index`).

## Mode B: the web page

`findbib` alone starts a small server on 127.0.0.1 and opens your browser on the
same page as https://findbib.uliege.be:

- type a few words (author, title, year, acronym, key, DOI, arXiv id…) in a single
  field: suggestions appear as you type, from the findbib library and your own files;
- choose one with the arrow keys and press Enter to see its BibTeX entry;
- if nothing is found, Enter fetches the entry online and saves it, so that you find
  it locally next time.

The search:

- **One field for everything**: words of the title, names (accents optional:
  `deliege` finds `Deli{\`e}ge`), year, venue acronym (`tip`, `cvpr`), key, DOI.
  Every word must match. Year, author, title and venue count more; the
  `keywords` field (the library puts the name of a model there: `SAM` for
  "Segment Anything") is searched last.
- **Three views of an entry**: as in the file (`booktitle = c-ieee-cvpr`), with
  full names (`strings.bib`) or with short names (`strings-short.bib`).
- **Your data folder**: every `.bib` file of one folder and its sub-folders.

| | default data folder |
|---|---|
| macOS | `~/Library/Application Support/findbib` |
| Linux | `~/.local/share/findbib` |
| Windows | `%LOCALAPPDATA%\findbib` |

Change it in the page (*Library and settings*), with `--data-dir … --set-default`
or with `FINDBIB_DATA_DIR`. Entries fetched online are appended to
`findbib-fetched.bib` (this can be turned off in the page). A file with a syntax
error is read entry by entry; `findbib info` lists the broken entries. The index
is a cache in the user cache folder.

## A clean, normalized entry

From a DOI, `doi:…`, a doi.org link, an arXiv id or link (`2505.19175`,
`arXiv:2505.19175`), or the page of a paper at NeurIPS, ICLR, ICML/PMLR, JMLR,
OpenReview, BMVC or the CVF open-access site, findbib

- corrects the fields that Crossref often gets wrong;
- makes the key from the first author, the year, the first word(s) of the title and
  the venue (`Barnich2011ViBe-tip`); keys are made of letters and digits only;
- replaces the names of journals, conferences, publishers and cities by the `@string`
  macros of `strings.bib`, so that a venue has one name whatever the source;
- converts Unicode to 7-bit LaTeX and protects capitalised words of the title
  (`{ViBe}`, `{Gaussian}`, `{3D}`) and proper names, countries and cities as whole words;
- gives conference papers the month and city of their edition, and journal articles
  the year and month of their issue;
- puts a paper number (Elsevier `110765`, MDPI, IET `e70022`) in `eid`, not in `pages`;
- reads the publisher pages of IEEE, Springer (LNCS…), ACM, SPIE and IOP when Crossref
  lacks something. Elsevier and MDPI entries come from Crossref alone: without pages
  in Crossref, they have no `pages` field;
- handles preprint servers (arXiv, bioRxiv, PsyArXiv, SSRN, TechRxiv, Research
  Square, Zenodo…) and completes arXiv author lists that end with "et al.".

```bibtex
@inproceedings{Cioppa2020AContextaware-cvpr,
	title = {A Context-Aware Loss Function for Action Spotting in Soccer Videos},
	author = {Cioppa, Anthony and Deliege, Adrien and Giancola, Silvio and Ghanem, Bernard and Van Droogenbroeck, Marc and Gade, Rikke and Moeslund, Thomas B.},
	booktitle = c-ieee-cvpr,
	pages = {13123-13133},
	month = Jun,
	year = {2020},
	publisher = p-ieee-short,
	address = city-seattle,
	keywords = {},
	fb-version = {1.0.0},
	doi = {10.1109/cvpr42600.2020.01314}
}
```

Google Scholar's entry for the same paper has no month, address or publisher, loses
the capitals of the title, cuts long author lists with "and others", has no DOI and
uses no macros.

**arXiv and the published version.** For an arXiv paper, findbib looks for its
published version in your local files and your copy of the library (the DOI that
arXiv records, or the same title and authors) and gives that entry instead. The
console says why: `arXiv:2103.14030 was published as Liu2021Swin-iccv`, or
`Liu2021Swin-arxiv (refs.bib) is outdated: published as Liu2021Swin-iccv`.

**GitHub repositories.** A repository link gives an entry to cite the code
itself (`@misc{VanDroogenbroeck2021Vibe-github, …, howpublished = rep-github}`):
its name as title, its contributors as authors (first the main one, then
alphabetically; with more than 10, the first one and "others"), the date of
creation (stable key), and the version tag or the date of access in `note`. A link
to a tag, a release or a commit gives that version. GitHub allows 60 requests an
hour without an account; a lookup needs about 4.

## Names of journals and conferences

The same conference appears as "CVPR", "Proc. IEEE/CVF Conf. Comput. Vis. Pattern
Recognit.", "2020 IEEE/CVF Conference on Computer Vision and Pattern Recognition
(CVPR)"… depending on the source and the year. findbib writes it once,
`booktitle = c-ieee-cvpr`, a `@string` macro of
[strings.bib](https://github.com/ULiege-VIULab/findbib/blob/main/src/findbib/data/strings.bib),
whose short form is in
[strings-short.bib](https://github.com/ULiege-VIULab/findbib/blob/main/src/findbib/data/strings-short.bib).
The same holds for journals, publishers, preprint servers and cities. To switch a
LaTeX document to short names, replace one file:

    \bibliography{bib/strings,bib/myrefs}
    \bibliography{bib/strings-short,bib/myrefs}

A name is `<type>-<owner>-<acronym>` (`j-ieee-tip`, `c-ieee-cvpr`, `c-nips`), and is
used only in the field of its type:

| Type | Field | Type | Field |
|---|---|---|---|
| `j` journal | `journal` | `p` publisher | `publisher` |
| `c` conference | `booktitle` | `e` preprint server | `journal`, `publisher`, `eprinttype` |
| `w` workshop | `booktitle` | `city` | `address`, `location` |
| `b` book | `booktitle` | `s` series | `series` |
| `rep` code repository | `howpublished` | | |

findbib ships these files; copies in your data folder win. Entries with the former
names (`ieee-tip`, `lncs`…) still work with [legacy.bib](https://github.com/ULiege-VIULab/findbib/blob/main/src/findbib/data/legacy.bib)
before `strings.bib`. Without a macro, the name is kept in full.

## The findbib library

The library (https://findbib.uliege.be/lib/) holds the papers of major conferences and
journals, built from dblp and the publishers, with keys that never change: one `.bib`
file per edition (`proceedings/cvpr/cvpr2025/cvpr2025.bib`) and a `MANIFEST.json`.
It is released once a month (`2026-12`).

Venues are grouped in *packages*, the subcategories of
[Google Scholar Metrics](https://scholar.google.com/citations?view_op=top_venues&vq=eng):
`cv`, `ai`, `cl` (computational linguistics), `sp` (signal processing), `mm`
(multimedia), `dm` (data mining), `rs` (remote sensing), `general`. Four collections of arXiv papers
complete them: `models` (foundation models), `datasets`, `benchmarks` and `challenges`.

```bash
findbib lib list            # packages and venues: entries, size, what you have
findbib lib add cv          # a package; or a venue alone: findbib lib add icassp
findbib lib status          # what an update would change (downloads nothing)
findbib lib update          # nothing chosen yet: installs the default, CVPR
findbib lib remove cvpr
```

findbib stores your choice, not a list of files: each update downloads the new and
changed editions (SHA-256) and deletes the withdrawn ones. The files go to
`<data folder>/findbib-lib/`; do not put your own files there. In the search, your
own entries come first; a library entry with the same key or DOI is hidden. With each
venue comes its search database (`<venue>.sqlite`), which lets the page search the
whole library (more than 300,000 entries) in milliseconds.

## Network and privacy

findbib goes online only to look up something that is not in your files, and for
`findbib doi`, `findbib update` and `findbib lib` (except `remove`).

- doi.org, Crossref, arxiv.org, OpenReview, DBLP, GitHub, Nominatim (OpenStreetMap)
  and findbib.uliege.be receive a `User-Agent` that names findbib, its version and its
  web page. Only a DOI or a doi.org link is ever sent to doi.org.
- No e-mail address is sent unless you set `FINDBIB_EMAIL=you@example.org`; it then
  goes only to the Crossref API (its "polite" pool) and to Nominatim.
- Publisher pages are fetched with a browser-like `User-Agent`, since some block
  other clients.
- The local page listens on 127.0.0.1 only, and every request carries a random token
  known only to the page.

## More

- [Changes from version to version](https://github.com/ULiege-VIULab/findbib/blob/main/CHANGELOG.md)
- [Shared bibliographies: publish your group's bibliography](https://github.com/ULiege-VIULab/findbib/blob/main/docs/manifest.md)
- [For developers: the source code and the tests](https://github.com/ULiege-VIULab/findbib/blob/main/docs/developers.md)

## Use at your own risk

Crossref fields are often wrongly encoded, even by well-known publishers, so some
entries will be wrong, although more than 9 out of 10 are right in daily practice.
Read the "VERIFY" messages shown under an entry. Suggestions are welcome!

## Credits

**Marc Van Droogenbroeck** (University of Liège) wrote doi2bib and findbib;
**Anthoy Cioppa** and **Adrien Deliège** helped design;
**Renaud Vandeghen** helped design and write doi2bib. 

Licence: [GNU Affero General Public License v3.0](https://github.com/ULiege-VIULab/findbib/blob/main/LICENSE).
