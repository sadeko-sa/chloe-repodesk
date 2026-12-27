"""Backend of Chloe RepoDesk: no Tk in here."""

import os
import re
import subprocess

APP_NAME = "Chloe RepoDesk"


def _read_version() -> str:
	"""
	Program version from git: the VERSION file of an export (git describe, written by the export tools), else
	`git describe --tags --always` of a checkout, else "dev".
	"""
	root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	try:
		with open(os.path.join(root, "VERSION"), encoding="utf-8") as f:
			text = f.read().strip()
		if text:
			return text
	except OSError:
		pass
	try:
		flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
		out = subprocess.run(["git", "describe", "--tags", "--always"], cwd=root, stdin=subprocess.DEVNULL,
							 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5, creationflags=flags)
		text = out.stdout.decode("utf-8", "replace").strip()
		if out.returncode == 0 and text:
			return text
	except (OSError, subprocess.SubprocessError):
		pass
	return "dev"


VERSION = _read_version()
"""Program version, e.g. v0.1.0-20-g1f5de1e; see _read_version()."""


def pep440(version: str) -> str:
	"""
	The generated version as a PEP 440 version for pyproject.toml (the only version there is: it has no version of its own).
	`git describe` text, with or without a prefix such as `appname-`: v0.1.0 gives 0.1.0, v0.1.0-51-g2cf2e7d gives
	0.1.0.post51+g2cf2e7d; a bare commit id or "dev" (no tag to count from) gives 0+g<id> / 0+dev.
	"""
	m = re.search(r"(?:^|[^0-9A-Za-z])v?(\d+(?:\.\d+)*)(?:-(\d+)-g([0-9a-f]+))?(?:-dirty)?$", version.strip())
	if m:
		release, count, commit = m.groups()
		return "%s.post%s+g%s" % (release, count, commit) if count and int(count) else release
	local = re.sub(r"[^0-9A-Za-z]+", ".", version.strip()).strip(".").lower()
	return "0+%s" % local if local else "0+dev"


PEP440 = pep440(VERSION)
"""VERSION as a PEP 440 version; pyproject.toml takes its version from here (dynamic = version)."""
