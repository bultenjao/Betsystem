import subprocess

from felodds.publicera import commit_dashboard


def _git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_commit_dashboard_ror_inte_arbetskopian(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "kod.py").write_text("x = 1\n")
    _git(tmp_path, "add", "kod.py")
    _git(tmp_path, "commit", "-q", "-m", "kod")
    html = tmp_path / "ut.html"
    html.write_text("<!DOCTYPE html><title>v1</title>")
    c1 = commit_dashboard(tmp_path, html)
    assert c1 and _git(tmp_path, "show", "dashboard:dashboard.html") == "<!DOCTYPE html><title>v1</title>"
    assert _git(tmp_path, "show", "dashboard:index.html") == "<!DOCTYPE html><title>v1</title>"
    assert commit_dashboard(tmp_path, html) is None                     # oförändrat: ingen ny commit
    html.write_text("<!DOCTYPE html><title>v2</title>")
    c2 = commit_dashboard(tmp_path, html)
    assert c2 != c1 and _git(tmp_path, "rev-parse", "dashboard^") == c1
    assert _git(tmp_path, "rev-parse", "--abbrev-ref", "HEAD") == "main"  # fortfarande på main
    assert _git(tmp_path, "ls-tree", "--name-only", "dashboard").split() == ["dashboard.html", "index.html"]
    assert "kod.py" not in _git(tmp_path, "ls-tree", "--name-only", "dashboard")


def test_commit_katalog(tmp_path):
    from felodds.publicera import commit_katalog
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("a")
    _git(repo, "add", "a.txt")
    _git(repo, "-c", "user.email=t@e", "-c", "user.name=T", "commit", "-q", "-m", "a")
    lage = tmp_path / "lage" / "data"
    lage.mkdir(parents=True)
    (lage / "spelbok.json").write_text("{}")
    c = commit_katalog(repo, tmp_path / "lage", "data")
    assert c and _git(repo, "ls-tree", "-r", "--name-only", "data") == "data/spelbok.json"
    assert commit_katalog(repo, tmp_path / "lage", "data") is None
    assert _git(repo, "status", "--porcelain") == ""                    # arbetskopian orörd
