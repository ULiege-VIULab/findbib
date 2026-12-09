import json
from datetime import datetime, timezone

import pytest
import requests
from conftest import DOI_ANSWERS, FakeResponse

from findbib import doi
from findbib.doi import crossref, record
from findbib.doi.settings import settings

DOI = "10.1109/CVPR42600.2020.01314"
NAME = "10.1109%2Fcvpr42600.2020.01314"


@pytest.fixture
def rec(offline, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "log_dir", str(tmp_path / "rec"))
    monkeypatch.setattr(settings, "email", None)
    return tmp_path / "rec"


def no_network(monkeypatch):
    def fail(*a, **kw):
        pytest.fail("network access during a replay")
    monkeypatch.setattr(requests, "get", fail)


def test_names():
    t = datetime(2026, 11, 30, 13, 35, 1, 42, tzinfo=timezone.utc)
    assert record.record_name("10.1016/0031-3203(95)00067-4", t) == "10.1016%2F0031-3203%2895%2900067-4"
    assert record.record_name(None, t) == "20261130T133501.000042Z"
    a, b = (record.record_name("10.1/" + "(" * 200 + c, t) for c in "ab")
    assert a != b and len(a) < 220


def test_record_then_replay(rec, monkeypatch):
    r = doi.fetch(DOI)
    assert sorted(p.name for p in rec.iterdir()) == [NAME + ".bib", NAME + ".json"]
    assert (rec / (NAME + ".bib")).read_text(encoding="utf-8") == DOI_ANSWERS[DOI]
    data = record.load_record(rec / (NAME + ".json"))
    assert data["doi"] == DOI and data["bibtex"] == r.bibtex
    assert data["exchanges"][0]["status"] == 200
    no_network(monkeypatch)
    again = doi.replay(rec / (NAME + ".json"))
    assert (again.bibtex, again.warnings) == (r.bibtex, r.warnings)


def test_failure_is_recorded_without_replacing_a_good_record(rec, monkeypatch):
    doi.fetch(DOI)
    good = (rec / (NAME + ".json")).read_bytes()
    monkeypatch.setattr(requests, "get", lambda *a, **kw: FakeResponse(503))
    with pytest.raises(doi.DoiError):
        doi.fetch(DOI)
    assert (rec / (NAME + ".json")).read_bytes() == good
    bad = rec / (NAME + ".incomplete.json")
    assert record.load_record(bad)["exchanges"][0]["status"] == 503
    no_network(monkeypatch)
    with pytest.raises(doi.DoiError, match="503"):
        doi.replay(bad)


def test_missing_answer_is_an_error_even_if_swallowed(rec):
    path = rec / (NAME + ".json")
    doi.fetch(DOI)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["exchanges"] = data["exchanges"][1:]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(doi.record.ReplayError, match="doi.org"):
        doi.replay(path)

    def swallow(_):
        crossref.crossref_work("10.1/other")
        return ""
    with pytest.raises(doi.record.ReplayError, match="crossref"):
        record.replay(path, swallow)


def test_url_lookup_uses_a_timestamp(rec, monkeypatch):
    url = "https://proceedings.mlr.press/v202/kim23a.html"
    with pytest.raises(requests.ConnectionError):
        doi.fetch(url)
    (path,) = rec.iterdir()
    assert path.name.endswith("Z.incomplete.json")
    data = record.load_record(path)
    assert data["url"] == url and data["doi"] is None
    no_network(monkeypatch)
    with pytest.raises(requests.ConnectionError):
        doi.replay(path)


def run(lookup):
    record.run("x", "10.1/x", lookup)


def test_private_data_is_not_stored(rec, monkeypatch):
    monkeypatch.setattr(settings, "email", "someone@example.org")

    def get(url, **kw):
        r = FakeResponse(200, "you are someone@example.org")
        r.headers = {"Set-Cookie": "secret", "Content-Type": "text/plain"}
        return r
    monkeypatch.setattr(requests, "get", get)
    run(lambda: record.http_get("https://api.unpaywall.org/v2/10.1/x",
                                params={"email": "someone@example.org"}).text)
    text = (rec / "10.1%2Fx.json").read_text(encoding="utf-8")
    assert "someone" not in text and "secret" not in text and "text/plain" in text


def test_binary_body_and_browser_results_replay(rec, monkeypatch):
    body = b"caf\xe9"

    def get(url, **kw):
        r = FakeResponse(200)
        r.content = b"%PDF-1.4 big" if url.endswith("pdf") else body
        r.encoding = "latin-1"
        return r
    monkeypatch.setattr(requests, "get", get)

    @record.recorded
    def pages(url):
        record.http_get(url)
        return 7

    def lookup(_=None):
        return record.http_get("https://a/b").content.decode("latin-1") + str(pages("https://a/pdf"))
    run(lookup)
    path = rec / "10.1%2Fx.json"
    assert "PDF-1.4" not in path.read_text(encoding="utf-8")
    no_network(monkeypatch)
    assert record.replay(path, lookup) == "café7"


def test_crossref_answer_is_in_every_record(rec, monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **kw: FakeResponse(200, '{"message": {"type": "x"}}'))
    for d in ("10.1/a", "10.1/b"):
        record.run(d, d, lambda: crossref.crossref_work_type("10.1/same"))
    for n in ("10.1%2Fa", "10.1%2Fb"):
        assert len(record.load_record(rec / (n + ".json"))["exchanges"]) == 1


def test_nothing_written_when_disabled(offline, tmp_path):
    doi.fetch(DOI)
    assert not list(tmp_path.iterdir())
