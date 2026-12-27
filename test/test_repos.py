import zipfile

from engine import repos


def test_backup_and_state(tmp_path):
	repo, dest = str(tmp_path / "in" / "app"), str(tmp_path / "out")
	(tmp_path / "in" / "app").mkdir(parents=True)
	repos.git(repo, "init", "-q")
	(tmp_path / "in" / "app" / "a.txt").write_text("a")
	repos.git(repo, "add", "a.txt")
	repos.git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a")
	(tmp_path / "in" / "app" / "new.txt").write_text("n")
	assert repos.find([str(tmp_path / "in")]) == [repo]
	assert repos.state(repo, dest)["backup"] == "never"
	repos.backup(repo, dest)
	assert repos.state(repo, dest)["backup"] == "ok"
	assert "new.txt" in zipfile.ZipFile(repos.target(repo, dest) + "/files.zip").namelist()
	(tmp_path / "in" / "app" / "a.txt").write_text("changed")
	assert repos.state(repo, dest)["backup"] == "old"
