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


def main(argv=None, root: Path = ROOT, lage: Path = LAGE) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    lage_namn = argv[0] if argv else "analys"
    if lage_namn == "stangning":   # äldre namn
        lage_namn = "skanning"
    if lage_namn not in ("analys", "uppdatering", "skanning", "spelartest"):
        print("Ange analys, uppdatering, skanning eller spelartest.")
        return 2
    if not os.environ.get("ODDS_API_KEY"):
        print("ODDS_API_KEY saknas. Lägg nyckeln som hemlighet i GitHub: Settings → Secrets and variables → Actions.")
        return 1
    print("Läge från grenen data:", "återställt" if aterstall(lage, root=root) else "första körningen, börjar tomt")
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
    html = lage / "rapporter" / "dashboard.html"
    if html.exists():   # grenarna sparas utan historik så att repot inte växer med 14 körningar per dag
        server = root / "felodds" / "server.py"
        c = commit_dashboard(root, html, extra={"server.py": server} if server.exists() else None, historik=False)
        if c:
            push(root, "dashboard")
            print(f"Dashboarden uppdaterad på grenen dashboard ({c[:7]}); Render publicerar den.")
    if commit_katalog(root, lage, "data", historik=False):
        push(root, "data")
        print("Läget sparat på grenen data.")
    return kod


if __name__ == "__main__":
    raise SystemExit(main())
