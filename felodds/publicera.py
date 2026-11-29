"""Skickar dashboarden (och vid molnkörning även läget) till egna grenar i ditt privata GitHub-repo.

- grenen `dashboard`: index.html (och dashboard.html) – det Render visar som webbplats
- grenen `data`: databasen, spelboken och sparade hämtningar, så att molnkörningar har kvar historiken

Ingen arbetskopia eller gren du jobbar på ändras: commiten byggs med gits lågnivåkommandon
(hash-object, mktree/write-tree med eget index, commit-tree) och skickas med `git push`.
Sidan innehåller dina övningsspel men aldrig nycklar: dashboarden läser inte .env.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

GREN = "dashboard"
FILNAMN = ("index.html", "dashboard.html")


def _git(root: Path, *args: str, inp: str | None = None, env: dict | None = None) -> str:
    r = subprocess.run(["git", *args], cwd=root, input=inp, capture_output=True, text=True,
                       env={**os.environ, **(env or {})})
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]} misslyckades: {r.stderr.strip()}")
    return r.stdout.strip()


def _parent(root: Path, gren: str) -> str:
    """Grenens senaste commit: lokal gren i första hand, annars den hämtade origin-grenen (molnkopia)."""
    for ref in (f"refs/heads/{gren}", f"refs/remotes/origin/{gren}"):
        r = subprocess.run(["git", "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"], cwd=root,
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    return ""


def _commit_tree(root: Path, tree: str, gren: str, msg: str, historik: bool = True) -> str | None:
    """historik=False: commit utan förälder (grenen hålls liten; push sker med --force-with-lease)."""
    parent = _parent(root, gren)
    if parent and _git(root, "rev-parse", f"{parent}^{{tree}}") == tree:
        return None
    commit = _git(root, "commit-tree", tree, *(["-p", parent] if parent and historik else []), "-m", msg,
                  env={"GIT_AUTHOR_NAME": os.environ.get("GIT_AUTHOR_NAME", "felodds"),
                       "GIT_AUTHOR_EMAIL": os.environ.get("GIT_AUTHOR_EMAIL", "felodds@localhost"),
                       "GIT_COMMITTER_NAME": os.environ.get("GIT_COMMITTER_NAME", "felodds"),
                       "GIT_COMMITTER_EMAIL": os.environ.get("GIT_COMMITTER_EMAIL", "felodds@localhost")})
    _git(root, "update-ref", f"refs/heads/{gren}", commit)
    return commit


def webbfiler(root: str | Path) -> dict:
    """Filerna som följer med sidan: lösenordsservern och det som gör sidan installerbar (felodds/webb/)."""
    root = Path(root)
    ut = {f.name: f for f in sorted((root / "felodds" / "webb").glob("*")) if f.is_file()}
    if (root / "felodds" / "server.py").exists():
        ut["server.py"] = root / "felodds" / "server.py"
    return ut


def commit_dashboard(root: str | Path, html_path: str | Path, gren: str = GREN, extra: dict | None = None,
                     historik: bool = True) -> str | None:
    """Lägger html_path som index.html och dashboard.html (plus extra filer {namn: sökväg}) i en ny commit.

    None om oförändrat.
    """
    root = Path(root)
    blob = _git(root, "hash-object", "-w", str(Path(html_path).resolve()))
    filer = {f: blob for f in FILNAMN}
    for namn, sokvag in (extra or {}).items():
        filer[namn] = _git(root, "hash-object", "-w", str(Path(sokvag).resolve()))
    tree = _git(root, "mktree", inp="".join(f"100644 blob {b}\t{f}\n" for f, b in sorted(filer.items())))
    return _commit_tree(root, tree, gren, f"dashboard {datetime.now(timezone.utc).isoformat(timespec='minutes')}",
                        historik)


def commit_katalog(root: str | Path, katalog: str | Path, gren: str, historik: bool = True) -> str | None:
    """Hela katalogens innehåll som en commit på grenen (eget tillfälligt index). None om oförändrat."""
    root = Path(root)
    with tempfile.TemporaryDirectory() as td:
        env = {"GIT_INDEX_FILE": str(Path(td) / "index")}
        _git(root, f"--work-tree={Path(katalog).resolve()}", "add", "-A", "--force", ".", env=env)
        tree = _git(root, "write-tree", env=env)
    return _commit_tree(root, tree, gren, f"läge {datetime.now(timezone.utc).isoformat(timespec='minutes')}", historik)


def push(root: str | Path, gren: str, remote: str = "origin"):
    _git(Path(root), "push", "--force-with-lease", remote, f"refs/heads/{gren}:refs/heads/{gren}")


def publicera(root: str | Path, html_path: str | Path, remote: str = "origin", gren: str = GREN) -> str:
    """Commit + push av dashboarden. Returnerar ett kort meddelande till användaren."""
    commit = commit_dashboard(root, html_path, gren)
    if commit is None:
        return "Dashboarden är oförändrad sedan förra uppladdningen."
    push(root, gren, remote)
    return f"Dashboarden uppladdad till grenen '{gren}' ({commit[:7]}). Render visar den inom någon minut."
