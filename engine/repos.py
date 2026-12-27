"""repos.py - Find repositories, read their state and back them up (no Tk in here)."""

import hashlib
import json
import os
import subprocess
import tempfile
import time
import zipfile

SKIP = {"node_modules", "venv", "__pycache__"}
STAMP = "backup.json"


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


def _signature(repo, here, gone):
	"""Changes when a ref, the config or an uncommitted file changes."""
	parts = [git(repo, "show-ref", "--head", check=False), git(repo, "config", "--local", "--list", check=False)]
	for name in here:
		info = os.lstat(os.path.join(repo, name))
		parts.append("%s %d %d" % (name, info.st_size, info.st_mtime_ns))
	return hashlib.sha1("\n".join(parts + gone).encode("utf-8", "surrogateescape")).hexdigest()


def target(repo, dest):
	"""@return the backup folder of a repository (the same name in two places does not collide)"""
	key = hashlib.sha1(os.path.normcase(repo).encode("utf-8", "surrogateescape")).hexdigest()[:8]
	return os.path.join(dest, "%s-%s" % (os.path.basename(repo), key))


def _stamp(repo, dest):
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


def state(repo, dest):
	"""@return dict of one repository; "backup" is "never", "old" or "ok"; "error" is set if it cannot be read"""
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
			row["backup"] = "ok" if stamp.get("signature") == _signature(repo, here, gone) else "old"
	except (OSError, RuntimeError) as exc:
		row["error"] = str(exc)
	return row


def backup(repo, dest):
	"""
	Write repo.bundle (all refs), files.zip (uncommitted files) and config into target(). The bundle is test
	restored before it replaces the old one.

	@raise OSError, RuntimeError
	"""
	here, gone = _dirty(repo)
	signature = _signature(repo, here, gone)
	folder = target(repo, os.path.abspath(dest))
	os.makedirs(folder, exist_ok=True)
	stamp, bundle, files = (os.path.join(folder, n) for n in (STAMP, "repo.bundle", "files.zip"))
	has_commit = bool(git(repo, "show-ref", check=False))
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
						full = os.path.join(root, f)
						z.write(full, os.path.relpath(full, repo))
		if gone:
			z.writestr("DELETED.txt", "\n".join(gone) + "\n")
		config = os.path.join(repo, ".git", "config")
		if os.path.isfile(config):
			z.write(config, "git-config.txt")
	with zipfile.ZipFile(files + ".tmp") as z:
		if z.testzip():
			raise RuntimeError("files.zip is damaged")
	if os.path.exists(stamp):
		os.remove(stamp)                                # no "ok" for a half replaced backup
	if has_commit:
		os.replace(bundle + ".tmp", bundle)
	os.replace(files + ".tmp", files)
	with open(stamp, "w", encoding="utf-8") as f:
		json.dump({"path": repo, "time": time.strftime("%Y-%m-%d %H:%M"), "signature": signature}, f)
