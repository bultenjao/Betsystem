import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def test_webb_visar_bara_dashboarden(tmp_path):
    import webb
    srv = ThreadingHTTPServer(("127.0.0.1", 0), webb.make_handler(tmp_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/") as r:
            assert r.status == 200 and "felodds" in r.read().decode()
        for path in ("/.env", "/data/felodds.db", "/README.md", "/%2e%2e/.env"):
            try:
                urllib.request.urlopen(base + path)
                raise AssertionError(f"{path} borde inte gå att nå")
            except urllib.error.HTTPError as e:
                assert e.code == 404
    finally:
        srv.shutdown()
