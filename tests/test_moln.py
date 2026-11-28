import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_sasong():
    import moln
    assert moln.sasong(datetime(2026, 11, 28)) == ("20262027", "2026")
    assert moln.sasong(datetime(2027, 3, 1)) == ("20262027", "2026")


def test_molnflode_sparar_och_aterstaller_lage(tmp_path, monkeypatch):
    import dagens
    import hamta_nhl
    import moln
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    repo = tmp_path / "repo"
    _git(tmp_path, "clone", "-q", str(remote), str(repo))
    (repo / "kod.py").write_text("x = 1\n")
    (repo / "felodds").mkdir()
    (repo / "felodds" / "server.py").write_text("# LOSENORD\n")
    _git(repo, "add", "kod.py", "felodds/server.py")
    _git(repo, "-c", "user.email=t@e", "-c", "user.name=T", "commit", "-q", "-m", "kod")
    _git(repo, "push", "-q", "origin", "HEAD:main")
    monkeypatch.setenv("ODDS_API_KEY", "test")
    monkeypatch.setattr(hamta_nhl, "main", lambda argv=None: None)
    korningar = []

    def fake_dagens(argv):
        ut = Path(argv[argv.index("--utdata") + 1])
        (ut / "data").mkdir(parents=True, exist_ok=True)
        (ut / "rapporter").mkdir(parents=True, exist_ok=True)
        f = ut / "data" / "spelbok.json"
        n = int(f.read_text()) if f.exists() else 0
        f.write_text(str(n + 1))                                        # läget växer för varje körning
        (ut / "rapporter" / "dashboard.html").write_text(f"<!DOCTYPE html>felodds {n + 1}")
        korningar.append(argv)
        return 0
    monkeypatch.setattr(dagens, "main", fake_dagens)
    lage = tmp_path / "lage1"
    assert moln.main(["analys"], root=repo, lage=lage) == 0
    assert "--om" in korningar[-1]                                  # morgonens analys ersätter nattens manuella
    assert _git(remote, "show", "dashboard:index.html") == "<!DOCTYPE html>felodds 1"
    assert _git(remote, "show", "data:data/spelbok.json") == "1"
    assert "LOSENORD" in _git(remote, "show", "dashboard:server.py")              # servern följer med till Render
    # ny körning i en helt ny kopia (som en ny GitHub Actions-körning): läget ska återställas
    repo2 = tmp_path / "repo2"
    _git(tmp_path, "clone", "-q", str(remote), str(repo2))
    assert moln.main(["stangning"], root=repo2, lage=tmp_path / "lage2") == 0
    assert _git(remote, "show", "data:data/spelbok.json") == "2"
    assert _git(remote, "rev-list", "--count", "data") == "1"                       # ingen historik på data-grenen
    assert "--skanning" in korningar[-1]
    assert moln.main(["uppdatering"], root=repo2, lage=tmp_path / "lage3") == 0
    assert "--om" in korningar[-1] and "--skanning" not in korningar[-1]
    assert _git(remote, "show", "dashboard:index.html").startswith("<!DOCTYPE html>felodds")


def test_molnflode_utan_nyckel(monkeypatch, tmp_path):
    import moln
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    assert moln.main(["analys"], root=tmp_path, lage=tmp_path / "l") == 1
