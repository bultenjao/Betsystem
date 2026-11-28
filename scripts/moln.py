"""Hela dagliga flödet i molnet (GitHub Actions), utan att din dator behöver vara igång.

    python3 scripts/moln.py analys       # morgon: hämta data, analysera (ersätter tidigare spel samma dag), avgör
    python3 scripts/moln.py uppdatering  # kväll: ny analys med färska odds; ersätter dagens spel
    python3 scripts/moln.py skanning     # under dygnet: logga jämförelser och uppdatera CLV (inga nya spel)

1. Återställer läget (databas, spelbok, sparade hämtningar) från grenen `data`.
2. Analys: hämtar NHL-data och MoneyPucks filer för pågående säsong och kör scripts/dagens.py.
   Skanning: kör scripts/dagens.py --skanning (hämtar ingen NHL-data, använder senaste modellanalysen).
3. Lägger dashboarden på grenen `dashboard` (index.html, som Render visar) och läget på grenen `data`.

Nyckeln läses från miljövariabeln ODDS_API_KEY (en krypterad hemlighet i GitHub) och skrivs aldrig ut.
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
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


def publicera_lage(root: Path, lage: Path):
    # läget först: ett fel när dashboarden laddas upp får aldrig kosta körningens data
    if commit_katalog(root, lage, "data", historik=False):
        push(root, "data")
        print("Läget sparat på grenen data.")
    html = lage / "rapporter" / "dashboard.html"
    if html.exists():   # grenarna sparas utan historik så att repot inte växer
        server = root / "felodds" / "server.py"
        try:
            c = commit_dashboard(root, html, extra={"server.py": server} if server.exists() else None, historik=False)
            if c:
                push(root, "dashboard")
                print(f"Dashboarden uppdaterad på grenen dashboard ({c[:7]}).")
        except (RuntimeError, subprocess.CalledProcessError) as e:
            print(f"Dashboarden kunde inte laddas upp ({str(e)[:120]}); läget är sparat och nästa körning försöker igen.")


def inkorg_lage(root: Path, lage: Path) -> int:
    """Sorterar in uppladdade Unibet-filer, analyserar matchfilerna och tömmer inkorgen på main."""
    import inkorg
    print("Läge från grenen data:", "återställt" if aterstall(lage, root=root) else "första körningen, börjar tomt")
    spara_repo(lage)
    res = inkorg.behandla(root / "inkorg", lage)
    print(f"Inkorg: {res['listor']} översikter, {len(res['matchfiler'])} matchfiler, {len(res['okanda'])} okända.")
    if res["matchfiler"]:
        import hamta_nhl
        s, y = sasong(datetime.now(timezone.utc))
        a0 = int(s[:4])
        hamta_nhl.main([f"{a0 - 2}{a0 - 1}", f"{a0 - 1}{a0}", s, "--moneypuck-ar", y, "--forny"])
        inkorg.main([str(root / "inkorg"), "--utdata", str(lage)])
    else:
        from felodds import dashboard
        dashboard.write(lage / "rapporter" / "dashboard.html", dashboard.build(root, user_dir=lage))
    publicera_lage(root, lage)
    if res["behandlade"]:   # töm inkorgen så att samma filer inte behandlas igen
        namn = [str(p.relative_to(root)) for p in res["behandlade"]]
        r = subprocess.run(["git", "rm", "-q", "--"] + namn, cwd=root, capture_output=True, text=True)
        if r.returncode == 0:
            subprocess.run(["git", "commit", "-q", "-m", "inkorg: behandlad"], cwd=root, capture_output=True)
            p = subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=root, capture_output=True, text=True)
            print("Inkorgen tömd." if p.returncode == 0 else "Inkorgen kunde inte tömmas (töms vid nästa körning).")
    return 0


def main(argv=None, root: Path = ROOT, lage: Path = LAGE) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    lage_namn = argv[0] if argv else "analys"
    if lage_namn == "stangning":   # äldre namn
        lage_namn = "skanning"
    if lage_namn not in ("analys", "uppdatering", "skanning", "spelartest", "inkorg"):
        print("Ange analys, uppdatering, skanning, inkorg eller spelartest.")
        return 2
    if lage_namn == "inkorg":   # Unibet-filer som användaren laddat upp (inga anrop, ingen nyckel behövs)
        return inkorg_lage(root, lage)
    if not os.environ.get("ODDS_API_KEY"):
        print("ODDS_API_KEY saknas. Lägg nyckeln som hemlighet i GitHub: Settings → Secrets and variables → Actions.")
        return 1
    print("Läge från grenen data:", "återställt" if aterstall(lage, root=root) else "första körningen, börjar tomt")
    spara_repo(lage)
    import dagens
    if lage_namn == "spelartest":   # engångstest (3 anrop): sparas i läget men ändrar inte dashboarden
        import spelartest
        kod = spelartest.main(["--utdata", str(lage)])
        if commit_katalog(root, lage, "data", historik=False):
            push(root, "data")
        return kod
    if lage_namn in ("analys", "uppdatering"):
        import hamta_nhl
        s, y = sasong(datetime.now(timezone.utc))
        a0 = int(s[:4])
        tidigare = [f"{a0 - 2}{a0 - 1}", f"{a0 - 1}{a0}"]   # modellen tränas på tre säsonger
        hamta_nhl.main(tidigare + [s, "--moneypuck-ar", y, "--forny"])
        # båda ersätter tidigare spel samma dag (t.ex. en manuell körning efter midnatt), innan något avgörs
        kod = dagens.main(["--utdata", str(lage), "--utan-resultat", "--om", "--dfo-auto"])
    else:
        kod = dagens.main(["--utdata", str(lage), "--utan-resultat", "--skanning"])
    publicera_lage(root, lage)
    return kod


if __name__ == "__main__":
    raise SystemExit(main())
