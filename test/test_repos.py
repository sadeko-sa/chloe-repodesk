import zipfile

import pytest

from engine import repos


def test_backup_and_state(tmp_path):
	"""
	State goes from never to ok to old.
	@param tmp_path temporary folder
	"""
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


def test_full_and_cloud(tmp_path):
	"""
	Back up with .git and a cloud folder, then restore from the cloud copy.
	@param tmp_path temporary folder
	"""
	repo, dest, cloud = str(tmp_path / "app"), str(tmp_path / "out"), str(tmp_path / "cloud")
	(tmp_path / "app").mkdir()
	repos.git(repo, "init", "-q")
	(tmp_path / "app" / "a.txt").write_text("a")
	repos.git(repo, "add", "a.txt")
	repos.git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a")
	repos.git(repo, "pack-refs", "--all")
	repos.backup(repo, dest)
	repos.backup(repo, dest, True, cloud)
	assert repos.state(repo, dest, True, cloud)["backup"] == "ok"
	assert repos.state(repo, dest, False, cloud)["backup"] == "old"
	copy = tmp_path / "cloud" / repos.os.path.basename(repos.target(repo, dest))
	assert not (copy / "repo.bundle").exists()
	back = str(tmp_path / "back")
	zipfile.ZipFile(str(copy / "files.zip")).extractall(back)
	repos.git(back, "checkout-index", "-a")
	assert (tmp_path / "back" / "a.txt").read_text() == "a"
	assert repos.git(back, "status", "--porcelain") == ""


def test_nested_repo_keeps_git_off(tmp_path):
	"""
	A nested repository must not turn on the .git option.
	@param tmp_path temporary folder
	"""
	repo, dest = str(tmp_path / "app"), str(tmp_path / "out")
	for path in (repo, str(tmp_path / "app" / "nested")):
		repos.os.makedirs(path, exist_ok=True)
		repos.git(path, "init", "-q")
	repos.backup(repo, dest)
	names = zipfile.ZipFile(repos.target(repo, dest) + "/files.zip").namelist()
	assert not any(n.startswith(".git/") for n in names)


def test_all_as_zip(tmp_path):
	"""
	All repositories go into one zip, which is also what the cloud gets.
	@param tmp_path temporary folder
	"""
	paths, dest, cloud = [str(tmp_path / n) for n in ("one", "two")], str(tmp_path / "out"), str(tmp_path / "cloud")
	for path in paths:
		repos.os.makedirs(path)
		repos.git(path, "init", "-q")
		(tmp_path / repos.os.path.basename(path) / "new.txt").write_text("n")
	assert repos.backup_zip(paths, dest, False, cloud) == []
	names = zipfile.ZipFile(cloud + "/" + repos.ALL_ZIP).namelist()
	assert sum(n.endswith("/files.zip") for n in names) == 2
	assert all(repos.state(p, dest, False, cloud)["backup"] == "ok" for p in paths)


def test_patch(tmp_path):
	"""
	A patch is applied, then only revertable, and reverted. An edited line blocks both.
	@param tmp_path temporary folder
	"""
	repo, a = str(tmp_path), tmp_path / "a.txt"
	repos.git(repo, "init", "-q")
	a.write_bytes(b"one\n")
	data = b"--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-one\n+two\n"
	assert repos.check_patch(repo, data) == (True, False, ["a.txt"])
	repos.apply_patch(repo, data)
	assert a.read_bytes() == b"two\n"
	assert repos.check_patch(repo, data) == (False, True, ["a.txt"])
	repos.apply_patch(repo, data, True)
	assert a.read_bytes() == b"one\n"
	a.write_bytes(b"mine\n")
	with pytest.raises(RuntimeError):
		repos.check_patch(repo, data)
	assert a.read_bytes() == b"mine\n"
