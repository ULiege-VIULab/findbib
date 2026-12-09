import os
import time

from findbib.search import Library, norm


def test_norm_removes_accents_and_punctuation():
    assert norm("Deliège, A.") == " deliege a "


def test_search_ranks_and_requires_all_words(library):
    assert [e.key for e in library.search("droogenbroeck vibe 2011")] == ["Barnich2011ViBe"]
    assert library.search("vibe soccer") == []
    # venue macro expanded to its long name is searchable
    assert [e.key for e in library.search("transactions image")] == ["Barnich2011ViBe"]
    # accents: Deli{\`e}ge is found with or without the accent
    assert [e.key for e in library.search("deliege")] == ["Cioppa2020AContext"]
    assert [e.key for e in library.search("deliège")] == ["Cioppa2020AContext"]


def test_render_modes(library):
    e = library.get("barnich2011vibe")
    assert "journal = ieee-tip," in library.render(e, "raw")
    assert "journal = {IEEE Transactions on Image Processing}," in library.render(e, "long")
    assert "journal = {IEEE Trans. Image Process.}," in library.render(e, "short")
    # month macros are defined in the packaged strings.bib
    assert "month = {June}," in library.render(e, "long")
    # macro from the packaged legacy.bib (ieee-c-icvprx) is expanded
    c = library.render(library.get("Cioppa2020AContext"), "long")
    assert "booktitle = {IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)}" in c


def test_unknown_macro_is_kept_bare(library_dir, tmp_path):
    (library_dir / "x.bib").write_text("@misc{X2020, howpublished = nosuchmacro # { 2020}}\n")
    lib = Library(str(library_dir), index_file=str(tmp_path / "i3.sqlite"))
    lib.refresh(force=True)
    assert "howpublished = nosuchmacro # { 2020}" in lib.render(lib.get("X2020"), "long")


def test_identifier_lookup(library):
    assert library.find_identifier(doi="10.1109/tip.2010.2101613").key == "Barnich2011ViBe"


def test_incremental_reindex(library, library_dir):
    (library_dir / "more.bib").write_text("@misc{New2024Thing, title = {A new thing}, year = {2024}}\n")
    assert library.refresh(force=True)
    assert library.get("New2024Thing") is not None
    os.remove(library_dir / "more.bib")
    library.refresh(force=True)
    assert library.get("New2024Thing") is None


def test_broken_entry_does_not_hide_the_others(library_dir, tmp_path):
    (library_dir / "broken.bib").write_text(
        "@article{Good2020A, title = {Good one}, year = {2020}}\n"
        "@article{Bad2020, title = {unbalanced, year = 2020}\n"
        "@article{Good2021B, title = {Good two}, year = {2021}}\n")
    lib = Library(str(library_dir), index_file=str(tmp_path / "i2.sqlite"))
    lib.refresh(force=True)
    assert lib.get("Good2020A") and lib.get("Good2021B")
    assert "broken.bib" in lib.errors


def test_search_speed_is_reasonable(library):
    t = time.perf_counter()
    for _ in range(100):
        library.search("van droogenbroeck 2011")
    assert time.perf_counter() - t < 1.0


def test_unknown_doi_gives_no_suggestion(library):
    # pieces of this DOI (10, 1109, 2020...) occur in the sample, but it is not there
    assert library.search("10.1109/CVPR42600.2020.01314") == []
    assert library.search("https://doi.org/10.1109/CVPR42600.2020.01314") == []
    assert library.search("arXiv:2505.19175") == []
    assert library.search("https://example.org/paper") == []


def test_known_doi_and_doi_prefix(library):
    assert [e.key for e in library.search("https://doi.org/10.1109/TIP.2010.2101613")] == ["Barnich2011ViBe"]
    assert [e.key for e in library.search("10.1109/tip.2010.21")] == ["Barnich2011ViBe"]


CROSSREF_BIB = """@inproceedings{Fang2025Parameterized-cvpr,
\ttitle = {Parameterized Blur Kernel Prior Learning},
\tauthor = {Fang, Zhenxuan},
\tpages = {23006-23015},
\tyear = {2025},
\tdoi = {10.1109/cvpr52734.2025.02142},
\tcrossref = {cvpr2025-proceedings}
}

@proceedings{cvpr2025-proceedings,
\ttitle = c-ieee-cvpr,
\tbooktitle = c-ieee-cvpr,
\tmonth = Jun,
\tyear = {2025},
\tpublisher = p-ieee-short,
\taddress = city-nashville,
\tdoi = {10.1109/cvpr52734.2025}
}
"""


def test_crossref_is_resolved_in_the_same_file(library_dir, tmp_path):
    (library_dir / "cvpr2025.bib").write_text(CROSSREF_BIB)
    lib = Library(str(library_dir), index_file=str(tmp_path / "i4.sqlite"))
    lib.refresh(force=True)
    e = lib.get("Fang2025Parameterized-cvpr")
    raw = lib.render(e, "raw")
    assert "crossref" not in raw
    assert raw.splitlines()[1] == "\ttitle = {Parameterized Blur Kernel Prior Learning},"
    for line in ("booktitle = c-ieee-cvpr,", "month = Jun,", "publisher = p-ieee-short,",
                 "address = city-nashville,", "doi = {10.1109/cvpr52734.2025.02142}"):
        assert line in raw
    assert raw.count("title = ") == 2                  # title and booktitle, not the parent's title
    assert "Computer Vision and Pattern Recognition" in lib.render(e, "long")
    # the venue is searchable through the inherited booktitle
    assert e in lib.search("fang pattern recognition")
    assert lib.find_identifier(doi="10.1109/cvpr52734.2025.02142") is e


def test_crossref_to_another_file_is_left_alone(library_dir, tmp_path):
    (library_dir / "x.bib").write_text("@inproceedings{X2020, title = {T}, crossref = {nowhere}}\n")
    lib = Library(str(library_dir), index_file=str(tmp_path / "i5.sqlite"))
    lib.refresh(force=True)
    assert "crossref = {nowhere}" in lib.render(lib.get("X2020"), "raw")


def test_old_cache_is_rebuilt(library_dir, tmp_path):
    from findbib import index as idx
    (library_dir / "cvpr2025.bib").write_text(CROSSREF_BIB)
    cache = str(tmp_path / "i6.sqlite")
    idx.update_index(str(library_dir), cache)
    con = idx.connect(cache)
    con.execute("DELETE FROM meta WHERE key = 'rows'")
    con.execute("UPDATE entry SET bibtex = 'stale'")
    con.commit()
    con.close()
    lib = Library(str(library_dir), index_file=cache)
    lib.refresh(force=True)
    assert "crossref" not in lib.render(lib.get("Fang2025Parameterized-cvpr"), "raw")


def test_keywords_are_searched_last(tmp_path):
    """A model whose paper does not give its name in the title: found by its keywords,
    after the entries that have the word anywhere else."""
    from findbib.search import Library
    d = tmp_path / "data"
    d.mkdir()
    (d / "models.bib").write_text("""@article{Caron2021Emerging-iccv,
\ttitle = {Emerging Properties in Self-Supervised Vision Transformers},
\tauthor = {Caron, Mathilde},
\tyear = {2021},
\tkeywords = {DINO}
}
@article{Zhang2023Dino-iclr,
\ttitle = {DINO: DETR with Improved DeNoising Anchor Boxes},
\tauthor = {Zhang, Hao},
\tyear = {2023}
}
@article{Other2020Dinosaur,
\ttitle = {Dinosaurs},
\tauthor = {Other, A.},
\tyear = {2020}
}
""")
    lib = Library(str(d), index_file=str(tmp_path / "idx.sqlite"))
    lib.refresh(force=True)
    keys = [e.key for e in lib.search("dino")]
    assert keys[0] == "Zhang2023Dino-iclr"
    assert keys[-1] == "Caron2021Emerging-iccv"
    assert [e.key for e in lib.search("dino emerging")] == ["Caron2021Emerging-iccv"]
