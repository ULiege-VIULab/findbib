import json
import os
import zipfile

import pytest

from findbib import update as up


def _publish(tmp_path, files, release="1"):
    srv = tmp_path / "server"
    srv.mkdir(exist_ok=True)
    paths = []
    for name, data in files.items():
        p = srv / name
        p.write_bytes(data)
        paths.append(str(p))
    m = up.make_manifest(paths, "uliege", "Test bibliography", release)
    (srv / "manifest.json").write_text(json.dumps(m))
    return (srv / "manifest.json").as_uri()


def _zip(members):
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in members.items():
            z.writestr(n, d)
    return buf.getvalue()


def test_first_update_then_nothing_to_do(tmp_path):
    url = _publish(tmp_path, {"a.bib": b"@misc{A1, title={a}}\n",
                              "pack.zip": _zip({"x/b.bib": "@misc{B1, title={b}}\n",
                                                "../evil.bib": "@misc{E, title={e}}\n",
                                                "README.txt": "ignored"})})
    data = tmp_path / "data"
    r = up.update(str(data), url)
    assert sorted(r.downloaded) == ["a.bib", "pack.zip"] and not r.errors
    assert sorted(os.listdir(data / "uliege")) == [".findbib-update.json", "a.bib", "b.bib", "evil.bib"]
    assert not (data / "evil.bib").exists()          # no path traversal
    r = up.update(str(data), url)
    assert r.downloaded == [] and sorted(r.unchanged) == ["a.bib", "pack.zip"]


def test_only_changed_files_are_downloaded_and_dropped_ones_removed(tmp_path):
    url = _publish(tmp_path, {"a.bib": b"@misc{A1}\n", "b.bib": b"@misc{B1}\n"})
    data = tmp_path / "data"
    up.update(str(data), url)
    os.remove(tmp_path / "server" / "b.bib")
    url = _publish(tmp_path, {"a.bib": b"@misc{A2}\n"}, release="2")
    r = up.update(str(data), url)
    assert r.downloaded == ["a.bib"] and r.removed == ["b.bib"]
    assert (data / "uliege" / "a.bib").read_bytes() == b"@misc{A2}\n"


def test_checksum_mismatch_keeps_previous_file(tmp_path):
    url = _publish(tmp_path, {"a.bib": b"@misc{A1}\n"})
    data = tmp_path / "data"
    up.update(str(data), url)
    m = json.loads((tmp_path / "server" / "manifest.json").read_text())
    (tmp_path / "server" / "a.bib").write_bytes(b"@misc{XX}\n")       # same size, other content
    m["files"][0]["sha256"] = "0" * 64
    (tmp_path / "server" / "manifest.json").write_text(json.dumps(m))
    r = up.update(str(data), url)
    assert r.errors and "SHA-256" in r.errors[0]
    assert (data / "uliege" / "a.bib").read_bytes() == b"@misc{A1}\n"


def test_manifest_validation():
    with pytest.raises(up.UpdateError):
        up.parse_manifest({"format": "findbib-manifest", "version": 1, "id": "x",
                           "files": [{"name": "../a.bib", "sha256": "0" * 64}]}, "https://e/")
    with pytest.raises(up.UpdateError):
        up.parse_manifest({"format": "other"}, "https://e/")
    with pytest.raises(up.UpdateError, match="non-HTTPS"):
        up.fetch_manifest("http://example.org/manifest.json")
