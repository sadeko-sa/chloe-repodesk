"""ui/dialog.py - The dialog base, the About and Settings windows and the shortcut recorder."""

import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import chloe_ui
from chloe_ui import hotkey
from chloe_ui.system import library_version
from engine import APP_NAME, VERSION, userdata
from engine.action import ACTIONS, DEFAULT_HOTKEYS
from engine.config import ICON_SIZES, config_path, save_config
from ui.common import IS_MAC, open_path
from chloe_ui import list_languages, resolve_language, t
from chloe_ui import ThemeDialog, list_themes, resolve_theme
from chloe_ui import Dialog, ShortcutDialog, ok_cancel



def build_about(page):
	"""Fill a frame with the program name and version and the facts about this installation."""
	ttk.Label(page, text="%s %s" % (APP_NAME, VERSION), font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
	ttk.Label(page, text=t("about.description"), wraplength=420, justify="left").pack(anchor="w", pady=(4, 12))
	grid = ttk.Frame(page)
	grid.pack(anchor="w")
	rows = (("about.python", sys.version.split()[0]), ("about.tk", str(tk.TkVersion)),
			("about.userdata", userdata.userdata_dir()), ("about.config", config_path()))
	rows += (("about.library", library_version(chloe_ui, os.path.dirname(os.path.dirname(os.path.abspath(__file__))), t("about.bundled"))),)
	for row, (key, value) in enumerate(rows):
		ttk.Label(grid, text=t(key)).grid(row=row, column=0, sticky="nw", pady=2)
		ttk.Label(grid, text=value, wraplength=340, justify="left").grid(row=row, column=1, sticky="w", padx=(12, 0), pady=2)


class AboutDialog(Dialog):
	"""The About window of the Help menu."""

	def __init__(self, app):
		"""
		Build the dialog.
		"""
		super().__init__(app.root, "dlg.about")
		frm = ttk.Frame(self, padding=14)
		frm.pack(fill="both", expand=True)
		buttons = ttk.Frame(frm)
		buttons.pack(side="bottom", fill="x", pady=(12, 0))
		ok = ttk.Button(buttons, text=t("btn.ok"), command=self.destroy)
		ok.pack(side="right")
		build_about(frm)
		self.show(ok, self.destroy)


class SettingsDialog(Dialog):
	"""Settings with the tabs General, Hotkey, Appearance, Language and About. OK saves, Cancel drops changes."""

	def __init__(self, app):
		"""
		Build the dialog.
		"""
		super().__init__(app.root, "dlg.settings")
		self.app, cfg = app, app.cfg
		self.table = hotkey.merge(DEFAULT_HOTKEYS, cfg["hotkey"])
		frm = ttk.Frame(self, padding=10)
		frm.pack(fill="both", expand=True)
		ok_cancel(frm, self._ok, self.destroy).pack(side="bottom", fill="x", pady=(10, 0))
		self.nb = ttk.Notebook(frm)
		self.nb.pack(fill="both", expand=True)
		self._tab_general(cfg)
		self._tab_cloud(cfg)
		self._tab_hotkeys()
		self._tab_appearance(cfg)
		self._tab_language(cfg)
		build_about(self._page("tab.about"))
		if 0 <= cfg["settings_tab"] < self.nb.index("end"):
			self.nb.select(cfg["settings_tab"])
		self.nb.bind("<<NotebookTabChanged>>", self._tab_changed)
		self.show()

	def _tab_changed(self, _event=None):
		"""Remember the open tab so the next Settings window opens on it."""
		self.app.cfg["settings_tab"] = self.nb.index(self.nb.select())

	def _page(self, key):
		"""
		@param name text key of the tab
		@return the new tab page
		"""
		page = ttk.Frame(self.nb, padding=14)
		self.nb.add(page, text=t(key))
		return page

	def _entry_row(self, page, row, label, var, pick=None, hint=None, pick_key="btn.pick", fallback=None):
		"""
		One settings row: label, entry, Pick button and, for a folder row, an Open button beside Pick.

		@param fallback  folder the Open button shows when the entry is empty (a function returning the path);
						 None = no Open button on this row
		"""
		ttk.Label(page, text=t(label)).grid(row=row, column=0, sticky="w", pady=(10, 2))
		ttk.Entry(page, textvariable=var, width=42).grid(row=row, column=1, sticky="we", padx=(12, 4), pady=(10, 2))
		if pick:
			ttk.Button(page, text=t(pick_key), command=pick).grid(row=row, column=2, pady=(10, 2))
		if fallback:
			ttk.Button(page, text=t("btn.open"), command=lambda: self._open_folder(var, fallback)).grid(
				row=row, column=3, padx=(4, 0), pady=(10, 2))
		if hint:
			ttk.Label(page, text=t(hint), wraplength=420, justify="left").grid(
				row=row + 1, column=1, columnspan=2, sticky="w", padx=(12, 0))

	def _tab_general(self, cfg):
		"""The user data folder."""
		page = self._page("tab.general")
		page.columnconfigure(1, weight=1)
		self.userdata_var = tk.StringVar(value=userdata.custom_dir())	  # "" = the default folder of the OS
		self._entry_row(page, 0, "field.userdata_dir", self.userdata_var, self._pick_userdata_dir, "hint.userdata_dir",
						fallback=userdata.userdata_dir)
		ttk.Label(page, text=t("field.input")).grid(row=2, column=0, sticky="nw", pady=(10, 2))
		# a list, not one text field: every separator character is valid in a folder name
		self.inputs = ttk.Treeview(page, show="tree", height=5)
		self.inputs.grid(row=2, column=1, sticky="we", padx=(12, 4), pady=(10, 2))
		for path in cfg["input"]:
			self.inputs.insert("", "end", text=path)
		side = ttk.Frame(page)
		side.grid(row=2, column=2, sticky="n", pady=(10, 2))
		def add():
			"""
			Ask for an input folder and list it.
			"""
			path = filedialog.askdirectory(parent=self)
			if path and path not in [self.inputs.item(i, "text") for i in self.inputs.get_children()]:
				self.inputs.insert("", "end", text=path)
		ttk.Button(side, text=t("btn.add"), command=add).pack(fill="x")
		ttk.Button(side, text=t("btn.remove"), command=lambda: self.inputs.delete(*self.inputs.selection())).pack(fill="x", pady=(4, 0))
		self.backup_var, self.chloe_var = tk.StringVar(value=cfg["backup"]), tk.StringVar(value=cfg["chloe_git"])
		ask = lambda var, f=filedialog.askdirectory: (lambda p: p and var.set(p))(f(parent=self))
		self._entry_row(page, 4, "field.backup", self.backup_var, lambda: ask(self.backup_var))
		self._entry_row(page, 5, "field.chloe", self.chloe_var, lambda: ask(self.chloe_var, filedialog.askopenfilename))

	def _tab_cloud(self, cfg):
		"""
		Where backups are uploaded.

		@param cfg settings
		"""
		page = self._page("tab.cloud")
		page.columnconfigure(1, weight=1)
		self.cloud_var = tk.StringVar(value=cfg["cloud"])
		ask = lambda: (lambda p: p and self.cloud_var.set(p))(filedialog.askdirectory(parent=self))
		self._entry_row(page, 0, "field.cloud", self.cloud_var, ask, "hint.cloud")
		ttk.Button(page, text=t("btn.add_cloud"), command=self._add_cloud).grid(
			row=2, column=1, sticky="w", padx=(12, 0), pady=(8, 0))

	def _add_cloud(self):
		"""
		Add a cloud and put it into the Cloud field.
		"""
		try:
			from ui.cloud_dialog import CloudDialog		# loaded when first used
			value = CloudDialog(self).result
		except (ImportError, OSError, RuntimeError) as exc:
			messagebox.showerror(t("dlg.error"), str(exc), parent=self)
			return
		if value:
			self.cloud_var.set(value)
		self.grab_set()

	def _open_folder(self, var, fallback):
		"""
		Show a folder in the file manager; it is made first if it does not exist yet. A failure is shown.

		@param var	   the entry of the row; its text is the folder, expanded (~) and made absolute
		@param fallback  function returning the folder to show when the entry is empty
		"""
		text = var.get().strip()
		folder = os.path.abspath(os.path.expanduser(text)) if text else fallback()
		try:
			os.makedirs(folder, exist_ok=True)
		except OSError as exc:
			messagebox.showerror(t("dlg.error"), t("msg.open_failed", error=exc), parent=self)
			return
		if not open_path(folder):
			messagebox.showerror(t("dlg.error"), t("msg.open_failed", error=folder), parent=self)

	def _pick_userdata_dir(self):
		"""Let the user pick the folder that holds config.json, the session folder, the scripts and error.log."""
		path = filedialog.askdirectory(parent=self, initialdir=self.userdata_var.get() or userdata.userdata_dir())
		if path:
			self.userdata_var.set(path)

	# ----------------------------------------------------------------- #
	# Hotkeys
	# ----------------------------------------------------------------- #

	def _tab_hotkeys(self):
		"""
		The shortcut list.
		"""
		page = self._page("tab.hotkey")
		page.columnconfigure(0, weight=1)
		page.rowconfigure(0, weight=1)
		self.keys = ttk.Treeview(page, columns=("action", "key"), show="headings", height=12, selectmode="browse")
		self.keys.heading("action", text=t("col.action"), anchor="w")
		self.keys.heading("key", text=t("col.shortcut"), anchor="w")
		self.keys.column("action", width=260)
		self.keys.column("key", width=140)
		self.keys.grid(row=0, column=0, columnspan=3, sticky="nsew")
		self.keys.bind("<Double-1>", lambda e: self._change())
		for action, _default in ACTIONS:
			self.keys.insert("", "end", iid=action)
		self._show_keys()
		ttk.Button(page, text=t("btn.change"), command=self._change).grid(row=1, column=0, sticky="w", pady=(8, 0))
		ttk.Button(page, text=t("btn.clear"), command=self._clear).grid(row=1, column=1, sticky="w", pady=(8, 0))
		ttk.Button(page, text=t("btn.reset_keys"), command=self._reset_keys).grid(row=1, column=2, sticky="e",
																				  pady=(8, 0))

	def _show_keys(self):
		"""
		Show the shortcuts of the table.
		"""
		for action in self.table:
			self.keys.item(action, values=(t("action." + action), hotkey.label(self.table[action], IS_MAC)))

	def _change(self):
		"""
		Set the shortcut of the focused action.
		"""
		action = self.keys.focus()
		if not action:
			return
		combo = ShortcutDialog(self, action, self.table[action]).result
		if not combo:
			return
		for other in hotkey.actions_in(self.table, [combo]):
			if other != action:
				if not messagebox.askyesno(t("dlg.shortcut"), t("msg.shortcut_taken", key=hotkey.label(combo, IS_MAC),
																action=t("action." + other)), parent=self):
					return
				self.table[other] = ""
		self.table[action] = combo
		self._show_keys()

	def _clear(self):
		"""
		Remove the shortcut of the focused action.
		"""
		action = self.keys.focus()
		if action:
			self.table[action] = ""
			self._show_keys()

	def _reset_keys(self):
		"""
		Restore the default shortcuts.
		"""
		self.table = dict(DEFAULT_HOTKEYS)
		self._show_keys()

	# ----------------------------------------------------------------- #
	# Appearance, language
	# ----------------------------------------------------------------- #

	def _tab_appearance(self, cfg):
		"""
		Theme and icon size.
		@param cfg settings
		"""
		page = self._page("tab.appearance")
		page.columnconfigure(1, weight=1)
		self.theme_var = tk.StringVar()
		ttk.Label(page, text=t("field.theme")).grid(row=0, column=0, sticky="w", pady=6)
		self.theme_box = ttk.Combobox(page, textvariable=self.theme_var, state="readonly", width=30)
		self.theme_box.grid(row=0, column=1, sticky="w", padx=(12, 0))
		ttk.Button(page, text=t("btn.theme_edit"), command=self._edit_theme).grid(
			row=1, column=1, sticky="w", padx=(12, 0), pady=(8, 0))
		self._show_themes(cfg["theme"])
		self.size_var = tk.StringVar(value=str(cfg["icon_size"]))
		ttk.Label(page, text=t("field.icon_size")).grid(row=2, column=0, sticky="w", pady=(10, 6))
		ttk.Combobox(page, textvariable=self.size_var, state="readonly", width=8,
					 values=[str(n) for n in ICON_SIZES]).grid(row=2, column=1, sticky="w", padx=(12, 0), pady=(10, 6))

	def _tab_language(self, cfg):
		"""
		Language choice.
		@param cfg settings
		"""
		page = self._page("tab.language")
		page.columnconfigure(1, weight=1)
		self.langs = list_languages()
		self.lang_var = tk.StringVar()
		ttk.Label(page, text=t("field.language")).grid(row=0, column=0, sticky="w", pady=6)
		self.lang_box = ttk.Combobox(page, textvariable=self.lang_var, state="readonly", width=30,
									 values=[n for _c, n in self.langs])
		self.lang_box.grid(row=0, column=1, sticky="w", padx=(12, 0))
		names = dict(self.langs)
		self.lang_var.set(names.get(cfg["language"], names.get("en", cfg["language"])))

	def _show_themes(self, code):
		"""
		Refill the theme list.
		@param code theme to select
		"""
		self.themes = list_themes()
		self.theme_box.configure(values=[n for _c, n in self.themes])
		self.theme_var.set(dict(self.themes).get(code, code))

	@staticmethod
	def _picked(box, items, default):
		"""@return the code chosen in a combobox, or `default` if nothing matches"""
		i = box.current()
		return items[i][0] if 0 <= i < len(items) else default

	def _edit_theme(self):
		"""
		Open the theme editor.
		"""
		dlg = ThemeDialog(self, self._picked(self.theme_box, self.themes, self.app.cfg["theme"]))
		if dlg.result:
			self._show_themes(dlg.result)

	# ----------------------------------------------------------------- #
	# OK
	# ----------------------------------------------------------------- #

	def _ok(self):
		"""Copy everything into the config, save, apply what works at once, close."""
		app, cfg = self.app, self.app.cfg
		old = (resolve_language(cfg["language"]), resolve_theme(cfg["theme"]))
		chosen = self.userdata_var.get().strip()
		chosen = os.path.abspath(os.path.expanduser(chosen)) if chosen else ""
		cfg["hotkey"] = hotkey.overrides(DEFAULT_HOTKEYS, self.table)
		cfg["language"] = resolve_language(self._picked(self.lang_box, self.langs, cfg["language"]))
		cfg["theme"] = resolve_theme(self._picked(self.theme_box, self.themes, cfg["theme"]))
		cfg["input"] = [self.inputs.item(i, "text") for i in self.inputs.get_children()]
		cfg["backup"], cfg["chloe_git"] = self.backup_var.get().strip(), self.chloe_var.get().strip()
		cfg["cloud"] = self.cloud_var.get().strip()
		cfg["icon_size"] = int(self.size_var.get())
		try:
			if chosen != userdata.custom_dir():
				userdata.set_userdata_dir(chosen)
			save_config(cfg)
		except OSError as exc:
			messagebox.showerror(t("dlg.error"), t("msg.save_failed", error=exc), parent=self)
			return
		app.apply_settings()
		self.destroy()
		if old != (cfg["language"], cfg["theme"]):
			app.offer_restart()
