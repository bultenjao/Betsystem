"""Engångstest av apifootball.com (plan avsnitt 34): ger gratisplanen pågående säsong och startelvor för Championship?

    python3 scripts/apifootball_com_test.py --utdata moln

Högst 8 anrop. Nyckeln läses från miljövariabeln APIFOOTBALL_KEY (hemlighet i GitHub). Den skrivs aldrig ut och
sparas aldrig. Resultatet (utan nyckel) sparas i data/apifootball_com_test.json. Obs: en annan tjänst än
API-Football (api-sports.io), som testas av scripts/apifotboll_test.py.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAS = "https://apiv3.apifootball.com/"


def anropa(key: str, oppna=urllib.request.urlopen, **par):
    """Svaret som Python-objekt, eller {"fel": text}. Nyckeln ligger i adressen och får aldrig hamna i en utskrift."""
    url = BAS + "?" + urllib.parse.urlencode({**par, "APIkey": key})
    try:
        with oppna(urllib.request.Request(url, headers={"User-Agent": "betsystem-privat-analys/1.0"}), timeout=30) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"fel": f"HTTP {e.code}"}
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:   # även avbruten läsning
        return {"fel": type(e).__name__}
    if isinstance(d, dict) and ("error" in d or "message" in d):
        return {"fel": str(d.get("message") or d.get("error")).replace(key, "***")[:200]}
    return d


def _startelva(ev: dict) -> int:
    lu = ev.get("lineup") or {}
    return sum(len((lu.get(s) or {}).get("starting_lineups") or []) for s in ("home", "away"))


def sammanfatta_matcher(ev: list, nu: datetime) -> dict:
    spelade = [e for e in ev if str(e.get("match_status", "")).lower() in ("finished", "after pen.", "after et")]
    kommande = [e for e in ev if e.get("match_status") in ("", None) and str(e.get("match_date", "")) >= nu.strftime("%Y-%m-%d")]
    med_elva = [e for e in spelade if _startelva(e) >= 22]
    med_stat = [e for e in spelade if e.get("statistics")]
    ex = spelade[-1] if spelade else (ev[0] if ev else {})
    return dict(matcher=len(ev), spelade=len(spelade), kommande=len(kommande), med_startelva=len(med_elva), med_statistik=len(med_stat),
                kommande_med_startelva=sum(_startelva(e) >= 22 for e in kommande),
                exempel=dict(datum=ex.get("match_date"), match=f"{ex.get('match_hometeam_name')} - {ex.get('match_awayteam_name')}",
                             startelva=_startelva(ex),
                             statistik=[s.get("type") for s in (ex.get("statistics") or [])][:12],
                             falt=sorted(ex.keys())[:60]) if ex else None)


def main(argv=None, oppna=urllib.request.urlopen) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--utdata", default=str(ROOT))
    a = ap.parse_args(argv)
    key = os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not key:
        print("APIFOOTBALL_KEY saknas (lägg den som hemlighet i GitHub: Settings → Secrets and variables → Actions).")
        return 1
    nu = datetime.now(timezone.utc)
    ut = dict(tid=nu.isoformat(timespec="minutes"), kalla="apifootball.com", steg=[])
    ligor = anropa(key, oppna, action="get_leagues")
    if isinstance(ligor, dict):
        ut["steg"].append(dict(steg="ligor", fel=ligor.get("fel")))
    else:
        namn = [f"{x.get('country_name')}: {x.get('league_name')} ({x.get('league_season')})" for x in ligor]
        ch = [x for x in ligor if x.get("country_name") == "England" and "championship" in str(x.get("league_name", "")).lower()]
        ut["steg"].append(dict(steg="ligor", antal=len(ligor), ligor=namn[:40],
                               championship=[dict(id=x.get("league_id"), namn=x.get("league_name"), sasong=x.get("league_season")) for x in ch]))
        # Championship ska ingå i gratisplanen; La Liga och Ligue 1 prövas för att se om de också släpps igenom
        andra = {"La Liga": ("Spain", "la liga"), "Ligue 1": ("France", "ligue 1")}
        valda = [("Championship", ch[0]["league_id"])] if ch else []
        for namn_, (land, ord_) in andra.items():
            traff = [x for x in ligor if x.get("country_name") == land and str(x.get("league_name", "")).lower() == ord_]
            if traff:
                valda.append((namn_, traff[0]["league_id"]))
        for namn_, lid in valda:
            ev = anropa(key, oppna, action="get_events", league_id=lid,
                        **{"from": (nu - timedelta(days=8)).strftime("%Y-%m-%d"), "to": (nu + timedelta(days=3)).strftime("%Y-%m-%d")})
            ut["steg"].append(dict(steg="matcher", liga=namn_, fel=ev.get("fel")) if isinstance(ev, dict)
                              else dict(steg="matcher", liga=namn_, **sammanfatta_matcher(ev, nu)))
        # hur långt bakåt finns startelvor? En vecka i september för några äldre säsonger (Championship)
        if ch:
            for ar in (2019, 2021, 2023, 2025):
                ev = anropa(key, oppna, action="get_events", league_id=ch[0]["league_id"],
                            **{"from": f"{ar}-09-10", "to": f"{ar}-09-24"})
                ut["steg"].append(dict(steg="historik", ar=ar, fel=ev.get("fel")) if isinstance(ev, dict)
                                  else dict(steg="historik", ar=ar, **{k: v for k, v in sammanfatta_matcher(ev, nu).items()
                                                                       if k != "exempel"}))
    mapp = Path(a.utdata) / "data"
    mapp.mkdir(parents=True, exist_ok=True)
    text = json.dumps(ut, ensure_ascii=False, indent=1)
    assert key not in text, "nyckeln får aldrig sparas"
    (mapp / "apifootball_com_test.json").write_text(text, encoding="utf-8")
    print(text[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
