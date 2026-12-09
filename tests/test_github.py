"""GitHub repositories (doi/github.py), offline: the API answers are simulated."""
import pytest

from findbib.doi import github, resolve
from findbib.doi.pipeline import DoiError

REPO = {"full_name": "vandroogenbroeckmarc/vibe", "default_branch": "main",
        "created_at": "2021-12-06T10:04:45Z"}
CONTRIBUTORS = [{"login": "vandroogenbroeckmarc", "type": "User", "contributions": 36},
                {"login": "cioppaanthony", "type": "User", "contributions": 23},
                {"login": "dependabot[bot]", "type": "Bot", "contributions": 40},
                {"login": "someone", "type": "User", "contributions": 2}]
USERS = {"someone": {"name": "Al Someone"}}


def _commit(sha, name, login):
    return {"sha": sha, "commit": {"author": {"name": name},
                                   "committer": {"date": "2026-12-05T15:22:20Z"}},
            "author": {"login": login} if login else None}


COMMITS = [_commit("50a6ec6" + "0" * 33, "Marc Van Droogenbroeck", None),
           _commit("da0c197" + "0" * 33, "Van Droogenbroeck Marc", "vandroogenbroeckmarc"),
           _commit("1111111" + "0" * 33, "Marc Van Droogenbroeck", None),
           _commit("2222222" + "0" * 33, "Anthony Cioppa", "cioppaanthony")]


@pytest.fixture
def api(monkeypatch):
    answers = {"vandroogenbroeckmarc/vibe": REPO,
               "vandroogenbroeckmarc/vibe/contributors": CONTRIBUTORS,
               "vandroogenbroeckmarc/vibe/commits": COMMITS,
               "vandroogenbroeckmarc/vibe/tags": []}
    monkeypatch.setattr(github, "_get", lambda path, **params: answers[path])
    monkeypatch.setattr(github, "_get_user", lambda login: USERS.get(login, {}))
    monkeypatch.setattr(github.time, "strftime",
                        lambda fmt, t=None: "2026-12-05" if fmt == "%Y-%m-%d" else "Dec")
    return answers


def test_parse_url():
    assert github.parse_url("https://github.com/ULiege-VIULab/findbib") == ("ULiege-VIULab", "findbib", "")
    assert github.parse_url("https://github.com/a/b.git") == ("a", "b", "")
    assert github.parse_url("https://github.com/a/b/tree/v1.2") == ("a", "b", "v1.2")
    assert github.parse_url("https://github.com/a/b/releases/tag/v2") == ("a", "b", "v2")
    assert github.parse_url("https://github.com/a/b/commit/da0c197") == ("a", "b", "da0c197")
    assert github.parse_url("https://github.com/orgs/x") is None
    assert github.parse_url("https://github.com/a") is None
    assert github.parse_url("https://gitlab.com/a/b") is None


def test_entry(api):
    bib = github.fetch("https://github.com/vandroogenbroeckmarc/vibe")
    assert bib.startswith("@misc{VanDroogenbroeck2021Vibe-github,")
    assert "author = {Van Droogenbroeck, Marc and Cioppa, Anthony and Someone, Al}," in bib
    assert "howpublished = rep-github," in bib and "month = Dec," in bib and "year = {2021}" in bib
    assert "note = {Last accessed on 2026-12-05}" in bib
    assert "url = {https://github.com/vandroogenbroeckmarc/vibe}" in bib


def test_first_contributor_then_alphabetical_then_etal(api):
    api["vandroogenbroeckmarc/vibe/contributors"] = CONTRIBUTORS[:2] + [
        {"login": "aaron", "type": "User", "contributions": 1}]
    USERS["aaron"] = {"name": "Aaron Zeta"}
    bib = github.fetch("https://github.com/vandroogenbroeckmarc/vibe")
    assert "author = {Van Droogenbroeck, Marc and Cioppa, Anthony and Zeta, Aaron}," in bib
    api["vandroogenbroeckmarc/vibe/contributors"] = CONTRIBUTORS[:1] + [
        {"login": f"u{i}", "type": "User", "contributions": 1} for i in range(10)]
    bib = github.fetch("https://github.com/vandroogenbroeckmarc/vibe")
    assert "\tauthor = {Van Droogenbroeck, Marc} # etal,\n" in bib


def test_tag_gives_the_version(api):
    api["vandroogenbroeckmarc/vibe/tags"] = [{"name": "v1.2", "commit": {"sha": COMMITS[0]["sha"]}}]
    assert "note = {Version 1.2, last accessed" in github.fetch("https://github.com/vandroogenbroeckmarc/vibe")


def test_names():
    assert github._bibtex_name("Van Droogenbroeck Marc") == "Van Droogenbroeck, Marc"
    assert github._bibtex_name("Marc Van Droogenbroeck") == "Van Droogenbroeck, Marc"
    assert github._bibtex_name("Anthony Cioppa") == "Cioppa, Anthony"
    assert github._bibtex_name("octocat") == "{octocat}"


def test_versions_and_keys():
    assert github.version_of("Commit 50a6ec6, last accessed on 2026-12-05") == "Commit 50a6ec6"
    assert github.version_of("Version 1.2, last accessed on 2026-12-05") == "Version 1.2"
    assert github.version_of("") == ""
    taken = {"vandroogenbroeck2021vibe-github", "vandroogenbroeck2021vibeb-github"}
    assert github.next_key("VanDroogenbroeck2021Vibe-github", taken) == "VanDroogenbroeck2021Vibec-github"


def test_never_sent_to_doi_org(monkeypatch):
    from findbib.doi import pipeline
    monkeypatch.setattr(resolve, "get_entry", lambda d: pytest.fail("sent to doi.org"))
    with pytest.raises(DoiError):
        resolve._resolve("https://example.org/paper")
    assert resolve.is_online_identifier("https://github.com/a/b")
    assert not resolve.is_online_identifier("https://example.org/paper")


def test_link_to_a_commit(api):
    bib = github.fetch("https://github.com/vandroogenbroeckmarc/vibe/commit/50a6ec6")
    assert "note = {Commit 50a6ec6, last accessed on 2026-12-05}" in bib


SAVED = """@misc{VanDroogenbroeck2021Vibe-github,
\ttitle = {vibe},
\tauthor = {Van Droogenbroeck, Marc},
\thowpublished = rep-github,
\tyear = {2021},
\tnote = {%s},
\turl = {https://github.com/vandroogenbroeckmarc/vibe}
}
"""


def _library(tmp_path, note):
    from findbib.search import Library
    d = tmp_path / "data"
    d.mkdir()
    (d / "mine.bib").write_text(SAVED % note)
    lib = Library(str(d), index_file=str(tmp_path / "idx.sqlite"))
    lib.refresh(force=True)
    return lib


def _fetched(monkeypatch, note, changed="2026-12-05"):
    from findbib import doi as doi_pkg

    class R:
        warnings = []
        bibtex = SAVED % note
    url = "https://github.com/vandroogenbroeckmarc/vibe"
    monkeypatch.setitem(github._CHANGED, url, changed)
    monkeypatch.setattr(doi_pkg, "fetch", lambda ident: R())
    return url


def test_lookup_without_tag_keeps_the_entry(tmp_path, monkeypatch):
    from findbib.lookup import lookup
    lib = _library(tmp_path, "Last accessed on 2026-06-04")
    url = _fetched(monkeypatch, "Last accessed on 2026-12-05")
    r = lookup(lib, url)
    assert r.source == "local" and r.key == "VanDroogenbroeck2021Vibe-github"
    assert r.notes and "changed on 2026-12-05, after VanDroogenbroeck2021Vibe-github" in r.notes[0]
    url = _fetched(monkeypatch, "Last accessed on 2026-12-05", changed="2026-06-01")
    assert lookup(lib, url).notes == []


def test_lookup_new_version(tmp_path, monkeypatch):
    from findbib.lookup import lookup
    lib = _library(tmp_path, "Version 1.1, last accessed on 2026-06-04")
    url = _fetched(monkeypatch, "Version 1.1, last accessed on 2026-12-05")
    assert lookup(lib, url).key == "VanDroogenbroeck2021Vibe-github"         # same version
    url = _fetched(monkeypatch, "Version 1.2, last accessed on 2026-12-05")
    r = lookup(lib, url)
    assert r.source == "online" and r.key == "VanDroogenbroeck2021Vibeb-github"
    assert "Version 1.2" in lib.get("VanDroogenbroeck2021Vibeb-github").raw
