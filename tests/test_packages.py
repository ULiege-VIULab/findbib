"""findbib lib: packages of the findbib library (packages.py), against a library in a
temporary folder read through file:// URLs."""
import hashlib
import json
import os

import pytest

from findbib import packages as pk
from findbib.update import UpdateError

ENTRY = "@inproceedings{%s,\n\ttitle = {%s},\n\tauthor = {Doe, Jane},\n\tyear = {%d},\n\tdoi = {%s}\n}\n"


def _file(lib, rel, text):
    path = os.path.join(lib, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    data = text.encode("utf-8")
    return {"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def make_library(lib, venues, packages, default=("cvpr",)):
    """venues: {id: {year: [(key, title, doi)]}}; packages: {id: [venue ids]}."""
    out = []
    for vid, years in venues.items():
        eds = []
        for year, entries in sorted(years.items()):
            rel = f"proceedings/{vid}/{vid}{year}/{vid}{year}.bib"
            text = "".join(ENTRY % (k, t, year, d) for k, t, d in entries)
            eds.append({"id": f"{vid}{year}", "year": year, "entries": len(entries),
                        **_file(lib, rel, text)})
        out.append({"id": vid, "kind": "proceedings", "path": f"proceedings/{vid}",
                    "title": vid.upper(), "acronym": vid.upper(), "editions": eds})
    cat = {"format": "findbib-library", "version": 1, "generated": "2026-12-04T00:00:00Z",
           "strings": [_file(lib, "strings.bib", '@string{c-x = "X"}\n')],
           "packages": [{"id": p, "name": p.upper(), "scholar": "eng_" + p, "venues": v}
                        for p, v in packages.items()],
           "default": {"packages": [], "venues": list(default)}, "venues": out}
    with open(os.path.join(lib, "MANIFEST.json"), "w") as f:
        json.dump(cat, f)
    return "file://" + os.path.join(lib, "MANIFEST.json")


VENUES = {"cvpr": {2024: [("A2024-cvpr", "Alpha", "10.1/a")], 2025: [("B2025-cvpr", "Beta", "10.1/b")]},
          "tpami": {2025: [("C2025-tpami", "Gamma", "10.1/c")]},
          "icml": {2025: [("D2025-icml", "Delta", "10.1/d")]}}
PACKAGES = {"cv": ["cvpr", "tpami"], "ai": ["icml", "tpami"]}


@pytest.fixture
def setup(tmp_path):
    lib = str(tmp_path / "server")
    data = str(tmp_path / "data")
    os.makedirs(data)
    return lib, data, make_library(lib, VENUES, PACKAGES)


def installed(data):
    return sorted(pk.load_state(data).get("files", {}))


def test_default_is_cvpr(setup):
    lib, data, url = setup
    r = pk.update(data, url)
    assert r.choice == {"packages": [], "venues": ["cvpr"]}
    assert installed(data) == ["proceedings/cvpr/cvpr2024/cvpr2024.bib",
                               "proceedings/cvpr/cvpr2025/cvpr2025.bib", "strings.bib"]
    assert os.path.exists(os.path.join(data, "findbib-lib", "proceedings/cvpr/cvpr2025/cvpr2025.bib"))
    assert pk.update(data, url).downloaded == []          # nothing changed


def test_packages_share_venues_and_remove_is_immediate(setup, monkeypatch):
    lib, data, url = setup
    pk.add(data, url, ["cv", "AI"])
    assert "proceedings/tpami/tpami2025/tpami2025.bib" in installed(data)
    assert pk.load_state(data)["choice"] == {"packages": ["cv", "ai"], "venues": ["cvpr"]}

    def offline(*a, **k):
        raise AssertionError("remove must not go online")
    monkeypatch.setattr(pk, "_open", offline)
    r = pk.remove(data, ["cv"])
    assert r.removed == []                     # cvpr chosen alone, tpami in ai
    r = pk.remove(data, ["ai"])
    assert r.removed == ["proceedings/icml/icml2025/icml2025.bib",
                         "proceedings/tpami/tpami2025/tpami2025.bib"]
    assert not os.path.exists(os.path.join(data, "findbib-lib", "proceedings", "tpami"))
    with pytest.raises(UpdateError, match="not chosen"):
        pk.remove(data, ["icml"])


def test_venue_of_a_package_cannot_be_removed_alone(setup):
    lib, data, url = setup
    pk.add(data, url, ["ai"])
    with pytest.raises(UpdateError, match="comes with a package"):
        pk.remove(data, ["icml"])


def test_unknown_name(setup):
    lib, data, url = setup
    with pytest.raises(UpdateError, match="not a package or venue"):
        pk.add(data, url, ["nope"])


def test_update_follows_the_server(setup):
    lib, data, url = setup
    pk.add(data, url, ["cv"])
    venues = dict(VENUES)
    venues["cvpr"] = {2025: [("B2025-cvpr", "Beta, corrected", "10.1/b")],      # changed
                      2026: [("E2026-cvpr", "Epsilon", "10.1/e")]}              # new; 2024 gone
    make_library(lib, venues, PACKAGES)
    status = pk.update(data, url, check_only=True)
    assert status.downloaded == ["proceedings/cvpr/cvpr2025/cvpr2025.bib",
                                 "proceedings/cvpr/cvpr2026/cvpr2026.bib"]
    assert status.removed == ["proceedings/cvpr/cvpr2024/cvpr2024.bib"]
    assert "proceedings/cvpr/cvpr2024/cvpr2024.bib" in installed(data)         # status changes nothing
    r = pk.update(data, url)
    assert sorted(r.downloaded) == status.downloaded and r.removed == status.removed
    with open(os.path.join(data, "findbib-lib", "proceedings/cvpr/cvpr2025/cvpr2025.bib")) as f:
        assert "corrected" in f.read()


def test_corrupted_download_keeps_the_old_file(setup):
    lib, data, url = setup
    pk.update(data, url)
    cat = json.load(open(os.path.join(lib, "MANIFEST.json")))
    path = os.path.join(lib, "proceedings/cvpr/cvpr2025/cvpr2025.bib")
    cat["venues"][0]["editions"][1]["sha256"] = "0" * 64                         # does not match
    json.dump(cat, open(os.path.join(lib, "MANIFEST.json"), "w"))
    r = pk.update(data, url)
    assert r.errors and "SHA-256" in r.errors[0]
    assert "proceedings/cvpr/cvpr2025/cvpr2025.bib" in installed(data)
    assert not [n for n in os.listdir(os.path.join(data, "findbib-lib", "proceedings/cvpr/cvpr2025"))
                if n.startswith(".part")]
    assert os.path.exists(path)


def test_listing(setup):
    lib, data, url = setup
    cat = pk.fetch_catalog(url)
    d = pk.listing(data, cat)
    assert d["default"] is True
    pk.add(data, url, ["ai"])
    d = pk.listing(data, pk.fetch_catalog(url))
    ai = next(p for p in d["packages"] if p["id"] == "ai")
    assert ai["chosen"] and ai["installed"] == 2
    tpami = next(v for v in d["venues"] if v["id"] == "tpami")
    assert tpami["packages"] == ["cv", "ai"] and not tpami["chosen"] and tpami["installed"] == 1


def test_bad_paths_are_refused(setup):
    lib, data, url = setup
    cat = json.load(open(os.path.join(lib, "MANIFEST.json")))
    cat["venues"][0]["editions"][0]["path"] = "../../evil.bib"
    with pytest.raises(UpdateError, match="invalid file"):
        pk.check_catalog(cat)


def test_search_puts_the_users_entries_first(setup):
    from findbib.search import Library
    lib, data, url = setup
    pk.add(data, url, ["cv"])
    with open(os.path.join(data, "mine.bib"), "w") as f:     # same DOI as A2024-cvpr, own key
        f.write(ENTRY % ("me2024alpha", "Alpha", 2024, "10.1/a"))
    library = Library(data, index_file=os.path.join(data, ".idx.sqlite"))
    library.refresh(force=True)
    hits = library.search("alpha")
    assert [e.key for e in hits] == ["me2024alpha"]
    assert hits[0].summary()["origin"] == "mine" and hits[0].summary()["also"].startswith("findbib-lib/")
    assert [e.key for e in library.search("beta")] == ["B2025-cvpr"]
    assert library.search("beta")[0].origin == "library"
    assert library.search("beta", scope="mine") == []
    assert [e.key for e in library.search("alpha", scope="library")] == []    # hidden: the user has it
    s = library.stats()
    assert s["files"] == ["mine.bib"] and s["library_entries"] == 2 and not s["duplicates"]
