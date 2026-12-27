"""
cache_dialog.py - The Settings window with the cache folder row in the General tab.
"""

import os
from tkinter import filedialog

from chloe_ui import add_lang_dir, set_log_folder
from engine import cache
from ui.dialog import SettingsDialog

add_lang_dir(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lang", "cache"))


class CacheSettingsDialog(SettingsDialog):
	"""
	SettingsDialog with a cache folder.
	"""

	def _page(self, key):
		"""
		Remember the General tab.
		@param key language entry of the tab title
		@return the new tab
		"""
		page = super()._page(key)
		if key == "tab.general":
			self.general = page
		return page

	def _tab_general(self, cfg):
		"""
		Add the cache folder row below the user data folder, moving the later rows down.
		@param cfg settings
		"""
		super()._tab_general(cfg)
		for widget in self.general.grid_slaves():
			row = int(widget.grid_info()["row"])
			if row >= 2:
				widget.grid_configure(row=row + 2)
		self.cache_var = self.userdata_var.__class__(value=cfg.get("cache_dir", ""))
		self._entry_row(self.general, 2, "field.cache_dir", self.cache_var, self._pick_cache_dir, "hint.cache_dir",
						fallback=lambda: cache.cache_dir(self.app.cfg))

	def _pick_cache_dir(self):
		"""
		Let the user pick the cache folder.
		"""
		path = filedialog.askdirectory(parent=self, initialdir=self.cache_var.get() or cache.cache_dir(self.app.cfg))
		if path:
			self.cache_var.set(path)

	def _ok(self):
		"""
		Put the cache folder into the settings, let SettingsDialog save them, then use the folder.
		"""
		cfg = self.app.cfg
		folder = self.cache_var.get().strip()
		cfg["cache_dir"] = os.path.abspath(os.path.expanduser(folder)) if folder else ""
		super()._ok()
		set_log_folder(cache.use(cfg))
