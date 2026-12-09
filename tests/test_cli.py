import pytest

from findbib import cli
from findbib.doi.settings import settings

DOI = "10.1109/CVPR42600.2020.01314"


@pytest.mark.parametrize("argv, command", [
    ([], "serve"),
    (["--data-dir", "d"], "serve"),
    (["--data-dir=d", "-v"], "serve"),
    (["--port", "0"], "serve"),
    ([DOI], "get"),
    (["van", "droogenbroeck"], "get"),
    (["--data-dir", "d", "vibe"], "get"),
    (["--data-dir", "info", "vibe"], "get"),
    (["-vv", "--mode", "short", "vibe", "--offline"], "get"),
    (["--", "index"], "get"),
    (["get", "index"], "get"),
    (["--data-dir", "d", "info"], "info"),
    (["doi", DOI], "doi"),
    (["udpate"], "get"),
])
def test_command(argv, command):
    args = cli._parser().parse_args(cli._with_command(argv))
    assert args.cmd == command
    if command == "get":
        assert args.text and "--" not in args.text


@pytest.mark.parametrize("argv, level", [
    (["x"], 0), (["-v", "x"], 1), (["x", "-vv"], 2), (["-v", "get", "x", "-vv"], 3),
    (["-v", "doi", "x"], 1), (["doi", "-vvv", "x"], 3), (["-v"], 1), (["x", "--verbose"], 1),
])
def test_verbosity(argv, level):
    args = cli._parser().parse_args(cli._with_command(argv))
    assert args.verbose_before + args.verbose_after == level


@pytest.fixture
def run(library_dir, offline, monkeypatch, capsys):
    from findbib import config
    monkeypatch.setattr(settings, "verbosity", 0)
    monkeypatch.setattr(settings, "email", None)
    monkeypatch.setattr(settings, "strings_path", None)
    monkeypatch.setattr(cli, "load_config", config.Config)
    monkeypatch.setattr("findbib.search.index_path", lambda d: str(library_dir.parent / "cli.sqlite"))

    def _run(*argv):
        status = cli.main(["--data-dir", str(library_dir), *argv])
        out = capsys.readouterr()
        return status, out.out, out.err
    return _run


def test_unknown_doi_is_fetched_in_the_console(run, offline):
    status, out, err = run(DOI, "--no-save")
    assert status == 0 and out.startswith("@inproceedings{") and "GET" not in err
    assert offline[0][0] == "https://doi.org/" + DOI


def test_known_doi_stays_local(run, offline):
    status, out, _ = run("10.1109/TIP.2010.2101613")
    assert status == 0 and "Barnich2011ViBe" in out and not offline


def test_note_counts_every_match(run):
    _, out, err = run("a")
    assert out.count("@") == 1 and "1 other entry matches; list with: findbib search a" in err


def test_typo_does_not_go_online(run, offline):
    status, out, _ = run("udpate")
    assert status == 1 and not out and not offline


def test_levels(run):
    _, out0, err0 = run(DOI, "--no-save")
    _, out1, err1 = run(DOI, "--no-save", "-v")
    _, out2, err2 = run(DOI, "--no-save", "-vv")
    _, out3, err3 = run(DOI, "--no-save", "-vvv")
    assert out0 == out1 == out2 == out3
    assert f"GET https://doi.org/{DOI} -> 200" in err1
    assert "not in the library" in err1 and "data folder" in err1
    assert "Replacing ID key" in err2 and "Replacing ID key" not in err1
    assert "Raw content is" in err3 and "Raw content is" not in err2


def test_server_starts_without_text(run, monkeypatch):
    seen = []
    monkeypatch.setattr("findbib.server.serve", lambda cfg, d, **kw: seen.append(d))
    assert run()[0] == 0 and len(seen) == 1
