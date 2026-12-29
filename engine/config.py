"""config.py - config.json in the user data folder (no Tk in here)."""

import json
import os

from chloe_ui import hotkey
from . import userdata
from .action import DEFAULT_HOTKEYS

DEFAULTS = {"language": "", "theme": "", "geometry": "1180x520", "zoomed": False, "split_h": 0, "split_v": 0, "log_height": 0,
			"column_width": {}, "hidden_column": [], "hotkey": {}, "settings_tab": 0, "icon_size": 32,
			"input": [], "backup": "", "chloe_git": "",
			"backup_git": False, "cloud": "", "dock": {}}


ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def config_path():
	"""@return path of config.json"""
	return os.path.join(userdata.userdata_dir(), "config.json")


def load_config():
	"""@return the defaults overridden by the saved entries of the right type"""
	try:
		with open(config_path(), encoding="utf-8") as f:
			data = json.load(f)
	except (OSError, ValueError):
		data = {}
	if not isinstance(data, dict):
		data = {}
	cfg = {k: data[k] if type(data.get(k)) is type(v) else type(v)(v) for k, v in DEFAULTS.items()}
	if cfg["icon_size"] not in ICON_SIZES:
		cfg["icon_size"] = 32
	cfg["theme"] = cfg["theme"] or "dark_os"         # "" = not chosen yet
	cfg["input"] = [p for p in cfg["input"] if isinstance(p, str)]
	cfg["hotkey"] = hotkey.overrides(DEFAULT_HOTKEYS, hotkey.merge(DEFAULT_HOTKEYS, cfg["hotkey"]))
	return cfg


def save_config(cfg):
	"""
	@param cfg settings
	@raise OSError
	"""
	path = config_path()
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path + ".tmp", "w", encoding="utf-8") as f:
		json.dump(cfg, f, indent=2, ensure_ascii=False)
	os.replace(path + ".tmp", path)
