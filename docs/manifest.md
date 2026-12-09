# Shared bibliographies

A group can publish its bibliography as static files plus a `manifest.json`
(format below).
`findbib update` installs them in `<data folder>/<id>/` and downloads only what
changed. The default source is `https://find.uliege.be/bib/manifest.json`.
Only publish files that may be redistributed.

The server only has to publish static files: the bibliographies and one
`manifest.json` that describes them.

## The `manifest.json` format (version 1)

### Example

```json
{
  "format": "findbib-manifest",
  "version": 1,
  "id": "uliege",
  "name": "ULiège shared bibliography",
  "release": "2026.11.28",
  "generated": "2026-11-28T12:00:00Z",
  "files": [
    {
      "name": "strings.bib",
      "url": "strings.bib",
      "type": "bib",
      "size": 98870,
      "sha256": "3f5c…64 hexadecimal digits…",
      "version": "2026-11-26",
      "description": "@string macros, full names"
    },
    {
      "name": "strings-short.bib",
      "type": "bib",
      "size": 77714,
      "sha256": "…"
    },
    {
      "name": "viulab.zip",
      "url": "https://find.uliege.be/bib/archives/viulab-2026.11.28.zip",
      "type": "zip",
      "size": 1234567,
      "sha256": "…"
    }
  ]
}
```

### Fields

| Field | Required | Meaning |
|---|---|---|
| `format` | yes | always `"findbib-manifest"` |
| `version` | yes | format version, `1`. A client refuses versions it does not know. |
| `id` | yes | short name of the source: lower-case letters, digits, `.`, `_`, `-` (max. 64). Files are installed in `<data folder>/<id>/`. |
| `name` | no | human-readable name, shown by the interface |
| `release` | no | version of the dataset as a whole (free text; a date is convenient) |
| `generated` | no | ISO 8601 time of generation (informative) |
| `files` | yes | list of files, see below |

Each element of `files`:

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | file name once installed (`[A-Za-z0-9][A-Za-z0-9._-]*`, no folders) |
| `url` | no | where to download it; relative URLs are resolved against the manifest URL (RFC 3986). Default: `name`. |
| `type` | no | `bib`, `gz` (gzip-compressed .bib), `zip` (archive of .bib and/or .sqlite files) or `sqlite` (prebuilt findbib index). Default: guessed from the extension. |
| `size` | recommended | size in bytes of the downloaded file |
| `sha256` | yes | SHA-256 of the **downloaded** file (the archive for `zip`/`gz`), 64 hexadecimal digits |
| `version` | no | version of this file (informative) |
| `description` | no | informative |

### Client behaviour

1. Download `manifest.json` (HTTPS only; at most 1 MiB).
2. For each file, compare `sha256` with the value recorded at the previous
   update in `<data folder>/<id>/.findbib-update.json`. If they are equal and
   the installed files still exist, nothing is downloaded.
3. Otherwise, download to a temporary file, refuse it if its size or SHA-256
   differs from the manifest, unpack it (`gz`: one file named `name` without
   `.gz`; `zip`: every `.bib` and `.sqlite` member, flattened to its base
   name, other members ignored, at most 1 GiB uncompressed), then replace the
   installed copy atomically.
4. Files that were installed by a previous update but are no longer produced
   (dropped from the manifest, or no longer in the archive) are deleted.
   Files the user put in the data folder are never touched.
5. If a file fails, the previous copy is kept and the error is reported.

### Prebuilt indexes (`type: sqlite`)

A `.sqlite` file is used directly (read-only) if it is a findbib index
(`meta.format = "findbib-index"`, `meta.schema = "1"`, see
`src/findbib/index.py`). Build one with:

    findbib index --export uliege.sqlite all.bib strings.bib strings-short.bib

This is useful for very large bibliographies; for most cases plain `.bib`
files are simpler, and findbib indexes them locally anyway.

These are not the *search databases* of the findbib library
(`meta.format = "findbib-search"`, `src/findbib/searchdb.py`): one per venue of the
library, `<venue path>/<venue>.sqlite`, generated on the server by
`findbib-lib searchdb` and not listed in the library's `MANIFEST.json`. They are
never read as prebuilt indexes; the server of findbib searches them (see the
README, "The findbib library").

### crossref

A `.bib` file may write the fields shared by a proceedings volume once, in a
`@proceedings` entry placed after the entries that name it in `crossref`
(the findbib libraries do so). findbib resolves the crossref when it indexes
the file: each entry gets the fields of its parent that it lacks (except
`title`, `doi`, `url`, `key`...; the parent's `title` becomes `booktitle` if
neither has one) and loses its `crossref` field, so it is shown, copied and
saved complete. Only a parent in the same file is used.

### Producing a manifest

```python
from findbib.update import make_manifest
import json
m = make_manifest(["strings.bib", "strings-short.bib", "viulab.zip"],
                  manifest_id="uliege", name="ULiège shared bibliography",
                  release="2026.11.28")
json.dump(m, open("manifest.json", "w"), indent=2)
```

### What this does and does not protect against

The SHA-256 values detect corrupted or truncated downloads and stop a
partially updated folder. They do **not** protect against a compromised
server, since the manifest comes from the same server. If that matters later,
version 2 could add a signature of `manifest.json` (for example with
minisign or Sigstore) and pin the public key in findbib.

### Licensing reminder

Only publish files that may be redistributed. The private `all.bib` of the
findbib web prototype is marked "DO NOT DISTRIBUTE" and must not be listed.
