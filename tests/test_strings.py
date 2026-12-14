"""The strings of strings.bib, and their use by the DOI pipeline."""
import ast
import re
from importlib import resources
from pathlib import Path

import pytest

import findbib
from findbib.bibparse import parse
from findbib.doi import settings
from findbib.doi.keys import append_venue_to_key, sanitize_key, venue_acronym
from findbib.doi.matching import (abbreviate_booktitle, abbreviate_field, abbreviate_journal,
                                  use_exact_string)
from findbib.doi.publishers import springer
from findbib.doi.strings import FIELD_TYPES, load_strings, string_type
from findbib.search import Library, is_macro_file

NAME = re.compile(r"(?:j|c|w|b|s|p|e|city)(?:-[a-z]+)+$")


@pytest.fixture(autouse=True)
def packaged(monkeypatch):
    monkeypatch.setattr(settings, "strings_path", None)
    monkeypatch.delenv("BIBLIOGRAPHYDIR", raising=False)


def packaged_strings(name):
    text = (resources.files("findbib") / "data" / name).read_text(encoding="utf-8")
    return {b[2]["name"].lower(): b[2]["parts"] for b in parse(text) if b[0] == "string"}


def test_every_string_written_by_the_code_exists():
    known, seen = load_strings(), set()
    for path in (Path(findbib.__file__).parent / "doi").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and NAME.match(node.value):
                seen.add(node.value)
    seen |= springer._SPRINGER_SERIES
    assert len(seen) > 60
    assert not {s for s in seen if s not in known}


def test_names_follow_the_pattern():
    for name in load_strings():
        if string_type(name) in {t for types in FIELD_TYPES.values() for t in types}:
            assert NAME.match(name), name


def test_packaged_files_are_consistent():
    strings, legacy = packaged_strings("strings.bib"), packaged_strings("legacy.bib")
    assert set(strings) == set(packaged_strings("strings-short.bib"))
    assert set(legacy) == set(packaged_strings("legacy-short.bib"))
    assert not set(strings) & set(legacy)
    assert {"ieee-c-icvprx", "lncs", "arxiv", "ieee-tip"} <= set(legacy)


@pytest.mark.parametrize("venue, acronym", [
    ("c-ieee-cvpr", "cvpr"), ("w-ieee-cvprw-past", "cvprw"), ("j-ieee-tip", "tip"),
    ("e-arxiv", "arxiv"), ("c-nips", "nips"), ("s-springer-lncs", "lncs"),
    ("IEEE International Symposium on Computer-Based Medical Systems (CBMS)", "cbms"),
    ("2026 Conference on Games (CoG 2026)", "cog"),
    ("Engineering Research Express", "ere"), ("Sensors (Basel, Switzerland)", "sensors"),
    ("Proceedings of the 39th Test Conference", "tc"), ("{\\'E}tudes", "etudes"),
    ("c-ieee-nosuchname", "cn"), ("", ""), ("12", ""),
    ("Techniques and Instrumentation for Detection of Exoplanets XI", "tide"),
    ("XIII International Conference on Structural Dynamics", "icsd"),
    ("Medical Image Computing - MICCAI 2008", "miccai"),
    ("ITM Web of Conferences", "itm"),
])
def test_venue_acronym(venue, acronym):
    assert venue_acronym(venue) == acronym


def test_suffix_is_not_repeated():
    entry = {"ID": "Doe2026Title-arxiv", "journal": "e-arxiv"}
    append_venue_to_key(entry)
    assert entry["ID"] == "Doe2026Title-arxiv"


@pytest.mark.parametrize("raw, key", [
    ("\u00a0Surinx2024ForA", "Surinx2024ForA"), ("Rahhal2022Sp\\'ecificit\\'e", "Rahhal2022Specificite"),
    ("Deli{\\`e}ge2021Soccer", "Deliege2021Soccer"), ("M{\\\"u}ller2020A", "Muller2020A"),
    ("Doe2023#749Optimizing", "Doe2023749Optimizing"),
    ("O'Neill2021Evolutionary", "ONeill2021Evolutionary"),
    ("R.2018Divide", "R2018Divide"), ("Zhang2019AETVs.", "Zhang2019AETVs"),
    ("Gao20192.5D", "Gao201925D"),
])
def test_key_has_no_space_accent_or_backslash(raw, key):
    assert sanitize_key(raw) == key


def test_key_ignores_a_venue_to_check_by_hand():
    entry = {"ID": "Doe2026Title", "booktitle": "CHECK THIS BY HAND", "series": "s-iop-jpcs"}
    append_venue_to_key(entry)
    assert entry["ID"] == "Doe2026Title-jpcs"


def test_a_string_is_used_only_in_its_field():
    table = {"j-x": "Computer Vision", "s-x": "Computer Vision Series", "c-x": "Vision Conference",
             "city-x": "Paris, France", "p-x": "Paris, France"}
    entry = {"journal": "Vision Conference", "booktitle": "Computer Vision", "publisher": "Computer Vision",
             "address": "Paris, France"}
    abbreviate_journal(entry, table)
    abbreviate_booktitle(entry, table)
    abbreviate_field(entry, "publisher", table, threshold=0.9)
    abbreviate_field(entry, "address", table, threshold=0.8)
    assert entry == {"journal": "Vision Conference", "booktitle": "Computer Vision",
                     "publisher": "Computer Vision", "address": "city-x"}


def test_a_name_set_by_a_handler_is_kept():
    table = load_strings()
    entry = {"journal": "e-arxiv", "booktitle": "c-springer-eccv", "address": "city-seattle"}
    before = dict(entry)
    abbreviate_journal(entry, table)
    abbreviate_booktitle(entry, table)
    abbreviate_field(entry, "address", table, threshold=0.8)
    assert entry == before


def test_exact_string():
    entry = {"address": "Vienna, Austria", "publisher": "Nobody"}
    for field in entry:
        use_exact_string(entry, field, load_strings())
    assert entry == {"address": "city-vienna", "publisher": "Nobody"}


def test_sustainable_is_not_a_springer_series():
    # doi2bib looked for "ust" (Unmanned System Technologies) in the journal name
    assert not springer._is_springer_series({"journal": "Journal of Sustainable Metallurgy"})
    assert springer._is_springer_series({"journal": "s-springer-ust"})


@pytest.mark.parametrize("name, macro", [
    ("strings.bib", True), ("strings-short.bib", True), ("legacy.bib", True),
    ("sub/legacy-short.bib", True), ("abbreviation.bib", False), ("abbreviation-short.bib", False),
    ("strings-papers.bib", False), ("legacy-papers.bib", False), ("all.bib", False),
])
def test_macro_files(name, macro):
    assert is_macro_file(name) is macro


def test_strings_wins_over_legacy_and_abbreviation_is_ignored(tmp_path):
    d = tmp_path / "lib"
    (d / "a").mkdir(parents=True)
    (d / "a" / "strings.bib").write_text('@string{j-x = "new"}\n')
    (d / "z-legacy").mkdir()
    (d / "z-legacy" / "legacy.bib").write_text('@string{j-x = "legacy"}\n')
    (d / "abbreviation.bib").write_text('@string{j-x = "old"} @string{j-y = "old"}\n'
                                        '@article{Old, title = "T", journal = j-y}\n')
    (d / "abbreviation-short.bib").write_text('@string{j-z = "old"}\n')
    lib = Library(str(d), index_file=str(tmp_path / "i.sqlite"))
    lib.refresh(force=True)
    assert lib.macros.long["j-x"] == "new"
    assert "j-y" not in lib.macros.long and "j-z" not in lib.macros.short
    assert lib.get("Old") is None and not any("abbreviation" in f for f in lib.files)
    # names of both packaged files
    assert lib.macros.long["ieee-c-icvprx"] == lib.macros.long["c-ieee-cvpr"]
    assert lib.macros.short["c-ieee-cvpr"].startswith("IEEE/CVF Conf.")


def test_strings_of_the_data_folder_are_used(tmp_path):
    from findbib.server import strings_in
    assert strings_in(str(tmp_path)) is None
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "strings.bib").write_text('@string{j-x = "X"}\n')
    (tmp_path / "abbreviation.bib").write_text('@string{x = "X"}\n')
    settings.strings_path = strings_in(str(tmp_path))
    assert load_strings() == {"j-x": "X"}


def test_booktitle_cleaned_before_matching():
    from findbib.doi.matching import abbreviate_booktitle, clean_booktitle
    assert clean_booktitle("Proceedings of the 34th ACM International Conference on Multimedia "
                           "(MM '26)") == "ACM International Conference on Multimedia (MM)"
    table = {"c-ieee-cvpr": "IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)",
             "j-ieee-tip": "IEEE Transactions on Image Processing",
             "c-acm-mm": "ACM International Conference on Multimedia (MM)"}
    for title, name in [
            ("Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition",
             "c-ieee-cvpr"),
            ("Proceedings of the 34th ACM International Conference on Multimedia", "c-acm-mm"),
            ("Proceedings of the 2nd Workshop on Something Else",
             "Proceedings of the 2nd Workshop on Something Else")]:
        entry = {"booktitle": title, "year": "2026"}
        abbreviate_booktitle(entry, table)
        assert entry["booktitle"] == name


def test_booktitle_without_international_or_volume():
    from findbib.doi.matching import abbreviate_booktitle
    table = {"c-acm-kdd": "ACM SIGKDD International Conference on Knowledge Discovery and "
                          "Data Mining (KDD)",
             "c-x": "International Conference on Something",
             "c-y": "Conference on Something"}
    for title, name in [
            ("Proceedings of the 29th ACM SIGKDD Conference on Knowledge Discovery and Data Mining",
             "c-acm-kdd"),
            ("Proceedings of the 31st ACM SIGKDD Conference on Knowledge Discovery and Data "
             "Mining V.1", "c-acm-kdd"),
            ("Conference on Something", "c-y"),                     # the exact name first
            ("International Conference on Something", "c-x")]:
        entry = {"booktitle": title, "year": "2025"}
        abbreviate_booktitle(entry, table)
        assert entry["booktitle"] == name


def test_no_ltwa_shipped_or_used():
    from importlib import resources
    from pathlib import Path
    import findbib
    names = [p.name for p in resources.files("findbib").joinpath("data").iterdir()]
    assert not [n for n in names if "ltwa" in n.lower() or n.startswith("abbrev.")]
    for p in Path(findbib.__file__).parent.rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        assert "issn.org" not in text and "ltwa" not in text.lower(), p


def test_a_different_acronym_is_another_venue():
    # leave-one-out of strings.bib and Crossref titles of IEEE proceedings (2026-12-14):
    # a fuzzy match used to give another conference with a different acronym
    table = load_strings()
    cases = {
        "2019 IEEE International Conference on Communications (ICC)": None,               # was c-ieee-ict
        "2026 IEEE International Conference on Communications Workshops (ICC Workshops)": None,  # was w-ieee-iccvw-past
        "2023 26th International Conference on Electrical Machines and Systems (ICEMS)": None,   # was c-ieee-icem
        "2018 IEEE 4th International Conference on Computer and Communications (ICCC)": "c-ieee-iccc",  # was c-ieee-infocom
        "2025 IEEE/CVF International Conference on Computer Vision Workshops (ICCVW)": "w-ieee-iccvw",
    }
    for title, expected in cases.items():
        entry = {"booktitle": title, "year": ""}
        abbreviate_booktitle(entry, table)
        assert entry["booktitle"] == (expected or title), title
    # not an acronym: a catalogue number of IEEE, a volume of ACL (findbib 1.1.0 lost them)
    entry = {"booktitle": "Proceedings IEEE Conference on Computer Vision and Pattern Recognition. "
                          "CVPR 2000 (Cat. No.PR00662)", "year": "2000"}
    abbreviate_booktitle(entry, table)
    assert entry["booktitle"] == "c-ieee-cvpr-past"
    from findbib.doi.matching import _trailing_acronym
    assert _trailing_acronym("Annual Meeting of the ACL (Volume 1: Long Papers)") == ""
    assert _trailing_acronym("Conference on Communications (ICC Workshops)") == "ICCW"
    assert _trailing_acronym("Consumer Electronics (ICCE-Taiwan)") == "ICCETAIWAN"
    assert _trailing_acronym("Security and Privacy (EuroS\\&P)") == "EUROSP"
    assert _trailing_acronym("Communications Security (ASIA CCS)") == "ASIACCS"
    assert _trailing_acronym("Social Robotics (ICSR+AI)") == "ICSRAI"
    assert _trailing_acronym("Annual Meeting (Long Papers)") == ""
    # the fictitious case: the same words, another acronym
    entry = {"booktitle": "Signal Processing (SPI)"}
    abbreviate_booktitle(entry, {"c-spa": "Signal Processing (SPA)"})
    assert entry["booktitle"] == "Signal Processing (SPI)"
    # an acronym in the name of a string without one in its value
    entry = {"booktitle": "IEEE International Symposium on Circuits and Systems (ISCAS)"}
    abbreviate_booktitle(entry, {"c-ieee-iscas-past": "International Symposium on Circuits and Systems"})
    assert entry["booktitle"] == "c-ieee-iscas-past"


def test_a_city_is_the_same_city_not_a_close_name():
    # leave-one-out of the city- strings and Crossref locations of IEEE conferences
    # (2026-12-14): Levenshtein gave another city of the same country
    from findbib.doi.constants import CITY_ALIASES
    from findbib.doi.geo import city_string
    table = load_strings()
    without = lambda name: {k: v for k, v in table.items() if k != name}
    assert city_string("Bruges, Belgium", without("city-bruges")) is None      # was Brussels
    assert city_string("Toulon, France", without("city-toulon")) is None       # was Toulouse
    assert city_string("Bamberg, Germany", table) is None                      # was Hamburg
    assert city_string("Yangzhou, China", table) is None                       # was Hangzhou
    assert city_string("Bruges, Belgium", table) == "city-bruges"
    assert city_string("Xi'an, China", table) == "city-xian"
    assert city_string("Montreal, QC, Canada", table) == "city-montreal"
    assert city_string("Bengaluru, India", table) == "city-bangalore"           # other name
    assert city_string("Taichung City, Taiwan", table) == "city-taichung"
    # the same name: the state or the country tells which; nothing if it does not
    assert city_string("Cambridge, MA, USA", table) == "city-cambridge-ma"
    assert city_string("Cambridge, United Kingdom", table) == "city-cambridge-uk"
    assert city_string("Cambridge", table) is None
    assert city_string("Cambridge, Massachusetts, USA", without("city-cambridge-ma")) is None
    assert city_string("Plymouth, England, United Kingdom", table) is None     # city-plymouth-usa
    assert city_string("Honolulu, HI", table) == "city-honolulu"
    assert city_string("London, United Kingdom", table) == "city-london"       # "London, England"
    # every other name is the name of a city of strings.bib
    heads = {re.sub(r"[^a-z]", "", v.split(",")[0].lower())
             for k, v in table.items() if k.startswith("city-")}
    assert set(CITY_ALIASES.values()) <= heads
