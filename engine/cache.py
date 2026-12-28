"""
cache.py - The folder of temporary files and error.log, chosen in Settings > General (no Tk in here).
"""

import json
import os
import tempfile

from . import config

DEFAULT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")
"""
cache/ in the app folder, used while no other folder is chosen.
"""

config.DEFAULTS["cache_dir"] = "" # import this module before load_config()


def cache_dir(cfg):
	"""
	@param cfg settings
	@return the chosen cache folder, else DEFAULT_DIR
	"""
	return cfg.get("cache_dir") or DEFAULT_DIR


def _rows_path(cfg):
	"""@return path of the file with the last scan"""
	return os.path.join(cache_dir(cfg), "repos.json")


def _rows_key(cfg):
	"""@return the settings a scan depends on"""
	return [cfg["input"], cfg["backup"], cfg["backup_git"], cfg["cloud"]]


def save_rows(cfg, rows, scanned):
	"""
	Remember a scan. A cache that cannot be written is skipped: the next start scans again.

	@param cfg settings used for the scan
	@param rows results of repos.state()
	@param scanned time of the scan, seconds since the epoch
	"""
	path = _rows_path(cfg)
	try:
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path + ".tmp", "w", encoding="utf-8") as f:
			json.dump({"key": _rows_key(cfg), "time": scanned, "rows": rows}, f)    # ASCII, safe for any file name
		os.replace(path + ".tmp", path)
	except OSError:
		pass


def load_rows(cfg):
	"""
	@param cfg settings
	@return (rows of repositories that still exist, scan time), None if there is no scan for these settings
	"""
	try:
		with open(_rows_path(cfg), encoding="utf-8") as f:
			data = json.load(f)
		if data["key"] != _rows_key(cfg):
			return None
		fields = {"path", "name", "changed", "since", "tag", "backup", "time", "error", "icon"}
		if not all(fields <= set(row) for row in data["rows"]):
			return None
		return [row for row in data["rows"] if os.path.isdir(row["path"])], float(data["time"])
	except (OSError, ValueError, KeyError, TypeError):
		return None


def use(cfg):
	"""
	Create the cache folder and send temporary files to it.
	A folder that cannot be created, such as one on a missing drive, falls back to DEFAULT_DIR.
	@param cfg settings
	@return the folder in use
	"""
	for folder in (cache_dir(cfg), DEFAULT_DIR):
		try:
			os.makedirs(folder, exist_ok=True)
		except OSError:
			continue
		tempfile.tempdir = folder
		return folder
	return DEFAULT_DIR
