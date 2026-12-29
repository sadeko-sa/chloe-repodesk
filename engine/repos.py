"""repos.py - Find repositories, read their state and back them up (no Tk in here)."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile

import appcloud
from . import userdata

SKIP = {"node_modules", "venv", "__pycache__"}
STAMP = "backup.json"
ALL_ZIP, ALL_OK = "repodesk-backup.zip", "repodesk-backup.ok"


def git(repo, *args, check=True):
	"""@return the output of git. @raise RuntimeError if it fails and `check`"""
	done = subprocess.run(["git", "-c", "core.quotepath=off", "-C", repo] + list(args), stdin=subprocess.DEVNULL,
						  capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
	if check and done.returncode:
		raise RuntimeError(done.stderr.decode("utf-8", "replace").strip())
	return done.stdout.decode("utf-8", "surrogateescape") if not done.returncode else ""


def find(folders, depth=4):
	"""@return the repositories in the folders, not looking inside a repository"""
	found = {}
	for top in folders:
		top = os.path.abspath(top)
		for root, dirs, files in os.walk(top):
			if ".git" in dirs or ".git" in files:
				found[os.path.normcase(root)] = root
				dirs[:] = []
			elif root[len(top):].count(os.sep) >= depth:
				dirs[:] = []
			else:
				dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
	return sorted(found.values())


def _standalone(repo):
	"""
	@param repo repository folder
	@return True if .git is a folder that holds all its objects (not a worktree, submodule or shared clone)
	"""
	folder = os.path.join(repo, ".git")
	return os.path.isdir(folder) and not os.path.exists(os.path.join(folder, "objects", "info", "alternates"))


def _dirty(repo):
	"""@return (changed or new files that exist, deleted files)"""
	born = git(repo, "rev-parse", "-q", "--verify", "HEAD", check=False)
	names = git(repo, "ls-files", "-z", "-o", "--exclude-standard").split("\0")
	if born:
		names += git(repo, "diff", "--name-only", "--no-renames", "-z", "HEAD").split("\0")
	else:
		names += git(repo, "ls-files", "-z").split("\0")
	names = sorted(set(filter(None, names)))
	here = [n for n in names if os.path.lexists(os.path.join(repo, n))]
	return here, [n for n in names if n not in here]


def _signature(repo, here, gone, full):
	"""
	@param repo repository folder
	@param here changed or new files
	@param gone deleted files
	@param full True if .git is part of the backup
	@return hash that changes with a ref, the config, an uncommitted file or `full`
	"""
	parts = [git(repo, "show-ref", "--head", check=False), git(repo, "config", "--local", "--list", check=False)]
	for name in here:
		info = os.lstat(os.path.join(repo, name))
		parts.append("%s %d %d" % (name, info.st_size, info.st_mtime_ns))
	if full:
		parts.append("+.git")
	return hashlib.sha1("\n".join(parts + gone).encode("utf-8", "surrogateescape")).hexdigest()


def target(repo, dest):
	"""@return the backup folder of a repository (the same name in two places does not collide)"""
	key = hashlib.sha1(os.path.normcase(repo).encode("utf-8", "surrogateescape")).hexdigest()[:8]
	return os.path.join(dest, "%s-%s" % (os.path.basename(repo), key))


def _stamp(repo, dest):
	"""
	@param repo repository folder
	@param dest backup folder
	@return content of the backup stamp, {} if there is none
	"""
	try:
		with open(os.path.join(target(repo, dest), STAMP), encoding="utf-8") as f:
			return json.load(f)
	except (OSError, ValueError):
		return {}


def icon(repo, size=0):
	"""@return the path of the smallest usual PNG icon of a repository (icon_<size>.png, else the largest, if `size` is given), "" if there is none"""
	for folder in ("asset", "assets", "icons", ""):
		names = ["icon_%d.png" % n for n in (16, 24, 32, 48, 64, 128, 256, 512)] + ["icon.png"]
		for name in ["icon_%d.png" % size] + names[::-1] if size else names:
			path = os.path.join(repo, folder, name)
			if os.path.isfile(path):
				return path
	return ""


def zip_files(repo, archive):
	"""
	The files of a zip of changed files. A top folder that wraps everything (project name) is left out.

	@param repo repository folder
	@param archive zip file
	@return list of (name in the zip, path in the repository)
	@raise OSError, RuntimeError, ValueError  if the zip is damaged or a path leaves the repository or enters .git
	"""
	with zipfile.ZipFile(archive) as z:
		bad = z.testzip()
		if bad:
			raise ValueError("damaged: " + bad)
		names = [n for n in z.namelist() if not n.endswith(("/", "\\")) and not n.startswith("__MACOSX/")]
	pairs = [(n, n.replace("\\", "/")) for n in names]
	tops = {p.split("/")[0] for _n, p in pairs}
	if len(tops) == 1 and all("/" in p for _n, p in pairs):
		top = tops.pop()
		inner = [(n, p[len(top) + 1:]) for n, p in pairs]
		if not os.path.isdir(os.path.join(repo, top)) and (
				top == os.path.basename(repo) or any(os.path.isfile(os.path.join(repo, p)) for _n, p in inner)):
			pairs = inner
	root = os.path.join(os.path.realpath(repo), "")
	for name, path in pairs:
		parts = [part.rstrip(". ").lower() for part in path.split("/")]
		if (os.path.isabs(path) or ":" in path or ".." in path.split("/") or ".git" in parts or "git~1" in parts
				or not os.path.realpath(os.path.join(root, path)).startswith(root)):
			raise ValueError("unsafe path: " + name)
	return pairs


def apply_zip(repo, archive, pairs):
	"""
	Write the files of a zip into a repository, replacing existing ones.

	@param repo repository folder
	@param archive zip file
	@param pairs result of zip_files()
	@raise OSError, RuntimeError
	"""
	with zipfile.ZipFile(archive) as z:
		for name, path in pairs:
			full = os.path.join(repo, path)
			os.makedirs(os.path.dirname(full), exist_ok=True)
			with z.open(name) as source, open(full, "wb") as out:
				shutil.copyfileobj(source, out)


def _git_apply(repo, data, *args):
	"""Run `git apply` on the patch `data` (bytes), so that what was checked is what gets applied."""
	return subprocess.run(["git", "-c", "core.quotepath=off", "-C", repo, "apply"] + list(args), input=data,
						  capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def check_patch(repo, data):
	"""
	What a patch can do to the working files. git refuses paths that leave the repository or enter .git.

	@param repo repository folder
	@param data content of a .patch or .diff file
	@return (True if it can be applied, True if it can be reverted, list of its files)
	@raise OSError, RuntimeError  with the message of git if it can do neither
	"""
	forward = _git_apply(repo, data, "--check")
	apply, revert = not forward.returncode, not _git_apply(repo, data, "--check", "-R").returncode
	if not apply and not revert:
		raise RuntimeError(forward.stderr.decode("utf-8", "replace").strip())
	stats = _git_apply(repo, data, "--numstat", "-z").stdout.decode("utf-8", "replace")
	return apply, revert, [s.split("\t", 2)[2] for s in stats.split("\0") if s.count("\t") >= 2]


def apply_patch(repo, data, reverse=False):
	"""
	Apply or revert a patch in the working files, without a commit. All of it or nothing.

	@raise OSError, RuntimeError
	"""
	done = _git_apply(repo, data, *(["-R"] if reverse else []))
	if done.returncode:
		raise RuntimeError(done.stderr.decode("utf-8", "replace").strip())


def backup_size(paths, dest, as_zip=False):
	"""@return the size of the backups of the repositories (of the zip if `as_zip`) as readable text"""
	if as_zip:
		files = [os.path.join(os.path.abspath(dest), ALL_ZIP)]
	else:
		files = [os.path.join(target(p, os.path.abspath(dest)), n) for p in paths for n in ("repo.bundle", "files.zip")]
	size = sum(os.path.getsize(f) for f in files if os.path.isfile(f))
	for unit in ("B", "KB", "MB"):
		if size < 1024:
			break
		size /= 1024
	else:
		unit = "GB"
	return "%d B" % size if unit == "B" else "%.1f %s" % (size, unit)


def details(repo, dest):
	"""@return (dict of facts, list of uncommitted files) of one repository. @raise OSError, RuntimeError"""
	here, gone = _dirty(repo)
	facts = {"path": repo,
			 "version": git(repo, "describe", "--tags", "--always", check=False).strip(),
			 "branch": git(repo, "branch", "--show-current", check=False).strip(),
			 "commit": git(repo, "log", "-1", "--date=short", "--format=%h %ad %an%n%s", check=False).strip(),
			 "remote": "\n".join(git(repo, "config", "--get-regexp", r"^remote\..*\.url$", check=False).split()[1::2]),
			 "copy": target(repo, dest) if dest and _stamp(repo, dest) else ""}
	return facts, sorted(here + ["- " + n for n in gone])


def state(repo, dest, full=False, cloud=""):
	"""
	@param repo repository folder
	@param dest backup folder, "" if none
	@param full True if .git is part of the backup
	@param cloud cloud folder or "service:path", "" if none
	@return dict of one repository; "backup" is "never", "old" or "ok"; "error" is set if it cannot be read
	"""
	row = {"path": repo, "name": os.path.basename(repo), "changed": 0, "since": "", "tag": "", "backup": "never",
		   "time": "", "error": "", "icon": icon(repo)}
	try:
		here, gone = _dirty(repo)
		row["changed"] = len(here) + len(gone)
		row["tag"] = git(repo, "describe", "--tags", "--abbrev=0", check=False).strip()
		span = row["tag"] + "..HEAD" if row["tag"] else "HEAD"
		row["since"] = git(repo, "rev-list", "--count", span, check=False).strip() or "0"
		stamp = _stamp(repo, dest) if dest else {}
		if stamp:
			row["time"] = stamp.get("time", "")
			same = stamp.get("signature") == _signature(repo, here, gone, full and _standalone(repo))
			row["backup"] = "ok" if same and (not cloud or stamp.get("cloud") == cloud) else "old"
	except (OSError, RuntimeError) as exc:
		row["error"] = str(exc)
	return row


def _add_git(z, repo):
	"""
	Add .git with its empty folders (git needs them), without lock files.

	@param z open ZipFile
	@param repo repository folder
	@raise OSError
	"""
	for root, _dirs, files in os.walk(os.path.join(repo, ".git")):
		z.write(root, os.path.relpath(root, repo))
		for name in files:
			if not name.endswith(".lock"):
				full = os.path.join(root, name)
				z.write(full, os.path.relpath(full, repo))


def _write_stamp(path, data):
	"""
	@param path stamp file
	@param data content
	@raise OSError
	"""
	with open(path, "w", encoding="utf-8") as f:
		json.dump(data, f)


def upload(folder, cloud):
	"""
	Copy one backup folder to the cloud. `cloud` is a folder or "dropbox:path" or "gdrive:path".

	@param folder backup folder of one repository
	@param cloud cloud folder or "service:path"
	@raise OSError, RuntimeError
	"""
	name = os.path.basename(folder)
	if appcloud.is_remote(cloud):
		store = appcloud.Cloud(os.path.join(userdata.userdata_dir(), "cloud.json"))
		store.sync(folder, cloud.rstrip("/") + "/" + name, ["repo.bundle", "files.zip", STAMP])
		return
	to = os.path.join(os.path.abspath(os.path.expanduser(cloud)), name)
	if os.path.realpath(to) == os.path.realpath(folder):
		return
	os.makedirs(to, exist_ok=True)
	if os.path.exists(os.path.join(to, STAMP)):
		os.remove(os.path.join(to, STAMP))
	for item in ("repo.bundle", "files.zip", STAMP):	# stamp last
		source, copy = os.path.join(folder, item), os.path.join(to, item)
		if os.path.isfile(source):
			shutil.copyfile(source, copy + ".tmp")
			os.replace(copy + ".tmp", copy)
		elif os.path.exists(copy):
			os.remove(copy)


def backup(repo, dest, full=False, cloud=""):
	"""
	Write into target(): files.zip (uncommitted files) with either repo.bundle (all refs) and the config, or,
	if `full`, the whole .git folder. The history is tested before it replaces the old backup. Worktrees,
	submodules and shared clones always use the bundle.

	@param repo repository folder
	@param dest backup folder
	@param full True to include .git
	@param cloud cloud folder or "service:path" to copy to, "" if none
	@raise OSError, RuntimeError
	"""
	here, gone = _dirty(repo)
	full = full and _standalone(repo)
	signature = _signature(repo, here, gone, full)
	folder = target(repo, os.path.abspath(dest))
	os.makedirs(folder, exist_ok=True)
	stamp, bundle, files = (os.path.join(folder, n) for n in (STAMP, "repo.bundle", "files.zip"))
	has_commit = not full and bool(git(repo, "show-ref", check=False))
	if has_commit:
		git(repo, "bundle", "create", bundle + ".tmp", "--all")
		with tempfile.TemporaryDirectory() as tmp:
			git(repo, "clone", "-q", "--mirror", bundle + ".tmp", os.path.join(tmp, "test"))
			git(os.path.join(tmp, "test"), "fsck", "--connectivity-only")
	with zipfile.ZipFile(files + ".tmp", "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
		for name in here:
			path = os.path.join(repo, name)
			if os.path.isfile(path):
				z.write(path, name)
			elif os.path.isdir(path):                   # nested repository or submodule
				for root, _dirs, inner in os.walk(path):
					for f in inner:
						inside = os.path.join(root, f)
						z.write(inside, os.path.relpath(inside, repo))
		if gone:
			z.writestr("DELETED.txt", "\n".join(gone) + "\n")
		config = os.path.join(repo, ".git", "config")
		if full:
			_add_git(z, repo)
		elif os.path.isfile(config):
			z.write(config, "git-config.txt")
	with zipfile.ZipFile(files + ".tmp") as z:
		if z.testzip():
			raise RuntimeError("files.zip is damaged")
		if full:
			with tempfile.TemporaryDirectory() as tmp:
				z.extractall(tmp, [n for n in z.namelist() if n.startswith(".git/")])
				git(tmp, "fsck", "--connectivity-only")
	if os.path.exists(stamp):
		os.remove(stamp)                                # no "ok" for a half replaced backup
	if has_commit:
		os.replace(bundle + ".tmp", bundle)
	elif os.path.exists(bundle):
		os.remove(bundle)                               # a stale bundle must not get restored
	os.replace(files + ".tmp", files)
	data = {"path": repo, "time": time.strftime("%Y-%m-%d %H:%M"), "signature": signature}
	_write_stamp(stamp, data)
	if cloud:
		upload(folder, cloud)                           # "cloud" is recorded only after a successful copy
		_write_stamp(stamp, dict(data, cloud=cloud))


def backup_zip(paths, dest, full=False, cloud="", say=None, done=None):
	"""
	Back up the repositories and pack their backup folders into one ALL_ZIP in `dest`. The old zip is kept if
	any repository fails. Only the zip goes to the cloud.

	@param paths repository folders
	@param dest backup folder
	@param full True to include .git
	@param cloud cloud folder or "service:path", "" if none
	@param say called with (number, repository folder) before each backup
	@param done called with (number, repository folder) after each successful backup
	@return list of error messages, empty if the zip was written
	@raise OSError, RuntimeError  if the zip cannot be written or copied
	"""
	errors = []
	for i, repo in enumerate(paths, 1):
		if say:
			say(i, repo)
		try:
			backup(repo, dest, full)
		except (OSError, RuntimeError) as exc:
			errors.append("%s: %s" % (repo, exc))
		else:
			if done:
				done(i, repo)
	if errors:
		return errors
	dest = os.path.abspath(dest)
	whole = os.path.join(dest, ALL_ZIP)
	folders = [target(repo, dest) for repo in paths]
	with zipfile.ZipFile(whole + ".tmp", "w", zipfile.ZIP_STORED, strict_timestamps=False) as z:    # already packed
		for folder in folders:
			for item in ("repo.bundle", "files.zip", STAMP):
				source = os.path.join(folder, item)
				if os.path.isfile(source):
					z.write(source, os.path.join(os.path.basename(folder), item))
	with zipfile.ZipFile(whole + ".tmp") as z:
		if z.testzip():
			raise RuntimeError(ALL_ZIP + " is damaged")
	os.replace(whole + ".tmp", whole)
	if not cloud:
		return errors
	_write_stamp(os.path.join(dest, ALL_OK), {"time": time.strftime("%Y-%m-%d %H:%M")})
	if appcloud.is_remote(cloud):
		store = appcloud.Cloud(os.path.join(userdata.userdata_dir(), "cloud.json"))
		store.sync(dest, cloud, [ALL_ZIP, ALL_OK])
	else:
		to = os.path.abspath(os.path.expanduser(cloud))
		os.makedirs(to, exist_ok=True)
		if os.path.realpath(to) != os.path.realpath(dest):
			for item in (ALL_ZIP, ALL_OK):
				copy = os.path.join(to, item)
				shutil.copyfile(os.path.join(dest, item), copy + ".tmp")
				os.replace(copy + ".tmp", copy)
	for folder in folders:
		stamp = os.path.join(folder, STAMP)
		with open(stamp, encoding="utf-8") as f:
			data = json.load(f)
		_write_stamp(stamp, dict(data, cloud=cloud))
	return errors
