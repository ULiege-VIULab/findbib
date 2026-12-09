import json
import threading
import urllib.error
import urllib.request

import pytest

from findbib.config import Config


@pytest.fixture
def server(library_dir, offline, monkeypatch):
    from findbib import server as srv
    from http.server import ThreadingHTTPServer
    monkeypatch.setattr(srv, "save_config", lambda cfg: None)
    app = srv.App(Config(), str(library_dir))
    holder = {"port": 0}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.make_handler(app, holder))
    holder["port"] = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % holder["port"], app
    httpd.shutdown()


def call(base, path, token=None, body=None):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode())
    if token:
        req.add_header("X-Findbib-Token", token)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_page_and_token(server):
    base, app = server
    code, page = call(base, "/")
    assert code == 200 and app.token.encode() in page
    assert call(base, "/api/suggest?q=vibe")[0] == 403              # no token
    code, body = call(base, "/api/suggest?q=vibe", app.token)
    assert code == 200 and json.loads(body)[0]["key"] == "Barnich2011ViBe"


def test_enter_local_then_online(server, library_dir):
    base, app = server
    code, body = call(base, "/api/lookup", app.token, {"q": "10.1109/TIP.2010.2101613", "mode": "long"})
    r = json.loads(body)
    assert code == 200 and r["source"] == "local" and "IEEE Transactions" in r["bibtex"]
    code, body = call(base, "/api/lookup", app.token, {"q": "https://doi.org/10.1109/CVPR42600.2020.01314"})
    r = json.loads(body)
    assert code == 200 and r["source"] == "online" and r["key"] == "Cioppa2020AContextaware-cvpr"
    assert "Cioppa2020AContextaware-cvpr" in (library_dir / "findbib-fetched.bib").read_text()
    # second time: found locally, no network
    code, body = call(base, "/api/lookup", app.token, {"q": "10.1109/CVPR42600.2020.01314"})
    assert json.loads(body)["source"] == "local"


def test_free_text_not_found(server):
    base, app = server
    code, body = call(base, "/api/lookup", app.token, {"q": "nothing like this zzzz"})
    assert code == 404 and "DOI" in json.loads(body)["error"]


def test_bad_host_refused(server):
    base, app = server
    req = urllib.request.Request(base + "/", headers={"Host": "evil.example:80"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(req)
    assert exc.value.code == 403
