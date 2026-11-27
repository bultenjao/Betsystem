"""Dashboarden som en webbsida på din egen dator: http://localhost:8765

    python3 scripts/webb.py              # öppnar sidan i webbläsaren; Ctrl+C stänger
    python3 scripts/webb.py --lan        # även nåbar från mobilen på samma wifi (se varning nedan)

Sidan byggs om från dina datafiler varje gång du laddar den, så den visar alltid senaste läget.
Servern visar BARA dashboarden; inga andra filer i repot (t.ex. .env med nyckeln) går att nå.
"""
from __future__ import annotations

import argparse
import socket
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import dashboard  # noqa: E402

PORT = 8765


def make_handler(user_dir: Path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path.split("?")[0] not in ("/", "/dashboard", "/index.html"):
                self.send_error(404, "Bara dashboarden finns här")
                return
            try:
                body = dashboard.build(ROOT, user_dir=user_dir).encode("utf-8")
                code = 200
            except Exception as e:  # visa felet på sidan i stället för att servern dör
                body = (f"<!DOCTYPE html><meta charset='utf-8'><h1>Dashboarden kunde inte byggas</h1>"
                        f"<pre>{type(e).__name__}: {e}</pre>").encode("utf-8")
                code = 500
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            pass
    return Handler


def lokal_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "datorns-ip"
    finally:
        s.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--lan", action="store_true", help="lyssna på hela det lokala nätverket (mobil på samma wifi)")
    ap.add_argument("--utdata", help="mapp med data/ (standard: repot)")
    ap.add_argument("--ingen-webblasare", action="store_true")
    a = ap.parse_args(argv)
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    srv = ThreadingHTTPServer((host, a.port), make_handler(Path(a.utdata) if a.utdata else ROOT))
    url = f"http://localhost:{a.port}"
    print(f"Dashboarden: {url}  (Ctrl+C stänger)")
    if a.lan:
        print(f"Från mobilen på samma wifi: http://{lokal_ip()}:{a.port}")
        print("Obs: alla på samma nätverk kan då se sidan. Använd bara på ditt eget wifi hemma.")
    if not a.ingen_webblasare:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStängd.")


if __name__ == "__main__":
    main()
