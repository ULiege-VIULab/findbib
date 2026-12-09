"""The published version of an arXiv preprint, among the local entries (published.py)."""
import os

import pytest

from findbib import published
from findbib.search import Library

LIB = """@inproceedings{Liu2021Swin-iccv,
\ttitle = {Swin Transformer: Hierarchical Vision Transformer Using Shifted Windows},
\tauthor = {Liu, Ze and Lin, Yutong and Cao, Yue and Hu, Han and Wei, Yixuan and Zhang, Zheng and Lin, Stephen and Guo, Baining},
\tbooktitle = {ICCV},
\tyear = {2021},
\tdoi = {10.1109/iccv48922.2021.00986}
}
@inproceedings{Other2021Swin-iccv,
\ttitle = {Swin Transformer: Hierarchical Vision Transformer Using Shifted Windows},
\tauthor = {Nobody, Jane},
\tbooktitle = {ICCV},
\tyear = {2021}
}
"""
MINE = """@article{Liu2021Swin-arxiv,
\ttitle = {Swin Transformer: Hierarchical Vision Transformer using Shifted Windows},
\tauthor = {Liu, Ze and Lin, Yutong and Cao, Yue and Hu, Han and Wei, Yixuan and Zhang, Zheng and Lin, Stephen and Guo, Baining},
\tjournal = e-arxiv,
\tyear = {2021},
\teprint = {2103.14030},
\teprinttype = {arXiv},
\tdoi = {10.48550/arXiv.2103.14030}
}
"""
AUTHORS = ["Ze Liu", "Yutong Lin", "Yue Cao", "Han Hu", "Yixuan Wei", "Zheng Zhang",
           "Stephen Lin", "Baining Guo"]


@pytest.fixture
def lib(tmp_path):
    d = tmp_path / "data"
    (d / "findbib-lib" / "proceedings" / "iccv" / "iccv2021").mkdir(parents=True)
    (d / "findbib-lib" / "proceedings" / "iccv" / "iccv2021" / "iccv2021.bib").write_text(LIB)
    (d / "mine.bib").write_text(MINE)
    library = Library(str(d), index_file=str(tmp_path / "idx.sqlite"))
    library.refresh(force=True)
    return library


def test_arxiv_id():
    for text in ("2103.14030", "arXiv:2103.14030v2", "https://arxiv.org/abs/2103.14030v1",
                 "10.48550/arXiv.2103.14030", "https://arxiv.org/pdf/2103.14030"):
        assert published.arxiv_id(text) == "2103.14030", text
    assert published.arxiv_id("10.1109/iccv48922.2021.00986") is None


def test_title_match_ignores_case_and_year(lib):
    p = published.find_published(lib, "Swin transformer: hierarchical vision transformer using "
                                      "shifted windows", AUTHORS)
    assert p.key == "Liu2021Swin-iccv"          # not the namesake by another author


def test_doi_recorded_by_arxiv(lib):
    p = published.find_published(lib, "A completely different title", ["Someone Else"],
                                 doi="10.1109/iccv48922.2021.00986")
    assert p.key == "Liu2021Swin-iccv"


def test_near_title_needs_most_authors(lib):
    near = "Swin Transformer: Hierarchical Vision Transformers Using Shifted Windows"
    assert published.find_published(lib, near, AUTHORS).key == "Liu2021Swin-iccv"
    assert published.find_published(lib, near, AUTHORS[:1] + ["A B", "C D"]) is None
    assert published.find_published(lib, "Swin: a different paper", AUTHORS) is None


def test_arxiv_entry_is_never_the_published_one(lib):
    assert published.is_arxiv_entry(lib.get("Liu2021Swin-arxiv"))
    assert not published.is_arxiv_entry(lib.get("Liu2021Swin-iccv"))


def test_lookup_of_an_outdated_entry_of_mine(lib):
    from findbib.lookup import lookup
    r = lookup(lib, "Liu2021Swin-arxiv", online=False)
    assert r.key == "Liu2021Swin-iccv"
    assert r.notes == ["Liu2021Swin-arxiv (mine.bib) is outdated: published as Liu2021Swin-iccv"]
    assert "eprint" not in r.bibtex


def test_lookup_of_an_arxiv_id_matches_locally(tmp_path, monkeypatch):
    from findbib.lookup import lookup
    d = tmp_path / "data"
    (d / "findbib-lib" / "proceedings" / "iccv" / "iccv2021").mkdir(parents=True)
    (d / "findbib-lib" / "proceedings" / "iccv" / "iccv2021" / "iccv2021.bib").write_text(LIB)
    library = Library(str(d), index_file=str(tmp_path / "idx.sqlite"))
    library.refresh(force=True)
    monkeypatch.setattr(published, "fetch_arxiv", lambda aid: published.ArxivPaper(
        aid, "Swin Transformer: Hierarchical Vision Transformer using Shifted Windows", AUTHORS))
    from findbib import doi
    monkeypatch.setattr(doi, "fetch", lambda *a: pytest.fail("the arXiv entry is not needed"))
    r = lookup(library, "https://arxiv.org/abs/2103.14030v2")
    assert r.key == "Liu2021Swin-iccv" and r.notes == ["arXiv:2103.14030 was published as Liu2021Swin-iccv"]


def test_findbib_doi_prefers_the_published_doi(monkeypatch, capsys):
    from findbib.doi import cli as doi_cli
    from findbib.doi import resolve
    monkeypatch.setattr(published, "fetch_arxiv", lambda aid: published.ArxivPaper(
        aid, "T", ["A B"], "10.1109/iccv48922.2021.00986"))
    monkeypatch.setattr(resolve, "resolve_input", lambda ident: "@inproceedings{K, doi = {%s}}" % ident)

    class Args:
        doi = ["2103.14030"]
    assert doi_cli.run(Args) == 0
    out = capsys.readouterr()
    assert "10.1109/iccv48922.2021.00986" in out.out
    assert "arXiv:2103.14030 was published: 10.1109/iccv48922.2021.00986" in out.err


def test_without_eprint():
    text = MINE.replace("\tdoi = {10.48550/arXiv.2103.14030}\n", "")
    out = published.without_eprint(text)
    assert "eprint" not in out and out.rstrip().endswith("}") and ",\n}" not in out


def test_withdrawn():
    assert published.is_withdrawn("This paper has been withdrawn by the author due to an error")
    assert published.is_withdrawn("Withdrawn: duplicate of 2101.00001")
    assert not published.is_withdrawn("We study withdrawn customers in retail data")
    p = published.ArxivPaper("1", "T", [], "", True)
    assert published.withdrawn_note(p) == ["arXiv:1 was withdrawn by its authors"]
