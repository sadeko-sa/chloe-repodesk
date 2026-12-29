"""test_dropin.py - Matching, applying and reverting dropped files."""

import zipfile

from engine import dropin, repos


def make(tmp_path, name, text="one\n"):
	"""@return a repository with one committed file"""
	repo = tmp_path / name
	repo.mkdir()
	repos.git(str(repo), "init", "-q")
	(repo / "a.txt").write_bytes(text.encode())
	repos.git(str(repo), "add", "a.txt")
	repos.git(str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a")
	return str(repo)


def patch(tmp_path, repo, name, text):
	"""@return a patch file that changes a.txt to `text`, the repository left unchanged"""
	with open(repo + "/a.txt", "rb") as f:
		old = f.read()
	with open(repo + "/a.txt", "wb") as f:
		f.write(text.encode())
	(tmp_path / name).write_text(repos.git(repo, "diff"), newline="")
	with open(repo + "/a.txt", "wb") as f:
		f.write(old)
	return str(tmp_path / name)


def test_name_and_content(tmp_path):
	"""The longest name wins, else the content; two fits are left to the user."""
	app, ui, extra = make(tmp_path, "app"), make(tmp_path, "app_ui", "ui\n"), make(tmp_path, "extra")
	paths = [app, ui, extra]
	assert dropin.named("app_ui-changed.zip", paths) == [ui]
	assert dropin.named("apple.zip", paths) == []
	item, = dropin.plan([patch(tmp_path, ui, "fix.patch", "new\n")], paths)
	assert (item.repo, item.state) == (ui, dropin.OK)
	item, = dropin.plan([patch(tmp_path, app, "other.patch", "two\n")], paths)
	assert (item.repo, item.state) == ("", dropin.CHOOSE)


def test_zip_apply_and_revert(tmp_path):
	"""Revert restores overwritten files, removes new ones and keeps later edits."""
	app = make(tmp_path, "app")
	with zipfile.ZipFile(tmp_path / "app-changed.zip", "w") as z:
		z.writestr("a.txt", "two\n")
		z.writestr("sub/new.txt", "n")
	item, = dropin.plan([str(tmp_path / "app-changed.zip")], [app])
	change = dropin.apply(item)
	redo = change.revert()
	assert (tmp_path / "app" / "a.txt").read_text() == "one\n"
	assert not (tmp_path / "app" / "sub" / "new.txt").exists()
	redo.revert()
	(tmp_path / "app" / "a.txt").write_text("mine\n")
	try:
		change.revert()
		raise AssertionError("overwrote an edit")
	except RuntimeError:
		assert (tmp_path / "app" / "a.txt").read_text() == "mine\n"


def test_series(tmp_path):
	"""A later patch of a series is applied after the earlier one."""
	app = make(tmp_path, "app")
	first = patch(tmp_path, app, "app_1.patch", "two\n")
	(tmp_path / "app" / "a.txt").write_bytes(b"two\n")
	repos.git(app, "add", "a.txt")
	second = patch(tmp_path, app, "app_2.patch", "three\n")
	repos.git(app, "reset", "-q", "--hard")
	items = dropin.plan([second, first], [app])
	assert [i.state for i in items] == [dropin.OK, dropin.AFTER]
	for item in dropin.ordered(items):
		dropin.apply(item)
	assert (tmp_path / "app" / "a.txt").read_text() == "three\n"


def test_matched_is_ticked(tmp_path):
	"""Named files start ticked; an applied patch is not reverted unless asked for."""
	app = make(tmp_path, "app")
	file = patch(tmp_path, app, "app.patch", "two\n")
	(tmp_path / "app" / "a.txt").write_bytes(b"two\n")
	item, = dropin.plan([file], [app])
	assert (item.state, item.on, dropin.ordered([item])) == (dropin.APPLIED, True, [])
	item.revert = True
	assert dropin.ordered([item]) == [item]


def test_misfit_is_not_ticked(tmp_path):
	"""A matching name alone does not tick a patch that does not fit."""
	app = make(tmp_path, "app")
	file = patch(tmp_path, app, "app.patch", "two\n")
	(tmp_path / "app" / "a.txt").write_bytes(b"other\n")
	item, = dropin.plan([file], [app])
	assert (item.repo, item.state, item.on) == (app, dropin.NO, False)
