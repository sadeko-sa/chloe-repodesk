"""
cache.py - The folder of temporary files and error.log, chosen in Settings > General (no Tk in here).
"""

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
