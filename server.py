"""Liten webbserver med lösenord för dashboarden (Render Web Service, grenen `dashboard`).

Filen läggs bredvid index.html på grenen `dashboard` och körs med `python3 server.py`. Bara standardbiblioteket.

Miljövariabler (sätts i Render under Environment, aldrig i kod):
    LOSENORD        lösenordet för att logga in
    SESSION_SECRET  lång slumpad hemlighet som signerar inloggningskakan (Render: "Generate")
    PORT            sätts av Render

Saknas LOSENORD eller SESSION_SECRET visas ingenting (servern stänger hellre än öppnar).
"""
from __future__ import annotations

import hashlib
import hmac
import html
import os
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KATALOG = Path(__file__).resolve().parent
KAKA = "betsystem_session"
GILTIG_SEK = 30 * 24 * 3600          # inloggningen gäller 30 dagar
FONSTER_SEK = 15 * 60                # misslyckade försök räknas per 15 minuter
MAX_FEL_PER_IP = 8
MAX_FEL_TOTALT = 50
MAX_KROPP = 4096

_lock = threading.Lock()
_fel: dict[str, list[float]] = {}

SAKERHET = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "Cache-Control": "no-store",
}
# den egna Cloudflare-tjänsten för livesiffror (repovariabeln LIVE_URL), om den finns
_LIVE = (lambda u: f" {u}" if re.fullmatch(r"https://[A-Za-z0-9.-]+", u) else "")(
    "/".join(os.environ.get("LIVE_URL", "").strip().split("/")[:3]))
CSP_DASHBOARD = (f"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; "
                 f"font-src https://fonts.gstatic.com; img-src 'self' data: https://assets.nhle.com https://apiv3.apifootball.com; connect-src 'self'{_LIVE}; form-action 'self'; "
                 "worker-src 'self'; manifest-src 'self'; frame-ancestors 'none'; base-uri 'none'")
# Filer som gör sidan installerbar på hemskärmen. De innehåller inga uppgifter och visas utan inloggning.
OPPNA_FILER = {"/manifest.webmanifest": "application/manifest+json", "/sw.js": "text/javascript; charset=utf-8",
               "/ikon-180.png": "image/png", "/ikon-192.png": "image/png", "/ikon-512.png": "image/png"}
CSP_LOGIN = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"


def _installningar() -> tuple[str, str] | None:
    pw, sec = os.environ.get("LOSENORD", ""), os.environ.get("SESSION_SECRET", "")
    if not pw or len(sec) < 16:
        return None
    return pw, sec


def _nyckel(pw: str, sec: str) -> bytes:
    # lösenordet ingår i nyckeln: byts lösenordet blir alla gamla inloggningar ogiltiga
    return hashlib.sha256(sec.encode() + b"|" + hashlib.sha256(pw.encode()).digest()).digest()


def skapa_token(pw: str, sec: str, nu: float | None = None) -> str:
    exp = int((nu if nu is not None else time.time()) + GILTIG_SEK)
    data = f"{exp}.{secrets.token_urlsafe(12)}"
    sig = hmac.new(_nyckel(pw, sec), data.encode(), hashlib.sha256).hexdigest()
    return f"{data}.{sig}"


def giltig_token(token: str, pw: str, sec: str, nu: float | None = None) -> bool:
    try:
        exp_s, nonce, sig = token.split(".")
        exp = int(exp_s)
    except (ValueError, AttributeError):
        return False
    vant = hmac.new(_nyckel(pw, sec), f"{exp_s}.{nonce}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(vant, sig) and exp > (nu if nu is not None else time.time())


def ratt_losenord(forsok: str, pw: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(forsok.encode()).digest(), hashlib.sha256(pw.encode()).digest())


def sparrad(ip: str, nu: float | None = None) -> bool:
    nu = nu if nu is not None else time.time()
    with _lock:
        for k in list(_fel):
            _fel[k] = [t for t in _fel[k] if nu - t < FONSTER_SEK]
            if not _fel[k]:
                del _fel[k]
        totalt = sum(len(v) for v in _fel.values())
        return len(_fel.get(ip, [])) >= MAX_FEL_PER_IP or totalt >= MAX_FEL_TOTALT


def registrera_fel(ip: str, nu: float | None = None):
    with _lock:
        _fel.setdefault(ip, []).append(nu if nu is not None else time.time())


def inloggningssida(fel: str = "") -> bytes:
    meddelande = f"<p class='fel'>{html.escape(fel)}</p>" if fel else ""
    return f"""<!DOCTYPE html><html lang="sv"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">
<title>Betsystem</title><style>
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0f14;
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:#e6edf3}}
form{{width:min(360px,90vw);background:#121821;border:1px solid #1f2a37;border-radius:20px;padding:32px;
box-shadow:0 20px 60px rgba(0,0,0,.45)}}
.logo{{width:44px;height:44px;border-radius:12px;background:linear-gradient(135deg,#22c55e,#facc15);margin-bottom:18px}}
h1{{font-size:22px;margin:0 0 4px}}p{{margin:0 0 22px;color:#8b98a5;font-size:14px}}
input{{width:100%;padding:14px 16px;border-radius:12px;border:1px solid #2a3746;background:#0b0f14;color:#e6edf3;
font-size:16px;outline:none}}input:focus{{border-color:#22c55e}}
button{{width:100%;margin-top:14px;padding:14px;border:0;border-radius:12px;background:#22c55e;color:#04140a;
font-weight:700;font-size:16px;cursor:pointer}}.fel{{color:#f87171;margin:12px 0 0;font-size:14px}}
</style></head><body><form method="post" action="/login"><div class="logo"></div><h1>Betsystem</h1>
<p>Logga in för att se dashboarden.</p>
<input type="password" name="losenord" placeholder="Lösenord" autocomplete="current-password" required autofocus>
<button type="submit">Logga in</button>{meddelande}</form></body></html>""".encode()


class Hanterare(BaseHTTPRequestHandler):
    server_version = "Betsystem"
    sys_version = ""

    def log_message(self, fmt, *args):   # loggar aldrig formulärdata eller kakor
        pass

    def _ip(self) -> str:
        # sista posten läggs till av Renders egen proxy; den första kan besökaren själv hitta på
        fwd = self.headers.get("X-Forwarded-For", "")
        return fwd.split(",")[-1].strip() if fwd else self.client_address[0]

    def _svara(self, kod: int, kropp: bytes, typ: str = "text/html; charset=utf-8", csp: str = CSP_LOGIN,
               extra: dict | None = None):
        self.send_response(kod)
        for k, v in {**SAKERHET, "Content-Security-Policy": csp, "Content-Type": typ, **(extra or {})}.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(kropp)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(kropp)

    def _inloggad(self, inst) -> bool:
        for del_ in self.headers.get("Cookie", "").split(";"):
            namn, _, varde = del_.strip().partition("=")
            if namn == KAKA and giltig_token(varde, *inst):
                return True
        return False

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        vag = urllib.parse.urlsplit(self.path).path
        if vag == "/healthz":
            return self._svara(200, b"ok", "text/plain; charset=utf-8")
        if vag in OPPNA_FILER:
            fil = KATALOG / vag.lstrip("/")
            if not fil.is_file():
                return self._svara(404, b"Finns inte", "text/plain; charset=utf-8")
            # rubriken på /sw.js styr skriptets egna hämtningar: de måste få gå till den egna sidan
            csp = "default-src 'none'; connect-src 'self'" if vag == "/sw.js" else CSP_LOGIN
            return self._svara(200, fil.read_bytes(), OPPNA_FILER[vag], csp=csp)
        inst = _installningar()
        if inst is None:
            return self._svara(503, "Servern saknar LOSENORD eller SESSION_SECRET.".encode(), "text/plain; charset=utf-8")
        if vag == "/logout":
            return self._svara(303, b"", extra={"Location": "/login",
                                                "Set-Cookie": f"{KAKA}=; Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax"})
        if vag == "/spelare.json":      # spelarstatistiken i fliken Lag (2026-12-15), bara inloggad
            if not self._inloggad(inst):
                return self._svara(401, b"Logga in", "text/plain; charset=utf-8")
            fil = KATALOG / "spelare.json"
            if not fil.is_file():
                return self._svara(404, b"Finns inte", "text/plain; charset=utf-8")
            return self._svara(200, fil.read_bytes(), "application/json; charset=utf-8", csp=CSP_LOGIN)
        if vag not in ("/", "/index.html", "/login"):
            return self._svara(404, b"Finns inte", "text/plain; charset=utf-8")
        if not self._inloggad(inst):
            return self._svara(200, inloggningssida())
        if vag == "/login":
            return self._svara(303, b"", extra={"Location": "/"})
        sida = KATALOG / "index.html"
        if not sida.exists():
            return self._svara(503, "Dashboarden är inte skapad än.".encode(), "text/plain; charset=utf-8")
        return self._svara(200, sida.read_bytes(), csp=CSP_DASHBOARD)

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path != "/login":
            return self._svara(404, b"Finns inte", "text/plain; charset=utf-8")
        inst = _installningar()
        if inst is None:
            return self._svara(503, "Servern saknar LOSENORD eller SESSION_SECRET.".encode(), "text/plain; charset=utf-8")
        ip = self._ip()
        if sparrad(ip):
            return self._svara(429, inloggningssida("För många försök. Vänta 15 minuter."))
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if n < 0 or n > MAX_KROPP:
            return self._svara(413, b"For stor", "text/plain; charset=utf-8")
        falt = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
        forsok = (falt.get("losenord") or [""])[0]
        if not ratt_losenord(forsok, inst[0]):
            registrera_fel(ip)
            time.sleep(0.5)
            return self._svara(401, inloggningssida("Fel lösenord."))
        kaka = f"{KAKA}={skapa_token(*inst)}; Max-Age={GILTIG_SEK}; Path=/; HttpOnly; Secure; SameSite=Lax"
        return self._svara(303, b"", extra={"Location": "/", "Set-Cookie": kaka})


def main():
    port = int(os.environ.get("PORT", "10000"))
    if _installningar() is None:
        print("Varning: LOSENORD eller SESSION_SECRET saknas; servern visar ingenting förrän de är satta.")
    print(f"Betsystem lyssnar på port {port}")
    ThreadingHTTPServer(("0.0.0.0", port), Hanterare).serve_forever()


if __name__ == "__main__":
    main()
