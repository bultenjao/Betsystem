"""Framåtriktad mätning: flaggregister, stängningsodds från ögonblicksbilder och CLV.

Varje flaggat spel skrivs till ett register INNAN matchen spelas (förregistrering).
Stängningsoddset är det senaste ögonblicksbilden före nedsläpp; dess marginal tas bort
per marknad (Shin) och ger marknadens slutliga sannolikhet. CLV = tagna odds × den sannolikheten − 1.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .evaluate import bootstrap_ci, roi_summary
from .odds import devig

LEDGER_COLS = ["registrerad", "event_id", "offer_id", "match", "marknad", "val", "deltagare", "linje", "utfallstyp",
               "odds", "p", "se", "ev", "niva", "start", "familj", "marknadslinje"]


def flagg_nyckel(r: dict) -> str:
    """Identitet för ett flaggat utfall: marknad (offer_id), utfallstyp, deltagare och linje."""
    linje = r.get("linje")
    try:
        linje = "" if linje is None or pd.isna(linje) else f"{float(linje):g}"
    except (TypeError, ValueError):
        linje = str(linje)
    delt = r.get("deltagare")
    delt = "" if delt is None or (isinstance(delt, float) and pd.isna(delt)) else str(delt)
    oid = r.get("offer_id")
    try:
        oid = str(int(float(oid)))
    except (TypeError, ValueError):
        oid = str(oid)
    return f"{oid}|{r.get('utfallstyp')}|{delt}|{linje}"


def register_flags(path: str | Path, rows: list[dict]) -> Path:
    """Lägger till flaggor i registret. Ett äldre register med färre kolumner skrivs om med de nya."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    df = pd.DataFrame([{**{c: r.get(c) for c in LEDGER_COLS}, "registrerad": now} for r in rows], columns=LEDGER_COLS)
    if path.exists():
        old = pd.read_csv(path)
        # samma utfall registreras bara en gång (första gången det flaggades), även om analysen körs om
        finns = {flagg_nyckel(r) for r in old.to_dict("records")}
        df = df[[flagg_nyckel(r) not in finns for r in df.to_dict("records")]]
        if df.empty:
            return path
        if list(old.columns) != LEDGER_COLS:
            pd.concat([old.reindex(columns=LEDGER_COLS), df]).to_csv(path, index=False)
            return path
    df.to_csv(path, mode="a", header=not path.exists(), index=False)
    return path


def closing_fair_probs(snapshots: pd.DataFrame) -> pd.DataFrame:
    """En rad per utfall med stängningsodds och avmarginaliserad sannolikhet.

    snapshots: rader från ingest.save_snapshot (kolumner offer_id, utfallstyp, deltagare, linje, odds, hamtad, start).
    """
    s = snapshots.copy()
    s["hamtad"] = pd.to_datetime(s["hamtad"], utc=True)
    s["start"] = pd.to_datetime(s["start"], utc=True)
    s = s[s["hamtad"] <= s["start"]]
    if s.empty:
        return pd.DataFrame()
    last = s.loc[s.groupby("offer_id")["hamtad"].transform("max") == s["hamtad"]].copy()
    out = []
    for oid, g in last.groupby("offer_id"):
        g = g.drop_duplicates(["utfallstyp", "deltagare", "linje"])
        if len(g) < 2:
            continue  # ensidig marknad (t.ex. målskytt Ja) kan inte avmarginaliseras säkert
        implied = float((1 / g["odds"]).sum())
        if not 1.0 <= implied <= 1.5:
            continue  # utfallen utesluter inte varandra (t.ex. dubbelchans, summa ~2) eller saknar marginal
        try:
            p = devig(g["odds"].to_numpy(), "shin")
        except ValueError:
            continue
        g = g.assign(stangning_odds=g["odds"], stangning_p=p)
        out.append(g[["offer_id", "utfallstyp", "deltagare", "linje", "stangning_odds", "stangning_p", "hamtad"]])
    return pd.concat(out) if out else pd.DataFrame()


def ledger_clv(ledger: pd.DataFrame, closing: pd.DataFrame) -> pd.DataFrame:
    if ledger.empty or closing.empty:
        return pd.DataFrame()
    key = ["offer_id", "utfallstyp", "deltagare", "linje"]
    L = ledger.copy()
    for k in ("deltagare",):
        L[k] = L[k].fillna("")
        closing = closing.assign(**{k: closing[k].fillna("")})
    # samma typ på båda sidor: ett spel utan linje (None) gjorde kolumnen till object och kraschade sammanslagningen,
    # så att kvällens uppladdning aldrig sparades (2026-12-13)
    for k in ("offer_id", "linje"):
        L[k] = pd.to_numeric(L[k], errors="coerce")
        closing = closing.assign(**{k: pd.to_numeric(closing[k], errors="coerce")})
    for k in ("utfallstyp",):
        L[k] = L[k].astype(str)
        closing = closing.assign(**{k: closing[k].astype(str)})
    m = L.merge(closing, on=key, how="inner")
    m["clv"] = m["odds"] * m["stangning_p"] - 1
    return m


def summarize(ledger_with_clv: pd.DataFrame, results: pd.Series | None = None) -> dict:
    out = {"antal_flaggor": int(len(ledger_with_clv))}
    if len(ledger_with_clv):
        c, lo, hi = bootstrap_ci(ledger_with_clv["clv"].to_numpy())
        out.update(clv=c, clv_ki=(lo, hi))
    if results is not None and len(results):
        out["roi"] = roi_summary(ledger_with_clv.loc[results.index, "odds"], results)
    return out
