"""``findbib update``: download shared bibliographies described by a manifest.

The format of ``manifest.json`` is documented in docs/manifest.md.  In short::

    {
      "format": "findbib-manifest", "version": 1,
      "id": "uliege", "name": "ULiège bibliography", "release": "2026.11.28",
      "files": [
        {"name": "strings.bib", "url": "strings.bib", "type": "bib",
         "size": 98870, "sha256": "…"},
        {"name": "viulab.zip", "url": "viulab.zip", "type": "zip", "size": …, "sha256": "…"}
      ]
    }

Files are installed in ``<data folder>/<id>/``.  A file is downloaded only if
its ``sha256`` differs from the one recorded at the previous update (in
``<data folder>/<id>/.findbib-update.json``) or if an installed file is
missing.  Every download is checked against ``size`` and ``sha256`` before it
replaces anything.  Only files installed by the updater are ever replaced or
removed; the user's own files are never touched.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse
from urllib.request import url2pathname

import requests

from . import __version__, online

MANIFEST_FORMAT = "findbib-manifest"
MANIFEST_VERSION = 1
TYPES = ("bib", "gz", "zip", "sqlite")
STATE_FILE = ".findbib-update.json"
MAX_MANIFEST = 1 << 20              # 1 MiB
MAX_FILE = 1 << 30                  # 1 GiB, downloaded or uncompressed
_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
_ID_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')


class UpdateError(RuntimeError):
    pass


@dataclass
class FileSpec:
    name: str
    url: str
    type: str
    sha256: str
    size: Optional[int] = None
    version: Optional[str] = None
    description: Optional[str] = None


@dataclass
class Manifest:
    id: str
    name: str
    release: str
    files: List[FileSpec]
    url: str


@dataclass
class UpdateReport:
    source: str
    release: str = ""
    downloaded: List[str] = field(default_factory=list)
    unchanged: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    target: str = ""

    def as_dict(self) -> dict:
        return dict(self.__dict__)


# ---------------------------------------------------------------------------
def _headers() -> Dict[str, str]:
    return {"User-Agent": f"findbib/{__version__} (+https://github.com/ULiege-VIULab/findbib)"}


def _check_url(url: str) -> None:
    u = urlparse(url)
    if u.scheme == "https" or u.scheme == "file":
        return
    if u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1"):
        return                       # local tests and mirrors only
    raise UpdateError(f"refusing non-HTTPS URL: {url}")


def _open(url: str):
    """Yield chunks of *url* (https://, http://localhost or file://)."""
    _check_url(url)
    if urlparse(url).scheme == "file":
        path = url2pathname(urlparse(url).path)
        with open(path, "rb") as f:
            while True:
                chunk = f.read(1 << 16)
                if not chunk:
                    return
                yield chunk
    else:
        online.check(url)
        with requests.get(url, headers=_headers(), stream=True, timeout=60) as r:
            r.raise_for_status()
            yield from r.iter_content(1 << 16)


def fetch_manifest(url: str) -> Manifest:
    data = b""
    for chunk in _open(url):
        data += chunk
        if len(data) > MAX_MANIFEST:
            raise UpdateError("manifest larger than 1 MiB")
    try:
        raw = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise UpdateError(f"manifest is not valid JSON: {exc}") from exc
    return parse_manifest(raw, url)


def parse_manifest(raw: dict, url: str) -> Manifest:
    if not isinstance(raw, dict) or raw.get("format") != MANIFEST_FORMAT:
        raise UpdateError(f'not a findbib manifest (format must be "{MANIFEST_FORMAT}")')
    if raw.get("version") != MANIFEST_VERSION:
        raise UpdateError(f"unsupported manifest version {raw.get('version')!r} "
                          f"(this findbib reads version {MANIFEST_VERSION})")
    mid = str(raw.get("id", ""))
    if not _ID_RE.match(mid):
        raise UpdateError("manifest id must be lower case letters, digits, '.', '_' or '-'")
    files, seen = [], set()
    for i, f in enumerate(raw.get("files") or []):
        try:
            spec = FileSpec(name=str(f["name"]), url=urljoin(url, str(f.get("url") or f["name"])),
                            type=str(f.get("type") or _guess_type(f["name"])),
                            sha256=str(f["sha256"]).lower(), size=f.get("size"),
                            version=f.get("version"), description=f.get("description"))
        except (KeyError, TypeError) as exc:
            raise UpdateError(f"files[{i}]: missing {exc}") from exc
        if not _NAME_RE.match(spec.name) or spec.name in seen:
            raise UpdateError(f"files[{i}]: invalid or duplicate name {spec.name!r}")
        if spec.type not in TYPES:
            raise UpdateError(f"files[{i}]: type must be one of {', '.join(TYPES)}")
        if not re.fullmatch(r"[0-9a-f]{64}", spec.sha256):
            raise UpdateError(f"files[{i}]: sha256 must be 64 hexadecimal digits")
        seen.add(spec.name)
        files.append(spec)
    return Manifest(id=mid, name=str(raw.get("name") or mid), release=str(raw.get("release") or ""),
                    files=files, url=url)


def _guess_type(name: str) -> str:
    low = name.lower()
    for ext, t in ((".bib.gz", "gz"), (".gz", "gz"), (".zip", "zip"), (".sqlite", "sqlite")):
        if low.endswith(ext):
            return t
    return "bib"


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
def _download(spec: FileSpec, tmp_dir: str) -> str:
    h = hashlib.sha256()
    n = 0
    path = os.path.join(tmp_dir, "download")
    with open(path, "wb") as out:
        for chunk in _open(spec.url):
            n += len(chunk)
            if n > MAX_FILE or (spec.size is not None and n > spec.size):
                raise UpdateError(f"{spec.name}: larger than announced")
            h.update(chunk)
            out.write(chunk)
    if spec.size is not None and n != spec.size:
        raise UpdateError(f"{spec.name}: size {n} instead of {spec.size}")
    if h.hexdigest() != spec.sha256:
        raise UpdateError(f"{spec.name}: SHA-256 mismatch (file corrupted or manifest outdated)")
    return path


def _unpack(spec: FileSpec, path: str, tmp_dir: str) -> Dict[str, str]:
    """Return {installed name: temporary path} for a verified download."""
    if spec.type in ("bib", "sqlite"):
        return {spec.name: path}
    if spec.type == "gz":
        name = spec.name[:-3] if spec.name.lower().endswith(".gz") else spec.name + ".bib"
        out_path = os.path.join(tmp_dir, "gunzip")
        with gzip.open(path, "rb") as src, open(out_path, "wb") as dst:
            _copy_limited(src, dst)
        return {name: out_path}
    out: Dict[str, str] = {}
    with zipfile.ZipFile(path) as z:
        total = 0
        for info in z.infolist():
            if info.is_dir():
                continue
            base = os.path.basename(info.filename)
            if not _NAME_RE.match(base) or not base.lower().endswith((".bib", ".sqlite")):
                continue                     # README, __MACOSX/…: ignored
            total += info.file_size
            if total > MAX_FILE:
                raise UpdateError(f"{spec.name}: archive too large once uncompressed")
            if base in out:
                raise UpdateError(f"{spec.name}: two members named {base}")
            dst_path = os.path.join(tmp_dir, "zip-" + base)
            with z.open(info) as src, open(dst_path, "wb") as dst:
                _copy_limited(src, dst)
            out[base] = dst_path
    if not out:
        raise UpdateError(f"{spec.name}: no .bib or .sqlite file in the archive")
    return out


def _copy_limited(src, dst) -> None:
    n = 0
    for chunk in iter(lambda: src.read(1 << 16), b""):
        n += len(chunk)
        if n > MAX_FILE:
            raise UpdateError("uncompressed file too large")
        dst.write(chunk)


def _load_state(target: str) -> dict:
    try:
        with open(os.path.join(target, STATE_FILE), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_state(target: str, state: dict) -> None:
    path = os.path.join(target, STATE_FILE)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(path + ".tmp", path)


def update(data_dir: str, manifest_url: str, check_only: bool = False) -> UpdateReport:
    """Synchronise ``<data_dir>/<id>/`` with the manifest at *manifest_url*."""
    report = UpdateReport(source=manifest_url)
    manifest = fetch_manifest(manifest_url)
    report.release = manifest.release
    target = os.path.join(os.path.abspath(data_dir), manifest.id)
    report.target = target
    state = _load_state(target)
    old_files: Dict[str, dict] = state.get("files", {})
    new_state = {"manifest": manifest_url, "id": manifest.id, "name": manifest.name,
                 "release": manifest.release, "files": {}}

    for spec in manifest.files:
        prev = old_files.get(spec.name)
        if prev and prev.get("sha256") == spec.sha256 and all(
                os.path.exists(os.path.join(target, n)) for n in prev.get("installed", [])):
            report.unchanged.append(spec.name)
            new_state["files"][spec.name] = prev
            continue
        if check_only:
            report.downloaded.append(spec.name)
            continue
        try:
            with tempfile.TemporaryDirectory(prefix="findbib-") as tmp:
                path = _download(spec, tmp)
                produced = _unpack(spec, path, tmp)
                os.makedirs(target, exist_ok=True)
                for name, src in produced.items():
                    dst = os.path.join(target, name)
                    shutil.copyfile(src, dst + ".part")
                    os.replace(dst + ".part", dst)
            for name in (prev or {}).get("installed", []):
                if name not in produced:
                    _remove(target, name, report)
            new_state["files"][spec.name] = {"sha256": spec.sha256, "version": spec.version,
                                             "installed": sorted(produced)}
            report.downloaded.append(spec.name)
        except (UpdateError, OSError, requests.RequestException, zipfile.BadZipFile) as exc:
            report.errors.append(f"{spec.name}: {exc}")
            if prev:
                new_state["files"][spec.name] = prev     # keep the previous version

    if not check_only:
        listed = {s.name for s in manifest.files}
        for name, prev in old_files.items():
            if name not in listed:                      # dropped from the manifest
                for inst in prev.get("installed", []):
                    _remove(target, inst, report)
        if os.path.isdir(target) or new_state["files"]:
            os.makedirs(target, exist_ok=True)
            _save_state(target, new_state)
    return report


def _remove(target: str, name: str, report: UpdateReport) -> None:
    if not _NAME_RE.match(name):
        return
    try:
        os.remove(os.path.join(target, name))
        report.removed.append(name)
    except FileNotFoundError:
        pass


def make_manifest(files: List[str], manifest_id: str, name: str, release: str,
                  base_url: str = "") -> dict:
    """Helper for the server side: describe local *files* (see docs/manifest.md)."""
    out = []
    for p in files:
        base = os.path.basename(p)
        out.append({"name": base, "url": urljoin(base_url, base) if base_url else base,
                    "type": _guess_type(base), "size": os.path.getsize(p), "sha256": sha256_file(p)})
    return {"format": MANIFEST_FORMAT, "version": MANIFEST_VERSION, "id": manifest_id,
            "name": name, "release": release, "files": out}
