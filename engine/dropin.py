"""dropin.py - Find the repository of a dropped patch or zip, apply it and take it back (no Tk in here)."""

import os
import zipfile

from . import repos

PATCHES = (".patch", ".diff")
TYPES = PATCHES + (".zip",)
ERRORS = (OSError, RuntimeError, ValueError, zipfile.BadZipFile)
OK, AFTER, APPLIED, NO, CHOOSE = "ok", "after", "applied", "no", "choose"


class Item:
	"""One dropped file and what it can do."""

	def __init__(self, path):
		self.path, self.name = path, os.path.basename(path)
		self.is_patch = path.lower().endswith(PATCHES)
		self.repo, self.state, self.note, self.files, self.on = "", CHOOSE, "", [], False
		self.revert = False                             # an applied patch is only taken back when ticked by hand


def named(filename, paths):
	"""@return the repositories whose name starts the file name, the longest name winning"""
	stem = os.path.splitext(filename)[0].lower()
	found = {}
	for path in paths:
		name = os.path.basename(path).lower()
		if stem == name or (stem.startswith(name) and stem[len(name)] in "-_. ("):
			found.setdefault(len(name), []).append(path)
	return found[max(found)] if found else []


def patch_paths(repo, data):
	"""@return every path a patch touches, both names of a rename"""
	parts = repos._git_apply(repo, data, "--numstat", "-z").stdout.decode("utf-8", "surrogateescape").split("\0")
	found = []
	i = 0
	while i < len(parts):
		fields = parts[i].split("\t", 2)
		i += 1
		if len(fields) != 3:
			continue
		if fields[2]:
			found.append(fields[2])
		else:                                           # rename: old and new follow
			found += parts[i:i + 2]
			i += 2
	# --numstat names only the new side of a rename, so read the old one from the header
	for line in data.decode("utf-8", "surrogateescape").splitlines():
		if line.startswith(("rename from ", "copy from ")):
			found.append(line.split(" from ", 1)[1])
	return sorted(set(found))


def inspect(item, repo):
	"""
	Set what `item` can do in `repo`.
	@return True if the content belongs there
	"""
	item.repo, item.note, item.files, item.revert = repo, "", [], False
	try:
		if item.is_patch:
			with open(item.path, "rb") as f:
				data = f.read()
			apply, _revert, _names = repos.check_patch(repo, data)
			item.files = patch_paths(repo, data)
			item.state = OK if apply else APPLIED
			fits = True
		else:
			pairs = repos.zip_files(repo, item.path)
			item.files = [p for _n, p in pairs]
			old, same = 0, True
			with zipfile.ZipFile(item.path) as z:
				for name, path in pairs:
					current = _read(os.path.join(repo, path))
					old += current is not None
					same = same and current == z.read(name)
			item.state = NO if not pairs else APPLIED if same else OK
			item.note = "%d overwritten, %d new" % (old, len(pairs) - old)
			fits = old > 0
	except ERRORS as exc:
		item.state, item.note, fits = NO, str(exc).strip().split("\n")[0], False
	item.on = item.state in (OK, APPLIED)           # matched starts ticked; one that does not fit has nothing to apply
	return fits


def plan(files, paths):
	"""
	The file name decides the repository and the content confirms it. Without a usable name, the content
	decides, but only if exactly one repository fits.

	@param files dropped zips and patches
	@param paths repositories
	@return list of Item in the order of the file names
	"""
	items = []
	for file in sorted(files, key=lambda f: os.path.basename(f).lower()):
		item = Item(file)
		items.append(item)
		by_name = named(item.name, paths)
		fit = [p for p in by_name if inspect(item, p)]
		if len(by_name) == 1 and (fit or item.state != NO):
			inspect(item, by_name[0])                   # a zip of only new files is fine when named
			continue
		if len(fit) != 1:
			fit = [p for p in paths if inspect(item, p)]
		if len(fit) == 1:
			inspect(item, fit[0])
		elif len(by_name) == 1 and not fit:
			inspect(item, by_name[0])                   # show why it does not fit
		else:
			item.repo, item.state, item.on = "", CHOOSE, False
			item.note = "fits %d repositories" % len(fit) if fit else "fits no repository"
	settle(items)
	return items


def settle(items):
	"""A patch that does not fit yet may fit after an earlier patch of the same repository (a series)."""
	before = set()
	for item in items:
		if item.is_patch and item.repo:
			if item.state == NO and item.repo in before:
				item.state, item.on = AFTER, True
			before.add(item.repo)


def _read(path):
	"""@return content of a file, None if there is none"""
	if not os.path.isfile(path):
		return None
	with open(path, "rb") as f:
		return f.read()


def _write(repo, contents):
	"""Make the files of `repo` match `contents` {path: bytes, None = no file}."""
	for path, data in contents.items():
		full = os.path.join(repo, path)
		if data is None:
			if os.path.isfile(full):
				os.remove(full)
		else:
			os.makedirs(os.path.dirname(full), exist_ok=True)
			with open(full, "wb") as f:
				f.write(data)


class Change:
	"""The files of a repository before and after one dropped file."""

	def __init__(self, repo, name, before, after):
		self.repo, self.name, self.before, self.after = repo, name, before, after

	def revert(self):
		"""
		@return the Change that redoes this one
		@raise OSError, RuntimeError  if a file was edited since, then nothing is written
		"""
		edited = [p for p, data in self.after.items() if _read(os.path.join(self.repo, p)) != data]
		if edited:
			raise RuntimeError("changed since, not reverted: " + ", ".join(edited[:5]))
		_write(self.repo, self.before)
		return Change(self.repo, self.name, self.after, self.before)


def apply(item):
	"""
	Apply a patch (or revert one that is already applied) or unzip into item.repo. All of it or nothing.
	@return the Change
	@raise ERRORS
	"""
	repo = item.repo
	if item.is_patch:
		with open(item.path, "rb") as f:
			data = f.read()
		paths = patch_paths(repo, data)
	else:
		pairs = repos.zip_files(repo, item.path)
		paths = [p for _n, p in pairs]
	before = {p: _read(os.path.join(repo, p)) for p in paths}
	try:
		if item.is_patch:
			repos.apply_patch(repo, data, item.revert)
		else:
			repos.apply_zip(repo, item.path, pairs)
	except ERRORS:
		if not item.is_patch:                           # git apply changes nothing when it fails
			_write(repo, before)
		raise
	return Change(repo, item.name, before, {p: _read(os.path.join(repo, p)) for p in paths})


def ordered(items):
	"""@return the ticked items that change something: reverts backwards first, then the rest in order"""
	chosen = [i for i in items if i.on and i.repo and not kept(i)]
	return [i for i in chosen if i.revert][::-1] + [i for i in chosen if not i.revert]


def kept(item):
	"""@return True for a patch that is already applied and stays that way"""
	return item.is_patch and item.state == APPLIED and not item.revert
