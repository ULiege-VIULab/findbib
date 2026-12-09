import json
import os

import pytest
import requests

SAMPLE = r"""% sample library used by the tests
@string{ieee-tip = "IEEE Transactions on Image Processing"}
@article{Barnich2011ViBe,
	title = {{ViBe}: A universal background subtraction algorithm for video sequences},
	author = {Barnich, Olivier and Van Droogenbroeck, Marc},
	journal = ieee-tip,
	year = {2011},
	volume = {20},
	number = {6},
	pages = {1709-1724},
	month = jun,
	doi = {10.1109/TIP.2010.2101613}
}
@inproceedings{Cioppa2020AContext,
	title = {A context-aware loss function for action spotting in soccer videos},
	author = {Cioppa, Anthony and Deli{\`e}ge, Adrien and Giancola, Silvio},
	booktitle = ieee-c-icvprx,
	year = {2020},
	pages = {13126-13136}
}
"""

SHORT = '@string{ieee-tip = "IEEE Trans. Image Process."}\n'

# Synthetic doi.org answer (Crossref BibTeX format) for an entry not in SAMPLE.
DOI_ANSWERS = {
    # A real answer (2026-12-03): metadata registered without title and authors.
    "10.1109/cvpr52734.2025.02142": " @article{2025, url={http://dx.doi.org/10.1109/cvpr52734.2025.02142}, DOI={10.1109/cvpr52734.2025.02142}, journal={2025 IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)}, publisher={IEEE}, year={2025}, month=June, pages={23006–23015} }\n",
    "10.1109/CVPR42600.2020.01314": " @inproceedings{Cioppa_2020, title={A Context-Aware Loss Function for Action Spotting in Soccer Videos}, url={http://dx.doi.org/10.1109/CVPR42600.2020.01314}, DOI={10.1109/cvpr42600.2020.01314}, booktitle={2020 IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)}, publisher={IEEE}, author={Cioppa, Anthony and Deliege, Adrien and Giancola, Silvio and Ghanem, Bernard and Van Droogenbroeck, Marc and Gade, Rikke and Moeslund, Thomas B.}, year={2020}, month=jun, pages={13123–13133} }\n",
}


class FakeResponse:
    def __init__(self, code, text=""):
        self.status_code, self.ok, self.text = code, code == 200, text
        self.content, self.url = text.encode("utf-8"), ""

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code != 200:
            raise requests.HTTPError(str(self.status_code))


@pytest.fixture
def offline(monkeypatch):
    """requests.get answers doi.org from DOI_ANSWERS and fails for anything else."""
    calls = []

    def fake_get(url, *a, **kw):
        calls.append((url, (kw.get("headers") or {}).get("User-Agent", "")))
        if url.startswith("https://doi.org/"):
            d = url[len("https://doi.org/"):]
            return FakeResponse(200, DOI_ANSWERS[d]) if d in DOI_ANSWERS else FakeResponse(404, "")
        raise requests.ConnectionError("offline test")

    monkeypatch.setattr(requests, "get", fake_get)
    from findbib.doi import settings
    monkeypatch.setattr(settings, "log_dir", None)
    return calls


@pytest.fixture
def library_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    d = tmp_path / "lib"
    d.mkdir()
    (d / "refs.bib").write_text(SAMPLE, encoding="utf-8")
    (d / "legacy-short.bib").write_text(SHORT, encoding="utf-8")
    return d


@pytest.fixture
def library(library_dir, tmp_path):
    from findbib.search import Library
    lib = Library(str(library_dir), index_file=str(tmp_path / "index.sqlite"))
    lib.refresh(force=True)
    return lib
