"""Hela dagliga flödet i molnet (GitHub Actions), utan att din dator behöver vara igång.

    python3 scripts/moln.py analys       # morgon: hämta data, analysera (ersätter tidigare spel samma dag), avgör
    python3 scripts/moln.py uppdatering  # kväll: ny analys med färska odds; ersätter dagens spel
    python3 scripts/moln.py skanning     # under dygnet: logga jämförelser och uppdatera CLV (inga nya spel)
    python3 scripts/moln.py fotboll      # fotboll: dagens spel i tre ligor (fotbollsskanning: logga och mät CLV)
    python3 scripts/moln.py eftersyn     # reserv: kör analysen/uppdateringen om GitHub hoppat över den (annars inget)

1. Återställer läget (databas, spelbok, sparade hämtningar) från grenen `data`.
2. Analys: hämtar NHL-data och MoneyPucks filer för pågående säsong och kör scripts/dagens.py.
   Skanning: kör scripts/dagens.py --skanning (hämtar ingen NHL-data, använder senaste modellanalysen).
3. Lägger dashboarden på grenen `dashboard` (index.html, som Render visar) och läget på grenen `data`.

Nyckeln läses från miljövariabeln ODDS_API_KEY (en krypterad hemlighet i GitHub) och skrivs aldrig ut.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds.publicera import commit_dashboard, commit_katalog, push  # noqa: E402

LAGE = ROOT / "moln"


def aterstall(lage: Path, gren: str = "data", root: Path = ROOT) -> bool:
    """Packar upp grenens innehåll i lage/. False om grenen inte finns än (första körningen)."""
    lage.mkdir(parents=True, exist_ok=True)
    ref = f"refs/remotes/origin/{gren}"
    if subprocess.run(["git", "rev-parse", "-q", "--verify", ref], cwd=root, capture_output=True).returncode != 0:
        return False
    tar = subprocess.run(["git", "archive", "--format=tar", ref], cwd=root, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(lage, filter="data")
    return True


def sasong(now: datetime) -> tuple[str, str]:
    """(NHL-säsong, MoneyPuck-år) för pågående säsong: säsongen börjar i september/oktober."""
    y = now.year if now.month >= 9 else now.year - 1
    return f"{y}{y + 1}", str(y)


def spara_repo(lage: Path):
    """Repots namn (för uppladdningslänken till inkorgen på dashboarden)."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if repo:
        (lage / "data").mkdir(parents=True, exist_ok=True)
        (lage / "data" / "repo.txt").write_text(repo, encoding="utf-8")


BACKUP_DAGAR = 10


def sakerhetskopia(root: Path, now: datetime | None = None):
    """En kopia per dygn av grenen data som backup/ÅÅÅÅ-MM-DD (data saknar historik). Äldre kopior tas bort.

    Återställning: git fetch origin backup/<datum> && git push --force-with-lease origin FETCH_HEAD:refs/heads/data
    """
    now = now or datetime.now(timezone.utc)
    idag = now.strftime("%Y-%m-%d")
    r = subprocess.run(["git", "ls-remote", "--heads", "origin", "backup/*"], cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        return
    finns = sorted(rad.split("refs/heads/")[-1] for rad in r.stdout.splitlines() if "refs/heads/backup/" in rad)
    if f"backup/{idag}" not in finns:
        p = subprocess.run(["git", "push", "-q", "origin", f"refs/heads/data:refs/heads/backup/{idag}"], cwd=root,
                           capture_output=True, text=True)
        print(f"Säkerhetskopia backup/{idag} " + ("sparad." if p.returncode == 0 else "kunde inte sparas."))
    grans = (now - timedelta(days=BACKUP_DAGAR)).strftime("%Y-%m-%d")
    for g in finns:
        if g.split("/")[-1] < grans:
            subprocess.run(["git", "push", "-q", "origin", "--delete", g], cwd=root, capture_output=True, text=True)


def databaser_hela(lage: Path) -> bool:
    """Kontrollerar databaserna innan läget sparas, så att en trasig fil aldrig skriver över en hel."""
    import sqlite3
    for f in sorted((lage / "data").glob("*.db")):
        try:
            con = sqlite3.connect(f)
            ok = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            con.close()
        except sqlite3.Error:
            ok = False
        if not ok:
            print(f"Databasen {f.name} är skadad. Läget sparas inte; förra läget ligger kvar på grenen data.")
            return False
    return True


def publicera_lage(root: Path, lage: Path):
    # läget först: ett fel när dashboarden laddas upp får aldrig kosta körningens data
    if not databaser_hela(lage):
        raise RuntimeError("skadad databas")
    if commit_katalog(root, lage, "data", historik=False):
        try:
            push(root, "data")
        except Exception:      # grenen har ändrats av en annan körning: hämta läget och försök en gång till
            subprocess.run(["git", "fetch", "-q", "origin", "data"], cwd=root, capture_output=True)
            push(root, "data")
        print("Läget sparat på grenen data.")
        try:
            sakerhetskopia(root)
        except Exception as e:
            print(f"Säkerhetskopian misslyckades ({type(e).__name__}).")
    html = lage / "rapporter" / "dashboard.html"
    if html.exists():   # grenarna sparas utan historik så att repot inte växer
        from felodds.publicera import webbfiler
        try:
            extra = webbfiler(root)
            if (lage / "data" / "nhl_spelare.json").exists():   # spelarstatistiken hämtas av sidan när fliken öppnas
                extra["spelare.json"] = lage / "data" / "nhl_spelare.json"
            c = commit_dashboard(root, html, extra=extra or None, historik=False)
            if c:
                push(root, "dashboard")
                print(f"Dashboarden uppdaterad på grenen dashboard ({c[:7]}).")
        except (RuntimeError, subprocess.CalledProcessError) as e:
            print(f"Dashboarden kunde inte laddas upp ({str(e)[:120]}); läget är sparat och nästa körning försöker igen.")


def forfallet_lage(lage: Path, now: datetime) -> str | None:
    """Analys (06:30 UTC) eller uppdatering (17:00 UTC) som borde ha körts i dag men inte har gjort det.

    GitHub behåller bara en väntande körning åt gången, så en schemalagd körning kan trängas undan av en
    uppladdning till inkorgen. Nästa körning, vilken den än är, tar då över.
    """
    import sqlite3
    senaste = None
    db = lage / "data" / "felodds.db"
    if db.exists():
        con = sqlite3.connect(db)
        try:
            r = con.execute("SELECT hamtad FROM hamtningar WHERE syfte = 'analys' ORDER BY id DESC LIMIT 1").fetchone()
        except sqlite3.Error:
            r = None
        finally:
            con.close()
        if r and r[0]:
            try:
                senaste = datetime.fromisoformat(r[0])
            except ValueError:
                senaste = None
    for h, m, namn in ((17, 0, "uppdatering"), (6, 30, "analys")):
        t = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if now >= t and (senaste is None or senaste < t):
            return namn
    return None


def tom_inkorg(root: Path, res: dict):
    """Tar bort de lästa filerna från inkorg/ på main, så att de inte behandlas igen."""
    if not res.get("behandlade"):
        return
    if os.environ.get("GITHUB_ACTIONS") and os.environ.get("GITHUB_REF") != "refs/heads/main":
        print("Inkorgen töms bara när körningen gäller main.")   # en annan gren får aldrig skickas till main
        return
    namn = [str(p.relative_to(root)) for p in res["behandlade"]]
    r = subprocess.run(["git", "rm", "-q", "--"] + namn, cwd=root, capture_output=True, text=True)
    if r.returncode == 0:
        subprocess.run(["git", "commit", "-q", "-m", "inkorg: behandlad"], cwd=root, capture_output=True)
        p = subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=root, capture_output=True, text=True)
        ok = p.returncode == 0 or _tom_ovanpa_main(root, namn)     # main har rört sig: ta bort filerna ovanpå det nya main
        print("Inkorgen tömd." if ok else "Inkorgen kunde inte tömmas (töms vid nästa körning).")


def _tom_ovanpa_main(root: Path, namn: list[str]) -> bool:
    """Tar bort filerna i en ny commit ovanpå det aktuella main, utan att röra arbetskatalogen. Tre försök."""
    import tempfile
    for _ in range(3):
        if subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=root, capture_output=True).returncode != 0:
            continue
        with tempfile.TemporaryDirectory() as td:
            env = {**os.environ, "GIT_INDEX_FILE": str(Path(td) / "index")}
            g = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, text=True, env=env)   # noqa: E731
            if g("read-tree", "FETCH_HEAD").returncode != 0:
                continue
            g("rm", "--cached", "-q", "--ignore-unmatch", "--", *namn)
            tree, bas = g("write-tree").stdout.strip(), g("rev-parse", "FETCH_HEAD").stdout.strip()
            if tree and tree == g("rev-parse", "FETCH_HEAD^{tree}").stdout.strip():
                return True                                  # filerna är redan borta
            c = g("commit-tree", tree, "-p", bas, "-m", "inkorg: behandlad").stdout.strip()
            if c and g("push", "-q", "origin", f"{c}:refs/heads/main").returncode == 0:
                return True
    return False


SPARAD_DAGAR = 3        # äldre sparad NHL-data används inte


SPELARSASONGER = 3      # så många säsonger spelarloggar modellerna för spelare och lagens skott är prövade på


def spelarsasonger(y: str | int) -> list[str]:
    return [str(int(y) - i) for i in reversed(range(SPELARSASONGER))]


def saknade_spelarfiler(raw: Path, y: str | int | None = None) -> list[str]:
    """Spelarfiler som modellerna är prövade med men som saknas. Då analyseras inte NHL-filerna: siffrorna blir andra än
    de prövade (2026-12-30: molnet hade bara årets fil sedan starten, och chanserna skilde i snitt fyra procentenheter)."""
    y = y or sasong(datetime.now(timezone.utc))[1]
    return [f"skaters_{a}.zip" for a in spelarsasonger(y) if not (Path(raw) / "moneypuck" / f"skaters_{a}.zip").exists()]


def har_sparad_nhl_data(root: Path) -> bool:
    """Finns NHL-data från en tidigare körning (GitHubs cache, plan avsnitt 52)? Då kan Unibet-filerna analyseras ändå."""
    raw = Path(root) / "data" / "raw"
    return (raw / "moneypuck").is_dir() and any(raw.glob("nhl_games_*.json")) and not nhl_data_gammal(raw)


def nhl_data_gammal(raw: Path, idag=None) -> bool:
    """Är den sparade NHL-datan mer än SPARAD_DAGAR gammal: saknas resultat i flera matcher som borde vara spelade?

    Cachen i GitHub bar med sig en kopia från 3 december i nästan fyra veckor (2026-12-30): nyckeln var dagens datum,
    så dagens första körning sparade den gamla kopian och de färska kunde inte skriva över den. Med en så gammal kopia
    ska filerna vänta på nästa körning i stället för att analyseras."""
    from datetime import timedelta
    f = sorted(Path(raw).glob("nhl_games_2*.json"))
    try:
        rader = json.loads(f[-1].read_text(encoding="utf-8")) if f else []
    except (OSError, ValueError):
        return True
    grans = ((idag or datetime.now(timezone.utc).date()) - timedelta(days=SPARAD_DAGAR)).isoformat()
    saknas = [r for r in rader if r.get("gameScheduleStateId", 1) == 1 and r.get("gameStateId") not in (6, 7)
              and str(r.get("gameDate") or "9999") < grans]
    return len(saknas) >= 3          # enstaka uppskjutna matcher räknas inte


def _markera_ny_nhl_data():
    """Säger till arbetsflödet att data/raw är nyhämtad och ska sparas i GitHubs cache (steget "Spara NHL-datan")."""
    ut = os.environ.get("GITHUB_OUTPUT")
    if ut:
        with open(ut, "a", encoding="utf-8") as fil:
            fil.write("nhl=ja\n")


def hamta_nhl_data(root: Path = ROOT, lage: Path = LAGE):
    import hamta_nhl
    s, y = sasong(datetime.now(timezone.utc))
    a0 = int(s[:4])
    flytta_nhl_loggar(lage / "data", Path(root) / "data" / "raw")
    status = dict(start=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        # tre säsonger av båda: modellerna är prövade på tre säsongers spelarloggar (2026-12-30: molnet hade bara årets)
        hamta_nhl.main([f"{a0 - 2}{a0 - 1}", f"{a0 - 1}{a0}", s, "--moneypuck-ar", *spelarsasonger(y), "--forny"])
        status["ok"] = True
        status["steg"] = dict(hamta_nhl.STEG)
        _markera_ny_nhl_data()
    except BaseException as e:
        status["steg"] = dict(hamta_nhl.STEG)
        status.update(ok=False, fel=type(e).__name__)
        raise
    finally:
        flytta_nhl_loggar(Path(root) / "data" / "raw", lage / "data")
        try:
            nhl_status(Path(root) / "data" / "raw", s, y, status, lage / "data" / "nhl_hamtning_status.json")
        except Exception:
            pass


def nhl_status(raw: Path, s: str, y: str, status: dict, ut: Path):
    """Vad NHL-hämtningen gav (Claude når inte Actions-loggarna): senaste datum i varje källa, aldrig adresser eller nycklar."""
    import pandas as pd
    status["slut"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    g = raw / f"nhl_games_{s}.json"
    if g.exists():
        rows = json.loads(g.read_text())
        klara = [str(r.get("gameDate")) for r in rows if r.get("gameStateId") in (6, 7)]
        status["matcher_senaste"] = max(klara) if klara else None
        status["matcher_klara"] = len(klara)
    for namn, f, kol in (("moneypuck_utespelare", raw / "moneypuck" / f"skaters_{y}.zip", "gameDate"),
                         ("moneypuck_lag", raw / "moneypuck" / "all_teams.csv", "gameDate")):
        if f.exists():
            d = pd.read_csv(f, usecols=[kol])[kol]
            status[namn] = str(d.max())
            status[namn + "_andrad"] = datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    lf = raw / f"nhl_loggar_{y}.json"
    if lf.exists():
        m = json.loads(lf.read_text())["matcher"]
        status["nhl_loggar_matcher"] = len(m)
        status["nhl_loggar_senaste"] = max((v["datum"] for v in m.values()), default=None)
    from felodds import farskhet      # står någon källa still? (2026-12-17)
    fk = farskhet.kontroll(raw)
    status["farskhet"] = fk["kallor"]
    status["efter"] = fk["efter"]
    status["saknade_spelarfiler"] = saknade_spelarfiler(raw, y)
    if fk["efter"]:
        print("VARNING: datakällor som står still: " + ", ".join(fk["efter"]))
    ut.parent.mkdir(parents=True, exist_ok=True)
    ut.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")


def flytta_nhl_loggar(fran: Path, till: Path):
    """NHL-loggarna (felodds.nhl_loggar) sparas på grenen data, så att matcher bara hämtas en gång.
    Den större filen vinner, så att en äldre kopia aldrig skriver över en nyare."""
    import shutil
    till.mkdir(parents=True, exist_ok=True)
    for f in [*Path(fran).glob("nhl_loggar_*.json"), *Path(fran).glob("nhl_lagmatcher_*.json"),
              *Path(fran).glob("nhl_ppmal_*.jsonl.gz")]:
        mal = till / f.name
        if not mal.exists() or f.stat().st_size >= mal.stat().st_size:
            shutil.copyfile(f, mal)


def unibet_omgang(lage: Path, res: dict, tvinga: bool = False, now: datetime | None = None, hamta=None) -> bool:
    """Hämtar Unibets matchfiler om ett klockslag är dags (plan avsnitt 65) och lägger dem till inkorgens resultat.
    True om en omgång kördes. Ett fel stoppar aldrig körningen."""
    if hamta is None and os.environ.get("UNIBET_HAMTNING", "").strip().lower() != "ja":
        return False            # bara i molnet (dagens.yml); aldrig i tester eller vid lokal körning
    import tempfile
    import inkorg
    import unibet_hamta
    o = None
    try:
        with tempfile.TemporaryDirectory() as td:
            o = unibet_hamta.omgang(Path(td), lage / "data", now, tvinga, **({"hamta": hamta, "sov": lambda s: None} if hamta else {}))
            if o is None:
                return False
            r = inkorg.behandla(Path(td), lage, now, auto=True)
        for k in ("matchfiler", "fotbollsfiler"):
            res[k] = sorted(set(res.get(k) or []) | set(r[k]))
        res["avvisade"] = (res.get("avvisade") or []) + r["avvisade"]
        res["listor"] = res.get("listor", 0) + r["listor"]
        if res["matchfiler"]:
            res["datum"] = min(f.parent.name for f in res["matchfiler"])
        return True
    except Exception as e:
        print(f"Unibets matchfiler kunde inte hämtas ({type(e).__name__}: {str(e)[:120]}).")
        if o and o.get("status") == "ok":
            unibet_hamta.markera_fel(lage / "data", o["tid"])
        return False


LAGEN = ("analys", "uppdatering", "skanning", "spelartest", "inkorg", "eftersyn", "fotboll", "fotbollsskanning", "tat",
         "apitest", "lineuptest", "lineuphistorik", "notistest", "notisexempel", "nyanalys", "unibet")


ORDINARIE = {   # läge -> (databas, schemalagda tider i UTC) för körningar som kan trängas undan av en tät körning
    "skanning": ("felodds.db", ("16:00", "18:00", "19:30", "21:00", "22:00", "23:00", "23:45", "00:45", "01:45")),
    "fotbollsskanning": ("fotboll.db", ("17:30",)),
}
MISSAT_FONSTER_MIN = 40


def missat_ordinarie(lage: Path, now: datetime) -> str | None:
    """Ett ordinarie läge vars tid passerat de senaste 40 minuterna utan att någon hämtning gjorts sedan dess."""
    import sqlite3
    from datetime import timedelta
    for namn, (db, tider) in ORDINARIE.items():
        for t in tider:
            h, m = map(int, t.split(":"))
            plan = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if plan > now:
                plan -= timedelta(days=1)
            if now - plan > timedelta(minutes=MISSAT_FONSTER_MIN):
                continue
            senast, fil = None, lage / "data" / db
            if fil.exists():
                con = sqlite3.connect(fil)
                try:
                    senast = con.execute("SELECT MAX(hamtad) FROM hamtningar").fetchone()[0]
                except sqlite3.Error:
                    senast = None
                finally:
                    con.close()
            if not senast or datetime.fromisoformat(senast.replace("Z", "+00:00")) < plan:
                return namn
    return None


def tat_runda(lage: Path, now: datetime) -> tuple[bool, bool]:
    """(får en tät runda köras nu, har NHL en match inom några timmar). Plan avsnitt 26."""
    from datetime import timedelta
    from felodds import budget, oddsapi
    from felodds.fotboll import senaste_kvotlage
    senaste, kvar = senaste_kvotlage(lage / "data")
    ok, varfor = budget.tat_tillaten(kvar, senaste, now)
    print(f"Tät skanning: {'körs' if ok else 'körs inte'} ({varfor}).")
    if not ok:
        return False, False
    try:   # matchlistan är gratis
        nhl = any(now < datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00"))
                  <= now + timedelta(hours=budget.TAT_HORISONT_H) for e in oddsapi.events(oddsapi.load_key(ROOT)))
    except Exception as e:
        print(f"NHL:s matchlista kunde inte läsas ({type(e).__name__}); NHL hoppas över i den här rundan.")
        nhl = False
    if not nhl:
        print(f"NHL: ingen match inom {budget.TAT_HORISONT_H} timmar, inget anrop.")
    return True, nhl


def notisexempel(amne: str | None = None, oppna=None) -> int:
    """Skickar ett exempel på varje sorts notis, så att användaren ser hur de ser ut. Ändrar ingenting."""
    from felodds import fynd, notiser
    amne = amne if amne is not None else os.environ.get("NTFY_TOPIC", "").strip()
    if not fynd._giltigt_amne(amne):
        print("NTFY_TOPIC saknas eller är ogiltigt.")
        return 1
    ok = sum(fynd.skicka(amne, f"Exempel · {titel}", text, *([oppna] if oppna else []))
             for titel, text in notiser.exempel())
    print(f"{ok} exempelnotiser skickade.")
    return 0 if ok else 1


def notistest(amne: str | None = None, oppna=None, spara: Path | None = None) -> int:
    """Skickar en testnotis till ämnet i NTFY_TOPIC, oavsett tid på dygnet. Ämnet och nyckeln skrivs aldrig ut.

    Resultatet sparas (utan ämne) i data/notistest.json på grenen data, så att det går att läsa utan Actions-loggen.
    """
    from felodds import fynd
    amne = amne if amne is not None else os.environ.get("NTFY_TOPIC", "").strip()
    tid = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not fynd._giltigt_amne(amne):
        status = dict(tid=tid, ok=False, orsak="NTFY_TOPIC saknas eller är ogiltigt" if amne else "NTFY_TOPIC saknas")
        print(f"{status['orsak']} (20–64 tecken: bokstäver A–Z, siffror, _ och -). "
              "Lägg det som hemlighet i GitHub: Settings → Secrets and variables → Actions.")
    else:
        ok = fynd.skicka(amne, "Betsystem: testnotis", "Notiserna fungerar. Nya singlar, kombos, startelvor och "
                         "avgjorda tips kommer hit under dina tider.", *([oppna] if oppna else []))
        import hashlib      # kontrollsumma och längd, så att stavningen kan jämföras utan att ämnet sparas
        status = dict(tid=tid, ok=ok, orsak="" if ok else (fynd.SENASTE_FEL or "okänt fel"),
                      token=bool(os.environ.get("NTFY_TOKEN", "").strip()), langd=len(amne),
                      kontroll=hashlib.sha256(amne.encode("utf-8")).hexdigest()[:10])
        print("Testnotisen skickades." if ok else f"Testnotisen kunde inte skickas ({status['orsak']}).")
    if spara is not None:
        spara.parent.mkdir(parents=True, exist_ok=True)
        spara.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
    return 0 if status["ok"] else 1


def glom_visade_nhl(lage: Path, nu: datetime | None = None) -> int:
    """Släpper visade NHL-singlar och kombos vars matcher inte har startat och markerar analysen som gammal, så att
    nästa inkorgskörning analyserar de uppladdade filerna om från början (läget nyanalys, användarens begäran
    2026-12-17). Tips på startade matcher ligger kvar. Böckerna ändras inte."""
    import pandas as pd
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    fil = lage / "data" / "senaste_matchdag.json"
    try:
        d = json.loads(fil.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0

    def startat(t):
        try:
            return pd.Timestamp(t.get("start")) <= nu
        except Exception:
            return True

    tips = d.get("tips") or []
    kombos = d.get("tipskombos") or []
    kvar_t = [t for t in tips if startat(t)]
    kvar_k = [k for k in kombos if any(startat(b) for b in (k.get("ben") or []))]
    d.update(tips=kvar_t, tipskombos=kvar_k, tipsformat=0)
    fil.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(tips) - len(kvar_t) + len(kombos) - len(kvar_k)


def lage_fran_push(root: Path) -> str:
    """Vilket läge en push till main ska köra.

    Ändrades kor/lage.txt i den senaste committen körs läget som står först i filen (så kan en körning startas
    genom att ändra filen). Annars gäller pushen inkorgen.
    """
    r = subprocess.run(["git", "diff", "--name-only", "HEAD~1", "HEAD"], cwd=root, capture_output=True, text=True)
    if r.returncode == 0 and "kor/lage.txt" in r.stdout.split():
        try:
            ord_ = (root / "kor" / "lage.txt").read_text(encoding="utf-8").split()
        except OSError:
            ord_ = []
        if ord_ and ord_[0] in LAGEN:
            return ord_[0]
    return "inkorg"


def main(argv=None, root: Path = ROOT, lage: Path = LAGE) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    lage_namn = argv[0] if argv else "analys"
    if lage_namn == "push":
        lage_namn = lage_fran_push(root)
        print(f"Push till main: kör läget {lage_namn}.")
    if lage_namn == "stangning":   # äldre namn
        lage_namn = "skanning"
    if lage_namn not in LAGEN:
        print("Ange analys, uppdatering, skanning, inkorg, eftersyn, fotboll, fotbollsskanning, tat eller spelartest.")
        return 2
    if lage_namn in ("lineuptest", "lineuphistorik"):   # apifootball.com (plan avsnitt 34–35); inga anrop mot The Odds API
        import apifootball_com_test
        import apifootball_historik
        aterstall(lage, root=root)
        kod = (apifootball_com_test if lage_namn == "lineuptest" else apifootball_historik).main(["--utdata", str(lage)])
        if commit_katalog(root, lage, "data", historik=False):
            push(root, "data")
        return kod
    if lage_namn == "notisexempel":   # ett exempel på varje sorts notis, märkt "Exempel" (påhittade spel)
        return notisexempel()
    if lage_namn == "notistest":   # en testnotis via ntfy (plan avsnitt 53); inga anrop mot The Odds API
        aterstall(lage, root=root)
        kod = notistest(spara=lage / "data" / "notistest.json")
        if commit_katalog(root, lage, "data", historik=False):
            push(root, "data")
        return kod
    if lage_namn == "apitest":   # engångstest av API-Football (högst 5 anrop mot den tjänsten, inga mot The Odds API)
        import apifotboll_test
        aterstall(lage, root=root)
        kod = apifotboll_test.main(["--utdata", str(lage)])
        if commit_katalog(root, lage, "data", historik=False):
            push(root, "data")
        return kod
    har_nyckel = bool(os.environ.get("ODDS_API_KEY"))
    if lage_namn not in ("inkorg", "nyanalys", "unibet") and not har_nyckel:
        print("ODDS_API_KEY saknas. Lägg nyckeln som hemlighet i GitHub: Settings → Secrets and variables → Actions.")
        return 1
    print("Läge från grenen data:", "återställt" if aterstall(lage, root=root) else "första körningen, börjar tomt")
    if lage_namn == "nyanalys":   # användarens begäran: kvällens NHL-filer analyseras om från början, inga kvarliggande tips
        n = glom_visade_nhl(lage)
        print(f"Ny analys av kvällens NHL-filer: {n} visade tips och kombos för ej startade matcher släppta.")
        lage_namn = "inkorg"
    tvinga_unibet = lage_namn == "unibet"      # startat för hand eller av bevakningen (plan avsnitt 65)
    if tvinga_unibet:
        lage_namn = "inkorg"
    spara_repo(lage)
    ny_elva = False
    try:      # fotbollens startelvor för singlar vars match börjar snart (plan avsnitt 44); bara information
        from felodds import startelva_live
        ny_elva = startelva_live.uppdatera(lage)
        if ny_elva:
            print("Startelvor hämtade för fotbollens singlar.")
    except Exception as e:
        print(f"Startelvorna kunde inte hämtas ({type(e).__name__}).")
    try:      # tips med för många ordinarie borta märks i boken före avspark (plan avsnitt 69)
        from felodds import startelva_live
        startelva_live.mark_bok(Path(lage) / "data")
    except Exception as e:
        print(f"Startelvans märkning misslyckades ({type(e).__name__}).")
    try:      # fotbollslagens klubbmärken, högst en gång i månaden (bara visning)
        from felodds import lagmarken
        if lagmarken.hamta(lage):
            print("Klubbmärken hämtade för fotbollslagen.")
    except Exception as e:
        print(f"Klubbmärkena kunde inte hämtas ({type(e).__name__}).")
    try:      # fliken Lag (2026-12-10; bara visning): NHL-tabellen varje körning, ligornas loggor och spelare en gång i veckan
        from felodds import lagsidor
        if lagsidor.hamta_nhl(lage):
            print("NHL-tabellen uppdaterad.")
        if lagsidor.hamta_fotboll(lage):
            print("Ligornas loggor och lagens bästa spelare hämtade.")
        from felodds import spelarstats      # spelarstatistiken i fliken Lag (2026-12-15), högst var tredje timme
        if spelarstats.hamta(lage):
            print("NHL:s spelarstatistik uppdaterad.")
    except Exception as e:
        print(f"Tabellen eller spelarna kunde inte hämtas ({type(e).__name__}).")
    ny_ratt = 0
    try:      # fotbollens spel rättas direkt efter matchen mot apifootball.com (plan avsnitt 54); football-data är facit
        from felodds import snabbrattning
        ny_ratt = snabbrattning.uppdatera(lage)
        if ny_ratt:
            print(f"Fotboll: {ny_ratt} spel rättade direkt efter matchen.")
    except Exception as e:
        print(f"Den snabba rättningen misslyckades ({type(e).__name__}).")
    try:      # fotbollsvärden som användaren läst av och Claude skrivit in (2026-12-19); football-data är facit
        from felodds import manuell_rattning
        n_man = manuell_rattning.uppdatera_med(root, lage)
        if n_man:
            print(f"Fotboll: {n_man} spel rättade med manuella värden.")
        ny_ratt += n_man
    except Exception as e:
        print(f"Den manuella rättningen misslyckades ({type(e).__name__}).")
    try:      # hockeyns lagspel rättas cirka en halvtimme efter matchen direkt mot NHL (2026-12-05)
        from felodds import nhl_snabb
        n_nhl = nhl_snabb.uppdatera(lage)
        if n_nhl:
            print(f"NHL: {n_nhl} spel rättade direkt efter matchen.")
        ny_ratt += n_nhl
    except Exception as e:
        print(f"Den snabba NHL-rättningen misslyckades ({type(e).__name__}).")
    try:      # historiken räknar bara de visade singlarna, även när ett tips trängts undan (2026-12-29)
        from felodds import tips as _tips
        ny_ratt += _tips.synka_filbok(Path(lage) / "data")
        ny_ratt += _tips.aterstall_visade(Path(lage) / "data")      # visade tips som trängts undan räknas igen (en gång)
    except Exception as e:
        print(f"Tipsmärkningen i filboken kunde inte jämföras ({type(e).__name__}).")
    try:      # spelets berättelse efter matchen (2026-12-10; bara visning, ett gratis NHL-anrop per avgjord match)
        from felodds import berattelse
        n_ber = berattelse.uppdatera(lage)
        if n_ber:
            print(f"Berättelse sparad för {n_ber} avgjorda spel.")
        ny_ratt += n_ber
    except Exception as e:
        print(f"Berättelsen kunde inte sparas ({type(e).__name__}).")
    try:      # kvällens kedjor för sena NHL-matcher, som släpps efter uppdateringen (2026-12-08; bara visning)
        from felodds import kedjor_sent
        n_kedjor = kedjor_sent.uppdatera(lage)
        if n_kedjor:
            print(f"DailyFaceoff: nya kedjor i {n_kedjor} matchrapporter.")
        ny_ratt += n_kedjor
    except Exception as e:
        print(f"Kedjorna kunde inte uppdateras ({type(e).__name__}).")
    try:      # Pinnacles pris på NHL-spelartipsen (2026-12-19; visa och mäta, 3 anrop per hämtning, högst två per match)
        from felodds import pinnacle_spelare
        r_pin = pinnacle_spelare.hamta(lage, root)
        if r_pin.get("hamtade"):
            print(f"Pinnacle spelarspel: {r_pin['hamtade']} matcher hämtade.")
            ny_ratt += r_pin["hamtade"]
        elif r_pin.get("skal") not in ("inget att hämta", "ingen analys"):
            print(f"Pinnacle spelarspel: {r_pin.get('skal')}.")
    except Exception as e:
        print(f"Pinnacles spelarspel kunde inte hämtas ({type(e).__name__}).")
    try:      # läget i pågående matcher med tips, till sidans "Pågår och avgjort" (2026-12-06; bara visning)
        from felodds import livelage
        if livelage.hamta(lage):
            print("Live: läget i pågående matcher sparat.")
    except Exception as e:
        print(f"Liveläget kunde inte hämtas ({type(e).__name__}).")
    try:      # slutläget för alla startade fotbollsmatcher i de sex ligorna (2026-12-08; bara visning, ett anrop vid behov)
        from felodds import fotboll_detalj
        n_dag = fotboll_detalj.uppdatera_dag(Path(lage) / "data")
        if n_dag:
            print(f"Fotboll: slutläget sparat för {n_dag} matcher.")
    except Exception as e:
        print(f"Dagens fotbollsmatcher kunde inte uppdateras ({type(e).__name__}).")
    ny_komm = False
    try:      # kommande matcher att ladda upp (plan avsnitt 50): gratislistan hos The Odds API, högst varannan timme
        from felodds import kommande
        ny_komm = kommande.uppdatera(lage)
    except Exception as e:
        print(f"Listan över kommande matcher kunde inte hämtas ({type(e).__name__}).")
    try:      # en singel med avspark snart och utan startelva: starta bevakningen, som väntar in matchen (plan avsnitt 46)
        import startelva_vakt
        if startelva_vakt.be_om_vakt(lage):
            print("Bevakningen av startelvan är startad.")
    except Exception as e:
        print(f"Bevakningen av startelvan kunde inte startas ({type(e).__name__}).")
    if lage_namn == "spelartest":   # engångstest (3 anrop): sparas i läget men ändrar inte dashboarden
        import spelartest
        kod = spelartest.main(["--utdata", str(lage)])
        if commit_katalog(root, lage, "data", historik=False):
            push(root, "data")
        return kod
    tat = nhl_nara = False
    if lage_namn == "tat":   # tät skanning med månadens överskott (plan avsnitt 26)
        nu = datetime.now(timezone.utc)
        tat, nhl_nara = tat_runda(lage, nu)
        if tat:
            lage_namn = "skanning" if nhl_nara else "eftersyn"
        else:   # GitHub behåller bara en väntande körning: har en ordinarie körning trängts undan körs den nu
            lage_namn = missat_ordinarie(lage, nu) or "eftersyn"
            if lage_namn != "eftersyn":
                print(f"Ordinarie {lage_namn} har inte körts som planerat; den körs nu.")
    if lage_namn in ("fotboll", "fotbollsskanning"):   # egna databaser och regler (plan avsnitt 20, 23)
        import fotboll
        from felodds import dashboard
        extra = {"fotbollsskanning": ["--skanning"]}.get(lage_namn, [])
        kod = fotboll.main(["--utdata", str(lage)] + extra)
        dashboard.write(lage / "rapporter" / "dashboard.html", dashboard.build(root, user_dir=lage))
        publicera_lage(root, lage)
        return kod
    import inkorg
    try:
        res = inkorg.behandla(root / "inkorg", lage)   # inkorgen läses i alla lägen
    except Exception as e:      # en fil som inte går att sortera in får aldrig stoppa hockeykörningarna
        print(f"Inkorgen kunde inte läsas ({type(e).__name__}: {str(e)[:150]}). Körningen fortsätter utan den.")
        res = dict(listor=0, matchfiler=[], fotbollsfiler=[], avvisade=[], behandlade=[], datum=inkorg.speldag())
    if res["behandlade"]:
        print(f"Inkorg: {res['listor']} översikter, {len(res['matchfiler'])} matchfiler, "
              f"{len(res.get('fotbollsfiler', []))} fotbollsfiler, {len(res['avvisade'])} avvisade.")
    auto = unibet_omgang(lage, res, tvinga_unibet)
    senare = [f for f in res["matchfiler"] if not inkorg.nhl_ikvall(f.parent.name)]
    if senare:       # NHL granskas bara för kvällen och natten (användaren 2026-12-29); filerna ligger sparade till sin dag
        res["matchfiler"] = [f for f in res["matchfiler"] if f not in senare]
        print(f"{len(senare)} NHL-filer gäller en senare speldag och analyseras den dagen.")
        if res["matchfiler"]:
            res["datum"] = min(f.parent.name for f in res["matchfiler"])
    ny_notis = 0
    try:      # notiser till telefonen (plan avsnitt 53): morgonsammanfattning, påminnelse, startelva, avgjorda tips
        from felodds import notiser
        ny_notis = notiser.kor(lage / "data")
        if ny_notis:
            print(f"Notiser: {ny_notis} skickade.")
    except Exception as e:
        print(f"Notiserna kunde inte skickas ({type(e).__name__}).")
    ny_modell = False
    try:      # Januarimodellen har just startat: bygg om sidan och skicka notisen, även när inget annat har hänt
        from felodds import notiser
        ny_modell = notiser.januari_vantar(lage / "data")
    except Exception as e:
        print(f"Kontrollen av Januarimodellens notis misslyckades ({type(e).__name__}).")
    vantar: dict = {}
    try:      # NHL-filer som sparats men inte analyserats (t.ex. när NHL-datan inte gick att hämta): görs om nu
        inkorg.ordna_speldagar(lage)
        vantar = {d: f for d, f in inkorg.ej_analyserade(lage).items()
                  if not res["matchfiler"] or d not in {x.parent.name for x in res["matchfiler"]}}
        if vantar:
            print(f"NHL-filer som inte analyserats än: {', '.join(f'{d} ({len(f)} filer)' for d, f in vantar.items())}.")
    except Exception as e:
        print(f"Kontrollen av oanalyserade NHL-filer misslyckades ({type(e).__name__}).")
    try:
        eff = lage_namn
        if lage_namn in ("skanning", "inkorg", "eftersyn") and har_nyckel:
            f = forfallet_lage(lage, datetime.now(timezone.utc))
            if f:
                print(f"Dagens {f} har inte körts än; den körs nu.")
                eff = f
        if eff == "eftersyn" and not res["behandlade"] and not tat and not ny_elva and not ny_komm and not vantar and not ny_notis and not ny_ratt and not auto and not ny_modell:
            print("Eftersyn: dagens analyser är gjorda och inkorgen är tom. Inget att göra (inga anrop).")
            return 0
        nhl_ok = nhl_filer_ok = True
        if eff in ("analys", "uppdatering") or res["matchfiler"] or vantar:
            try:
                hamta_nhl_data(root, lage)
            except BaseException as e:      # NHL eller MoneyPuck svarar inte: oddsen ska ändå loggas
                if isinstance(e, KeyboardInterrupt):
                    raise
                nhl_ok = False
                print(f"NHL-data kunde inte hämtas ({type(e).__name__}: {str(e)[:150]}).")
                nhl_filer_ok = bool((res["matchfiler"] or vantar) and har_sparad_nhl_data(root))
                if nhl_filer_ok:      # Unibet-filerna analyseras ändå, med NHL-datan från en tidigare körning
                    print("Unibet-filerna analyseras med senast sparade NHL-data.")
                if eff in ("analys", "uppdatering"):
                    print(f"Dagens {eff} görs vid nästa körning; nu loggas bara oddsen.")
                    eff = "skanning" if har_nyckel else "inkorg"
        from felodds import modellkoll
        saknas = saknade_spelarfiler(Path(root) / "data" / "raw") if (res["matchfiler"] or vantar) and nhl_filer_ok else []
        if saknas:
            nhl_filer_ok = False
            print(f"Spelarfiler saknas ({', '.join(saknas)}): NHL-filerna analyseras inte förrän underlaget är komplett.")
        if (res["matchfiler"] or vantar) and not nhl_filer_ok:
            print("Unibet-filerna är sparade och analyseras automatiskt vid nästa körning när NHL-datan går att hämta.")
            modellkoll.spara(lage / "data", "hockey", [modellkoll.punkt("Analysen", False, "väntar: NHL-datan är inte komplett"
                                                                       + (f", saknar {', '.join(saknas)}" if saknas else ""))])
        if (res["matchfiler"] or vantar) and nhl_filer_ok:
            dagar = {d: [] for d in vantar}
            for f in res["matchfiler"]:
                dagar.setdefault(f.parent.name, []).append(f)
            for dag in sorted(dagar):
                try:   # Unibet-filerna: hela marknaden (inga anrop); nya filer sparas som ögonblicksbild
                    inkorg.analysera(lage, dict(res, datum=dag, matchfiler=dagar[dag] or vantar.get(dag, [])))
                except Exception as e:   # får aldrig stoppa dagens spel, men ska synas (notis via modellkoll)
                    print(f"Analysen av Unibet-filerna ({dag}) misslyckades: {type(e).__name__}: {str(e)[:200]}")
                    modellkoll.spara(lage / "data", "hockey", [modellkoll.punkt("Analysen", False, f"misslyckades ({type(e).__name__})")])
        # fotbollsfilerna från de senaste dagarna körs om när sidan byggs om (startade matcher hoppas över)
        om_fotboll = lage_namn == "inkorg" and bool(inkorg.fotbollsfiler(lage))
        if res.get("fotbollsfiler") or om_fotboll:
            try:   # fotbollsfilerna: hörnor, kort, skott och skott på mål mot modellerna (inga anrop)
                inkorg.analysera_fotboll(lage, lagg_i_bok=bool(res.get("fotbollsfiler")))   # ombyggnad lägger inget i boken
            except Exception as e:
                print(f"Analysen av fotbollsfilerna misslyckades: {type(e).__name__}: {str(e)[:200]}")
                modellkoll.spara(lage / "data", "fotboll", [modellkoll.punkt("Analysen", False, f"misslyckades ({type(e).__name__})")])
        if tat:   # fotboll, SHL och Liiga i samma runda; bara ligor med match inom några timmar
            import fotboll
            from felodds.budget import TAT_HORISONT_H
            for extra in (["--skanning"],):      # SHL och Liiga är borttagna (plan avsnitt 42)
                try:
                    fotboll.main(["--utdata", str(lage), "--horisont", str(TAT_HORISONT_H), "--utan-ikapp"] + extra)
                except Exception as e:   # en sport får aldrig stoppa de andra
                    print(f"Tät skanning, {extra[0]}: {type(e).__name__}: {str(e)[:200]}")
        import dagens
        if eff in ("analys", "uppdatering"):
            # båda ersätter tidigare spel samma dag, men aldrig spel vars match har startat
            kod = dagens.main(["--utdata", str(lage), "--utan-resultat", "--om", "--dfo-auto"])
        elif eff == "skanning":
            kod = dagens.main(["--utdata", str(lage), "--utan-resultat", "--skanning"])
        else:   # bara inkorgen: inga odds hämtas, dashboarden byggs om
            from felodds import dashboard
            dashboard.write(lage / "rapporter" / "dashboard.html", dashboard.build(root, user_dir=lage))
            kod = 0
        try:      # nya singlar och kombos från den här körningen aviseras direkt (plan avsnitt 53)
            from felodds import notiser
            if notiser.kor(lage / "data"):
                print("Notiser om nya spel skickade.")
            if kod == 0 and notiser.januari_live(lage / "data"):
                print("Notisen om att Januarimodellen är live är bokförd.")
        except Exception as e:
            print(f"Notiserna kunde inte skickas ({type(e).__name__}).")
        publicera_lage(root, lage)
    finally:
        tom_inkorg(root, res)   # även efter ett fel, så att en trasig fil aldrig blockerar nästa uppladdning
    return kod


if __name__ == "__main__":
    raise SystemExit(main())
