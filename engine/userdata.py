"""
userdata.py - The folder of config.json and error.log (no Tk in here).

	Windows  %APPDATA%\\ChloeGit
	macOS    ~/Library/Application Support/ChloeGit
	Linux    $XDG_CONFIG_HOME/ChloeGit, else ~/.config/ChloeGit

Settings > General can choose another folder; userdata.json in the default folder remembers it.
"""

import json
import os
import shutil
import sys

APP_FOLDER = "ChloeRepoDesk"
OLD_FOLDERS = ("RepoDesk", "AppDesk")
"""Earlier folder names, newest first."""


def default_dir() -> str:
	"""@return the user data folder (it may not exist yet)"""
	home = os.path.expanduser("~")
	if os.name == "nt":
		base = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
	elif sys.platform == "darwin":
		base = os.path.join(home, "Library", "Application Support")
	else:
		xdg = os.environ.get("XDG_CONFIG_HOME", "")
		base = xdg if os.path.isabs(xdg) else os.path.join(home, ".config")
	return os.path.join(base, APP_FOLDER)


def _bootstrap() -> str:
	return os.path.join(default_dir(), "userdata.json")


def custom_dir() -> str:
	"""@return the folder the user chose, "" for the default one"""
	try:
		with open(_bootstrap(), encoding="utf-8") as f:
			value = json.load(f).get("userdata_dir", "")
	except (OSError, ValueError, AttributeError):
		return ""
	return value if isinstance(value, str) else ""


def userdata_dir() -> str:
	"""@return the user data folder (it may not exist yet)"""
	return custom_dir() or default_dir()


def set_userdata_dir(folder: str) -> None:
	"""Remember the chosen folder ("" = default). Nothing is moved. @raise OSError"""
	os.makedirs(default_dir(), exist_ok=True)
	with open(_bootstrap(), "w", encoding="utf-8") as f:
		json.dump({"userdata_dir": folder, "effective_dir": folder or default_dir(), "default_dir": default_dir()}, f, indent=2, ensure_ascii=False)


def _migrate() -> None:
	"""Copy the settings of an earlier folder name once; the old folder is kept."""
	new = default_dir()
	for name in OLD_FOLDERS:
		old = os.path.join(os.path.dirname(new), name)
		if os.path.isdir(old) and not os.path.exists(new):
			try:
				shutil.copytree(old, new, ignore=shutil.ignore_patterns("userdata.json"))
			except OSError:
				pass


def init() -> None:
	"""Write userdata.json if it is missing (chosen, used and default folder), so it is there from the first start."""
	_migrate()
	if not os.path.isfile(_bootstrap()):
		try:
			set_userdata_dir("")
		except OSError:
			pass
