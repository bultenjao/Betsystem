"""Skickar den färdiga dashboarden till grenen `dashboard` i ditt (privata) GitHub-repo.

En schemalagd uppgift i Claude läser grenen och uppdaterar din privata sida på claude.ai, så att
du har en fast länk som fungerar överallt där du är inloggad.

Ingen arbetskopia eller gren du jobbar på ändras: commiten byggs direkt med gits lågnivåkommandon
(hash-object, mktree, commit-tree) och skickas med `git push origin dashboard`.
Sidan innehåller dina övningsspel men aldrig nycklar: dashboarden läser inte .env.
"""
from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path

GREN = "dashboard"
FILNAMN = "dashboard.html"


def _git(root: Path, *args: str, inp: str | None = None) -> str:
    r = subprocess.run(["git", *args], cwd=root, input=inp, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]} misslyckades: {r.stderr.strip()}")
    return r.stdout.strip()


def commit_dashboard(root: str | Path, html_path: str | Path, gren: str = GREN) -> str | None:
    """Lägger html_path som dashboard.html i en ny commit på grenen. None om innehållet är oförändrat."""
    root = Path(root)
    blob = _git(root, "hash-object", "-w", str(Path(html_path).resolve()))
    tree = _git(root, "mktree", inp=f"100644 blob {blob}\t{FILNAMN}\n")
    parent = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/heads/{gren}^{{commit}}"], cwd=root,
                            capture_output=True, text=True).stdout.strip()
    if parent and _git(root, "rev-parse", f"{parent}^{{tree}}") == tree:
        return None
    msg = f"dashboard {datetime.now(timezone.utc).isoformat(timespec='minutes')}"
    commit = _git(root, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg)
    _git(root, "update-ref", f"refs/heads/{gren}", commit)
    return commit


def publicera(root: str | Path, html_path: str | Path, remote: str = "origin", gren: str = GREN) -> str:
    """Commit + push. Returnerar ett kort meddelande till användaren."""
    commit = commit_dashboard(root, html_path, gren)
    if commit is None:
        return "Dashboarden är oförändrad sedan förra uppladdningen."
    _git(Path(root), "push", "--force-with-lease", remote, f"{gren}:{gren}")
    return f"Dashboarden uppladdad till grenen '{gren}' ({commit[:7]}). Länken uppdateras inom några timmar."
