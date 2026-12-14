import pytest

from findbib import __version__, doi
from findbib.doi.publishers.cvpr import apply_cvpr_special_case
from findbib.doi.resolve import _extract_doi_from_url

EXPECTED_CVPR = """@inproceedings{Cioppa2020AContextaware-cvpr,
	title = {A Context-Aware Loss Function for Action Spotting in Soccer Videos},
	author = {Cioppa, Anthony and Deliege, Adrien and Giancola, Silvio and Ghanem, Bernard and Van Droogenbroeck, Marc and Gade, Rikke and Moeslund, Thomas B.},
	booktitle = c-ieee-cvpr,
	pages = {13123-13133},
	month = Jun,
	year = {2020},
	publisher = p-ieee-short,
	address = city-seattle,
	keywords = {},
	fb-version = {%s},
	doi = {10.1109/cvpr42600.2020.01314}
}
""" % __version__


def test_cvpr_entry_matches_doi2bib_output(offline):
    # EXPECTED_CVPR was produced by the original doi2bib script (commit f89f332)
    # from the same synthetic doi.org answer (see conftest.DOI_ANSWERS),
    # with intended differences: the names of strings.bib, the acronym at the end
    # of the key, the "address = city-seattle" line, and no url (it repeated the DOI).
    r = doi.fetch("10.1109/CVPR42600.2020.01314")
    assert r.bibtex == EXPECTED_CVPR


@pytest.mark.parametrize("booktitle", [
    "c-ieee-cvpr", "c-ieee-cvpr-past", "c-ieee-cvpr-society", "c-ieee-cvpr-int",
    "w-ieee-cvprw", "w-ieee-cvprw-past", "w-ieee-cvsports",
])
def test_cvpr_address_for_every_cvpr_key(booktitle):
    entry = {"booktitle": booktitle, "year": "2023"}
    apply_cvpr_special_case(entry)
    assert entry["address"] == "city-vancouver"


def test_cvpr_address_not_added_to_other_conferences():
    entry = {"booktitle": "c-ieee-iccv", "year": "2023"}
    apply_cvpr_special_case(entry)
    assert "address" not in entry


def test_polite_user_agent_for_doi_org(offline, monkeypatch):
    """doi.org gets the identifying User-Agent, never the user's address, even when
    FINDBIB_EMAIL is set."""
    from findbib.doi import settings
    monkeypatch.setattr(settings, "email", "someone@example.org")
    doi.fetch("https://doi.org/10.1109/CVPR42600.2020.01314")
    ua = [u for url, u in offline if url.startswith("https://doi.org/")][0]
    assert ua.startswith("findbib/") and "mailto" not in ua and "example.org" not in ua


def test_contact_address_only_when_asked_and_set(monkeypatch):
    from findbib.doi import settings
    monkeypatch.setattr(settings, "email", None)
    assert "mailto" not in settings.user_agent(contact=True)
    monkeypatch.setattr(settings, "email", "someone@example.org")
    assert settings.user_agent(contact=True).endswith("; mailto:someone@example.org)")
    assert "mailto" not in settings.user_agent()


def test_unknown_doi_raises_a_clear_error(offline):
    with pytest.raises(doi.DoiError, match="status code 404"):
        doi.fetch("10.9999/does-not-exist")


def test_doi_without_title_and_author_raises_a_clear_error(offline):
    with pytest.raises(doi.DoiError, match="no title and no author"):
        doi.fetch("10.1109/cvpr52734.2025.02142")


@pytest.mark.parametrize("text, expected", [
    ("10.1109/TIP.2010.2101613", "10.1109/TIP.2010.2101613"),
    ("https://doi.org/10.1109/TIP.2010.2101613", "10.1109/TIP.2010.2101613"),
    ("https://arxiv.org/abs/2505.19175v2", "10.48550/arXiv.2505.19175"),
    ("arXiv:2505.19175", "10.48550/arXiv.2505.19175"),
    ("2505.19175", "10.48550/arXiv.2505.19175"),
    ("doi:10.1145/3552437.3558545", "10.1145/3552437.3558545"),
    ("10.1016/S0167-8655(96)00113-4", "10.1016/S0167-8655(96)00113-4"),
    ("https://doi.org/10.1016/S0167-8655(96)00113-4", "10.1016/S0167-8655(96)00113-4"),
    ("https://doi.org/10.1016/S0167-8655%2896%2900113-4", "10.1016/S0167-8655(96)00113-4"),
])
def test_identifiers(text, expected):
    assert _extract_doi_from_url(doi.normalise_identifier(text)) == expected


def test_free_text_is_not_an_online_identifier():
    assert not doi.is_online_identifier("van droogenbroeck vibe")
    assert doi.is_online_identifier("https://proceedings.mlr.press/v202/kim23a.html")


def _neurips_page(title, authors, year):
    metas = [f'<meta name="citation_title" content="{title}">',
             f'<meta name="citation_publication_date" content="{year}">']
    metas += [f'<meta name="citation_author" content="{a}">' for a in authors]
    return "<html><head>" + "".join(metas) + "</head><body></body></html>"


@pytest.mark.parametrize("title, authors, year, key, first", [
    # the keys of the findbib library (findbib-lib, neurips2016 and neurips2015)
    ("Eliciting Categorical Data for Optimal Aggregation",
     ["Chien-Ju Ho", "Rafael M. Frongillo", "Yiling Chen"], 2016, "Ho2016Eliciting-nips",
     "Ho, Chien-Ju"),
    ("Conditional Image Generation with PixelCNN Decoders",
     ["Aäron van den Oord", "Nal Kalchbrenner"], 2016, "vandenOord2016Conditional-nips",
     "van den Oord, A\u00e4ron"),
    ("Learning with Symmetric Label Noise: The Importance of Being Unhinged",
     ["Brendan van Rooyen", "Aditya Krishna Menon"], 2015, "vanRooyen2015Learning-nips",
     "van Rooyen, Brendan"),
])
def test_neurips_key_as_in_library(monkeypatch, title, authors, year, key, first):
    from findbib.doi.conferences import neurips

    class Page:
        text = _neurips_page(title, authors, year)

        def raise_for_status(self):
            pass

    monkeypatch.setattr(neurips, "http_get", lambda *a, **k: Page())
    url = f"https://proceedings.neurips.cc/paper/{year}/hash/{'0' * 32}-Abstract.html"
    bib = neurips.NeurIPSSource()._fetch_from_proceedings(url)
    assert bib.startswith("@inproceedings{" + key + ",")
    assert "booktitle = c-nips-past," in bib
    assert "author = {" + first + " and " in bib


@pytest.mark.parametrize("raw, expected", [
    ("Aäron van den Oord and Nal Kalchbrenner", "van den Oord, Aäron and Kalchbrenner, Nal"),
    ("Alexander Kirillov and Ross Girshick", "Kirillov, Alexander and Girshick, Ross"),
    ("Oord, Aäron van den", "Oord, Aäron van den"),          # already "Last, First": kept
])
def test_organize_authors_keeps_particles(raw, expected):
    from findbib.doi.authors import organize_authors
    assert organize_authors(raw) == expected


@pytest.mark.parametrize("title, key", [
    ("(Optimal) Online Bipartite Matching", "Aamand2022Optimal"),
    ("Pl@ntNet-300K: a plant image dataset", "Aamand2022PlntNet300K"),
    ("M^4I: Multi-modal models", "Aamand2022M4I"),
    ("SAVi++: Towards End-to-End Object-Centric Learning", "Aamand2022SAVi"),
    ("Naïve Bayes", "Aamand2022Naive"),
])
def test_keys_are_letters_and_digits(title, key):
    from findbib.doi.keys import build_bibtex_key
    assert build_bibtex_key({"author": "Aamand, Anders", "year": "2022", "title": title}) == key


def test_curated_city_ignores_accents():
    # Crossref gives "Montreal, QC, Canada" for ICCV 2021; strings.bib has Montr{\'e}al
    from findbib.doi.geo import lookup_curated_city
    from findbib.doi.strings import load_strings
    assert lookup_curated_city("Montreal", load_strings()) == "Montr{\\'e}al, Canada"


def test_accv_entry_gets_conference_year_month_city_and_volume():
    # Crossref: published in 2019, month of publication, raw booktitle, no volume
    from findbib.doi.publishers.springer import apply_springer_cv_case
    entry = {"ID": "Pidhorskyi2019Deep", "doi": "10.1007/978-3-030-20870-7_26",
             "booktitle": "Computer Vision - ACCV 2018", "year": "2019", "month": "may",
             "volume": ""}
    apply_springer_cv_case(entry)
    assert (entry["ID"], entry["year"], entry["month"], entry["address"], entry["volume"],
            entry["booktitle"]) == ("Pidhorskyi2018Deep", "2018", "dec", "city-perth",
                                    "11364", "c-springer-accv")


def test_eccv_volume_from_the_table():
    from findbib.doi.publishers.springer import lncs_volume
    assert lncs_volume("10.1007/978-3-032-36984-0_36") == "17001"
    assert lncs_volume("10.1007/978-3-999-99999-9_1") is None


def test_series_volume_of_any_springer_book_from_dblp():
    # CGI 2020 (Advances in Computer Graphics, LNCS 12221), not a book of the library
    from findbib.doi.publishers.springer import lncs_volume, series_volume
    assert series_volume("10.1007/978-3-030-61864-3_3") == "12221"
    assert lncs_volume("10.1007/978-3-030-61864-3_3") == "12221"
    assert series_volume("10.1007/978-3-999-99999-9_1") is None


def test_non_breaking_spaces_of_springer_titles():
    from findbib.doi.pipeline import _normalise_base_entry
    entry = {"title": "Learning Semantic Correspondence with Sparse Annotations",
             "author": "Smith, Ann", "doi": "10.1007/x"}
    _normalise_base_entry(entry)
    assert " " not in entry["title"]


@pytest.mark.parametrize("title, expected", [
    # the same rule in findbib and in the findbib library (findbib.doi.titles)
    ("Online Segmentation from LiDAR Data with LLMs", "Online Segmentation from {LiDAR} Data with {LLMs}"),
    ("CL-MoE: Mixture-of-Experts", "{CL}-{MoE}: Mixture-of-Experts"),
    ("A Bayesian Approach with Anisotropic Gaussians", "A {Bayesian} Approach with Anisotropic {Gaussians}"),
    ("Cell Nuclei in Malignant Lymphoma", "Cell Nuclei in Malignant Lymphoma"),
    ("Polishing Adversarial Noise", "Polishing Adversarial Noise"),
    ("PixMamba and Mamba2 for 2D/3D Detection", "{PixMamba} and {Mamba2} for {2D/3D} Detection"),
    ("{S}cam2{P}rompt and {S}inkhorn in {LLM}s", "{Scam2Prompt} and {Sinkhorn} in {LLMs}"),
    ("Caf{\\'e} at {\\'E}cole with $k$-Means", "Caf{\\'e} at {\\'E}cole with $k$-Means"),
])
def test_title_protection(title, expected):
    from findbib.doi.titles import protect
    assert protect(title) == expected


def test_journal_article_takes_the_date_of_its_issue(monkeypatch):
    # doi.org: online in August 2023; Crossref: printed in January 2024 (IJCV vol. 132)
    from findbib.doi import pipeline
    answer = {"type": "journal-article", "published-print": {"date-parts": [[2024, 1]]}}
    monkeypatch.setattr(pipeline, "crossref_work", lambda doi, optional=False: answer)
    entry = {"ENTRYTYPE": "article", "volume": "132", "doi": "10.1007/s11263-023-01845-3",
             "year": "2023", "month": "aug"}
    pipeline._issue_date(entry)
    assert (entry["year"], entry["month"]) == ("2024", "jan")
    proceedings = {"ENTRYTYPE": "inproceedings", "volume": "1", "doi": "10.1/x", "year": "2023"}
    pipeline._issue_date(proceedings)
    assert proceedings["year"] == "2023"


def test_bmvc_doi_gets_booktitle_month_and_city():
    from findbib.doi.publishers.bmvc import apply_bmvc_special_case
    entry = {"ID": "Pascoe2015Robust-pbmvc", "doi": "10.5244/C.29.70", "year": "2015",
             "booktitle": "Procedings of the British Machine Vision Conference 2015"}
    apply_bmvc_special_case(entry)
    assert (entry["booktitle"], entry["month"], entry["address"], entry["ID"]) == \
        ("c-bmvc", "sep", "city-swansea", "Pascoe2015Robust")


def test_month_and_city_of_the_library_edition():
    # Crossref: AAAI 2020 published in April, issue "04"; the conference: February, New York
    from findbib.doi.editions import apply_library_edition
    entry = {"ENTRYTYPE": "inproceedings", "booktitle": "c-aaai", "year": "2020",
             "month": "apr", "number": "04"}
    apply_library_edition(entry)
    assert (entry["month"], entry["address"]) == ("feb", "city-newyork")
    entry2 = {"ENTRYTYPE": "inproceedings", "booktitle": "c-aaai", "year": "2020",
              "volume": "34", "number": "04"}
    apply_library_edition(entry2)
    assert "number" not in entry2


def test_one_letter_last_name_kept():
    from findbib.doi.authors import organize_authors
    assert organize_authors("M, SureshKumar and Perumal, Varalakshmi") == \
        "M, SureshKumar and Perumal, Varalakshmi"


# -- 1.0: paper numbers go to eid ----------------------------------------------
@pytest.mark.parametrize("fields, number, numbered, expected", [
    ({"pages": "110765", "doi": "10.1016/j.patcog.2024.110765"}, "", False, ("", "110765")),
    ({"pages": "e70022", "doi": "10.1049/ipr2.70022"}, "", False, ("", "e70022")),
    ({"doi": "10.1007/s11263-025-02600-1"}, "62", False, ("", "62")),
    ({"pages": "1234", "doi": "10.3390/s21041234"}, "", False, ("", "1234")),
    ({"pages": "447"}, "", True, ("", "447")),                       # BMVC (dblp)
    ({"pages": "909", "doi": "10.1007/s11263-019-01223-y"}, "", False, ("909", "")),
    ({"pages": "13123-13133", "doi": "10.1109/x"}, "9", False, ("13123-13133", "")),
    ({"pages": "1.1"}, "", True, ("1.1", "")),                       # BMVC 2015: a page
    ({"pages": "0"}, "", False, ("", "")),
    ({"pages": "xx"}, "", False, ("", "")),
    ({"pages": "22:1-22:60"}, "", False, ("1-60", "22")),           # JMLR (dblp)
    ({"pages": "7:1"}, "", False, ("1", "7")),
])
def test_paper_number_goes_to_eid(fields, number, numbered, expected):
    from findbib.doi.pages import paper_number
    entry = dict(fields)
    paper_number(entry, number, numbered)
    assert (entry.get("pages", ""), entry.get("eid", "")) == expected


# -- 1.0: one switch for every request to another server -----------------------
def test_no_request_when_outside_calls_are_off(monkeypatch):
    import requests
    from findbib import online
    from findbib.doi.record import http_get

    def boom(*a, **k):
        raise AssertionError("a request was sent")
    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setattr(online, "allowed", lambda: 0)
    with pytest.raises(online.Offline):
        http_get("https://api.crossref.org/works/10.1/x")
    with pytest.raises(online.Offline):
        doi.fetch("10.1109/CVPR42600.2020.01314")


def test_lookup_answers_from_the_library_only_when_off(monkeypatch, tmp_path):
    from findbib import online
    from findbib.lookup import NotFound, lookup
    from findbib.search import Library
    (tmp_path / "a.bib").write_text("@article{Smith2020Deep,\n title = {Deep Things},\n"
                                    " author = {Smith, Ann},\n year = {2020},\n"
                                    " doi = {10.1234/abc}\n}\n")
    lib = Library(str(tmp_path))
    monkeypatch.setattr(online, "allowed", lambda: 0)
    assert lookup(lib, "10.1234/abc").key == "Smith2020Deep"
    with pytest.raises(NotFound, match="Not in the library"):
        lookup(lib, "10.1234/other")


# -- 1.0: the edition of a paper dated by its publication (ICPR 2020 -> 2021) --
def test_library_edition_by_doi_prefix(monkeypatch):
    from findbib.doi import editions
    monkeypatch.setattr(editions, "_EDITIONS", {
        ("c-ieee-icpr-old", 2020): ("", "city-milan", "10.1109/icpr48806.2021."),
        ("c-ieee-icpr-old", 2022): ("aug", "city-montreal", "10.1109/icpr56361.2022.")})
    entry = {"ENTRYTYPE": "inproceedings", "ID": "Smith2021Deep-icpr", "year": "2021",
             "month": "jan", "booktitle": "c-ieee-icpr-old",
             "doi": "10.1109/icpr48806.2021.9412345"}
    editions.apply_library_edition(entry)
    assert (entry["ID"], entry["year"], entry["address"]) == ("Smith2020Deep-icpr", "2020",
                                                             "city-milan")
    assert "month" not in entry


def test_ambiguous_names_are_not_protected():
    from findbib.doi.titles import protect
    assert protect("Where Lies the Adam Optimizer: Taylor, Nash, Arnold and Fisher") == \
        "Where Lies the Adam Optimizer: Taylor, Nash, Arnold and Fisher"
    assert protect("Lipschitz Bounds") == "{Lipschitz} Bounds"


def test_acm_publisher_is_the_string():
    from findbib.doi.publishers.acm import handle_ACM
    e = handle_ACM({'publisher': 'ACM', 'pages': '1-2', 'url': 'https://doi.org/10.1145/x'})
    assert e['publisher'] == 'p-acm'


def test_group_authors_and_first_author_of_the_key():
    from findbib.doi.keys import brace_groups, build_bibtex_key
    assert brace_groups("Gemini Team and Anil, Rohan") == "{Gemini Team} and Anil, Rohan"
    assert brace_groups("OpenAI and Achiam, Josh") == "OpenAI and Achiam, Josh"
    assert brace_groups("Meta AI and Doe, J.") == "{Meta AI} and Doe, J."
    assert brace_groups("Van Gool, Luc and Ai, Wei") == "Van Gool, Luc and Ai, Wei"
    # arXiv team lists ("NVIDIA: A. Basant, ..."): DataCite gives a ":" author
    assert brace_groups("NVIDIA and : and Basant, Aarti") == "{NVIDIA} and Basant, Aarti"
    assert brace_groups("Workshop, BigScience and : and Scao, Teven Le") == \
        "{BigScience Workshop} and Scao, Teven Le"
    key = lambda a: build_bibtex_key({"author": a, "title": "Gemini: A Family", "year": "2023"})
    assert key("{Gemini Team} and Anil, Rohan") == "GeminiTeam2023Gemini"
    assert key("OpenAI and Achiam, Josh") == "OpenAI2023Gemini"
    assert key("Najeebullah and Zameer, Aneela") == "Najeebullah2023Gemini"
    assert key("Van Droogenbroeck, Marc") == "VanDroogenbroeck2023Gemini"


@pytest.mark.parametrize("entry, expected", [
    ({"booktitle": "x", "doi": "10.1109/cvpr.2020.1"}, True),
    ({"booktitle": "x", "doi": "10.1016/j.procs.2020.01.001"}, False),    # Elsevier
    ({"booktitle": "x", "doi": "10.3390/proceedings2020001"}, False),     # MDPI
    ({"booktitle": "x", "pages": "1-8"}, False),
    ({"booktitle": "x", "eid": "12"}, False),
    ({"journal": "x", "doi": "10.1109/tip.2020.1"}, False),
])
def test_empty_pages_only_where_they_can_be_filled(entry, expected):
    from findbib.doi.pages import wants_empty_pages
    assert wants_empty_pages(entry) is expected


def test_names_in_capitals():
    from findbib.doi.authors import fix_capitals_in_names
    assert fix_capitals_in_names("MAEJIMA, Ryoya and SEI, Yuichi") == "Maejima, Ryoya and Sei, Yuichi"
    assert fix_capitals_in_names("O'BRIEN, JEAN-PIERRE and MCDONALD, JM") == \
        "O'Brien, Jean-Pierre and McDonald, JM"           # JM: initials, kept
    assert fix_capitals_in_names('M{\\"U}LLER, Hans') == 'M{\\"u}ller, Hans'
    assert fix_capitals_in_names("SMITH, III, John") == "Smith, III, John"
    assert fix_capitals_in_names("Van Droogenbroeck, Marc and Li, X.") == \
        "Van Droogenbroeck, Marc and Li, X."              # unchanged
    assert fix_capitals_in_names("SMITH, GIDEON F. and FIGUEIREDO, ESTRELA") == \
        "Smith, Gideon F. and Figueiredo, Estrela"         # the whole name in capitals
    assert fix_capitals_in_names("LYU, Jing") == "Lyu, Jing"
    # left as they are (the rebuild of the library with findbib 1.1.0, 2026-12-14)
    for name in ("Jain, A.K.", "Baltsavias, E.P", "Lee, Y.C", "Pang, Tony CY", "Xu, MY",
                 "Foundation, ARC Prize", "Prashanth, USVSN Sai", "Moigne, Jacqueline LE",
                 "Rab{\\^e}lo, Ricardo A.L.", "PVS, Avinesh", "GNVV, Satya Sai Srinath Namburi",
                 "AK, Raghavan", "UY, Mark Christopher Siy", "K.R., Akshatha", "C.E., Woodcock",
                 "LE Meur, Emmanuel", "UR Rehman, Arif", "WU, Eastman Z Y", "LI, Xiaoyu",
                 "{NVIDIA}", "{NLLB Team}", "{AIX-COVNET Collaboration}", "D.S. Crosby"):
        assert fix_capitals_in_names(name) == name, name


def test_title_in_capitals():
    from findbib.doi.titles import fix_capitals_in_title, in_capitals
    assert fix_capitals_in_title("DEEP LEARNING FOR THE DETECTION OF GAUSSIAN NOISE IN 3D IMAGES") == \
        "Deep Learning for the Detection of Gaussian Noise in 3D Images"
    assert fix_capitals_in_title("A STATE-OF-THE-ART REVIEW: ON THE USE OF IOT") == \
        "A State-of-the-Art Review: On the Use of IoT"
    from findbib.doi.titles import protect
    assert protect(fix_capitals_in_title("A CNN FOR DETECTING ITS OWN ERRORS WITH LSTM")) == \
        "A {CNN} for Detecting Its Own Errors with {LSTM}"
    assert not in_capitals("SNIP")                        # one acronym: not a title in capitals
    assert not in_capitals("A Review of CNN Models")
    assert fix_capitals_in_title("A Review of CNN Models") == "A Review of CNN Models"
