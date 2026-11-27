"""Hjälpskript i chatten: plockar matcher ur sparade webbläsarsvar från NHL:s statistik-API (även avklippta)."""
import json, sys
from pathlib import Path
STORE = Path(__file__).resolve().parents[1] / "data" / "raw" / "nhl_games_stats.json"
def parse(path):
    raw = Path(path).read_text()
    try:
        items = json.loads(raw)
        texts = [it.get("text", "") for it in items] if isinstance(items, list) else [raw]
    except Exception:
        texts = [raw]
    out = []
    for t in texts:
        k = 0
        while True:
            k = t.find('{"data":[', k)
            if k < 0: break
            out += _scan(t[k + 9:]); k += 9
    return out
def _scan(s):
    dec = json.JSONDecoder(); i = 0; out = []
    while i < len(s):
        try:
            o, j = dec.raw_decode(s, i)
        except Exception:
            break
        out.append(o); i = j
        while i < len(s) and s[i] in ", ": i += 1
    return out
rows = json.loads(STORE.read_text()) if STORE.exists() else []
ids = {r["id"] for r in rows}
new = [g for p in sys.argv[1:] for g in parse(p) if g["id"] not in ids]
rows += new
STORE.write_text(json.dumps(rows))
by = {}
for r in rows: by.setdefault(r["season"], []).append(r["gameDate"])
print(f"nya {len(new)}, totalt {len(rows)}; " + "; ".join(f"{s}: {len(d)} st, sista {max(d)}" for s, d in sorted(by.items())))
