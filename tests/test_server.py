import http.client
import threading
from http.server import ThreadingHTTPServer

import pytest

from felodds import server as S


def test_token_signeras_och_gar_ut():
    t = S.skapa_token("hemligt", "x" * 32, nu=1000)
    assert S.giltig_token(t, "hemligt", "x" * 32, nu=1001)
    assert not S.giltig_token(t, "hemligt", "x" * 32, nu=1000 + S.GILTIG_SEK + 1)   # utgången
    assert not S.giltig_token(t, "annat", "x" * 32, nu=1001)                        # bytt lösenord
    assert not S.giltig_token(t, "hemligt", "y" * 32, nu=1001)                      # annan hemlighet
    exp, nonce, sig = t.split(".")
    assert not S.giltig_token(f"{int(exp) + 999}.{nonce}.{sig}", "hemligt", "x" * 32, nu=1001)   # manipulerad
    assert not S.giltig_token("skräp", "hemligt", "x" * 32)


def test_sparr_efter_for_manga_fel():
    S._fel.clear()
    for _ in range(S.MAX_FEL_PER_IP):
        S.registrera_fel("1.2.3.4", nu=0)
    assert S.sparrad("1.2.3.4", nu=1) and not S.sparrad("5.6.7.8", nu=1)
    assert not S.sparrad("1.2.3.4", nu=S.FONSTER_SEK + 1)                           # fönstret har gått ut
    S._fel.clear()


@pytest.fixture
def server(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!DOCTYPE html>HEMLIG DASHBOARD")
    monkeypatch.setattr(S, "KATALOG", tmp_path)
    monkeypatch.setenv("LOSENORD", "rätt-lösen")
    monkeypatch.setenv("SESSION_SECRET", "s" * 40)
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    S._fel.clear()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Hanterare)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()


def _req(port, method, path, body=None, cookie=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Content-Type": "application/x-www-form-urlencoded"}
    if cookie:
        h["Cookie"] = cookie
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read().decode()


def test_inloggning(server):
    st, h, body = _req(server, "GET", "/")
    assert st == 200 and "HEMLIG" not in body and "Lösenord" in body
    assert h["X-Frame-Options"] == "DENY" and "no-store" in h["Cache-Control"]
    st, _, body = _req(server, "POST", "/login", "losenord=fel")
    assert st == 401 and "HEMLIG" not in body
    from urllib.parse import quote
    st, h, _ = _req(server, "POST", "/login", "losenord=" + quote("rätt-lösen"))
    assert st == 303 and "HttpOnly" in h["Set-Cookie"] and "Secure" in h["Set-Cookie"]
    kaka = h["Set-Cookie"].split(";")[0]
    st, _, body = _req(server, "GET", "/", cookie=kaka)
    assert st == 200 and "HEMLIG DASHBOARD" in body
    assert _req(server, "GET", "/server.py", cookie=kaka)[0] == 404                  # bara dashboarden visas
    assert _req(server, "GET", "/healthz")[0] == 200


def test_stanger_utan_installningar(server, monkeypatch):
    monkeypatch.delenv("SESSION_SECRET")
    st, _, body = _req(server, "GET", "/")
    assert st == 503 and "HEMLIG" not in body


def test_sidan_gar_att_installera_pa_hemskarmen(tmp_path):
    """Manifest, ikoner och hjälpskriptet följer med sidan och visas utan inloggning; själva sidan kräver den fortfarande."""
    import json
    from pathlib import Path
    from felodds import dashboard, publicera, server
    ROOT = Path(__file__).resolve().parents[1]
    filer = publicera.webbfiler(ROOT)
    assert {"manifest.webmanifest", "sw.js", "ikon-180.png", "ikon-192.png", "ikon-512.png", "server.py"} <= set(filer)
    m = json.loads(filer["manifest.webmanifest"].read_text(encoding="utf-8"))
    assert m["display"] == "standalone" and {i["src"] for i in m["icons"]} <= set(filer)
    assert set(server.OPPNA_FILER) == {"/" + n for n in filer if n != "server.py"}
    assert "worker-src 'self'" in server.CSP_DASHBOARD and "manifest-src 'self'" in server.CSP_DASHBOARD
    html = dashboard.build(ROOT, user_dir=tmp_path)
    assert "rel='manifest'" in html and "apple-touch-icon" in html and "serviceWorker" in html
    assert "class='egetform'" not in html and "S.egna" not in html               # Min kassa borttagen 2026-12-06
