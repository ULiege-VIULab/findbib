"""Search databases of the library (searchdb.py): byte for byte, fields searched, ranking."""
import sqlite3

import pytest

from findbib import searchdb

BIB = """% comment kept as it is
@STRING{c-ieee-cvpr = "IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)"}

@inproceedings{Kirillov2023Segment-iccv,
\ttitle = {Segment Anything},
\tauthor = {Kirillov, Alexander and Mintun, Eric},
\tbooktitle = c-ieee-iccv,
\tyear = {2023},
\taddress = {Paris, France},
\tkeywords = {SAM},
\tdoi = {10.1109/iccv51070.2023.00371}
}

@inproceedings{Muller2021Deep-cvpr,
\ttitle = {Deep Residual Networks},
\tauthor = {M{\\"u}ller, Anna},
\tbooktitle = c-ieee-cvpr,
\tyear = {2021}
}
"""


@pytest.fixture
def db(tmp_path):
    bib = tmp_path / "a.bib"
    bib.write_bytes(BIB.encode("utf-8"))
    out = tmp_path / "v.sqlite"
    report = searchdb.build(str(out), [("proceedings/v/a.bib", str(bib))], {"venue": "v"})
    assert report == {"files": 1, "entries": 2, "bytes": len(BIB.encode("utf-8"))}
    return str(out)


def test_byte_for_byte(db):
    assert searchdb.rebuild_file(db, "proceedings/v/a.bib") == BIB.encode("utf-8")


def test_fields_searched(db):
    dbs = searchdb.SearchDBs([db])
    key = lambda q: [h["key"] for h in dbs.search(q)]
    assert key("kirillov segment") == ["Kirillov2023Segment-iccv"]
    assert key("muller") == ['Muller2021Deep-cvpr']          # accents and LaTeX ignored
    assert key("cvpr 2021") == ['Muller2021Deep-cvpr']        # the name of the string
    assert key("pattern recognition") == []                           # never its expansion
    assert key("paris") == []                                         # nor the address
    assert key("SAM") == ["Kirillov2023Segment-iccv"]                 # keywords
    assert key("a") == []                                             # one letter: nothing
    assert key("10.1109/ICCV51070.2023.00371") == ["Kirillov2023Segment-iccv"]          # DOI
    assert key("https://doi.org/10.1109/iccv51070.2023.00371") == ["Kirillov2023Segment-iccv"]
    assert key("10.1109/iccv51070.2023") == ["Kirillov2023Segment-iccv"]               # being typed


def test_ranking_and_get(db):
    dbs = searchdb.SearchDBs([db])
    hits = dbs.search("Kirillov2023Segment-iccv")
    assert hits[0]["key"] == "Kirillov2023Segment-iccv" and hits[0]["score"] >= 1000
    hit, raw = dbs.get("kirillov2023segment-iccv")
    assert raw.startswith("@inproceedings{Kirillov2023Segment-iccv,") and raw.endswith("}")
    assert hit["venue"] == "" or "Computer Vision" in hit["venue"]    # shown, not searched
    assert dbs.find_doi("10.1109/ICCV51070.2023.00371")[0]["key"] == "Kirillov2023Segment-iccv"


def test_not_a_search_database(tmp_path):
    p = tmp_path / "other.sqlite"
    sqlite3.connect(str(p)).execute("CREATE TABLE meta (key, value)").connection.commit()
    assert len(searchdb.SearchDBs([str(p)])) == 0


def _data_dir(tmp_path):
    lib = tmp_path / "findbib-lib" / "proceedings" / "v"
    (lib / "v2023").mkdir(parents=True)
    bib = lib / "v2023" / "v2023.bib"
    bib.write_bytes(BIB.encode("utf-8"))
    searchdb.build(str(lib / "v.sqlite"), [("proceedings/v/v2023/v2023.bib", str(bib))])
    (tmp_path / "mine.bib").write_text("@article{Mine2020A,\n  title = {Segment Anything Mine},\n"
                                       "  author = {Kirillov, Al},\n  year = {2020}\n}\n")
    return tmp_path, bib


def test_server_searches_the_database(tmp_path):
    from findbib.search import Library
    d, _bib = _data_dir(tmp_path)
    lib = Library(str(d), index_file=str(d / ".idx"), search_dbs=True)
    lib.refresh(force=True)
    assert [e.key for e in lib.entries] == ["Mine2020A"]               # the library stays on disk
    assert [e.key for e in lib.search("kirillov segment")] == ["Kirillov2023Segment-iccv", "Mine2020A"]
    e = lib.get("Kirillov2023Segment-iccv")
    assert e.origin == "library" and lib.render(e, "raw").startswith("@inproceedings{Kirillov2023Segment-iccv,")
    cli = Library(str(d), index_file=str(d / ".idx2"))                 # the command line: the .bib files
    cli.refresh(force=True)
    assert [x.key for x in cli.search("kirillov segment")][0] == "Kirillov2023Segment-iccv"


def test_stale_database_is_ignored(tmp_path):
    from findbib.search import Library
    d, bib = _data_dir(tmp_path)
    bib.write_bytes(BIB.replace("Segment Anything", "Segment Everything").encode("utf-8"))
    lib = Library(str(d), index_file=str(d / ".idx"), search_dbs=True)
    lib.refresh(force=True)
    assert lib.sdb is None and len(lib.entries) == 3                  # read from the .bib file
    assert lib.search("segment everything")[0].key == "Kirillov2023Segment-iccv"


def test_lookup_of_words_in_the_database(tmp_path):
    """findbib get WORDS (and the Enter key of the page): the first hit, from a search
    database, is completed before it is shown (it once failed: fields None)."""
    from findbib.lookup import lookup
    from findbib.search import Library
    d, _bib = _data_dir(tmp_path)
    lib = Library(str(d), index_file=str(d / ".idx"), search_dbs=True)
    lib.refresh(force=True)
    r = lookup(lib, "muller residual", save=False, online=False)
    assert r.key == "Muller2021Deep-cvpr" and r.bibtex.startswith("@inproceedings{Muller2021Deep-cvpr,")
