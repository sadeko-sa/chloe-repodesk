"""ui/app.py - The window: the list of repositories and what can be done with them."""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import time
import traceback
import urllib.parse
import webbrowser
from tkinter import filedialog, messagebox, ttk

from tkinterdnd2 import DND_FILES, TkinterDnD

from chloe_ui.dock import panel_menu
from chloe_ui import (apply_theme, hotkey, list_languages, list_themes, resolve_color, resolve_theme, set_icon,
					  set_language, set_theme, t)
import appcloud
from engine import APP_NAME, VERSION, cache, dropin, repos, userdata
from engine.action import DEFAULT_HOTKEYS
from engine.config import save_config
from ui.common import ASSET_DIR, IS_MAC, IS_WIN, open_path, write_error_log
from ui.cache_dialog import CacheSettingsDialog
from engine.script import build_dock, install, load_panels, script_dir
from ui.dialog import AboutDialog
from ui.drop_dialog import DropDialog

COLUMNS = (("changed", 90), ("since", 90), ("tag", 90), ("time", 140), ("path", 300))


def cloud_link(cloud, name):
	"""
	@param cloud cloud folder or "service:path"
	@param name uploaded ZIP or repository folder
	@return (what a click opens, text of the link); a web search for `name` in Dropbox or Google Drive
	"""
	if appcloud.is_remote(cloud):
		service, path = cloud.split(":", 1)
		web = {"dropbox": "https://www.dropbox.com/search/personal?query=", "gdrive": "https://drive.google.com/drive/search?q="}
		return web[service] + urllib.parse.quote(name), "%s:%s/%s" % (service, path.rstrip("/"), name)
	folder = os.path.abspath(os.path.expanduser(cloud))
	if not name.endswith(".zip"):
		folder = os.path.join(folder, name)
	return folder, folder


class App:
	"""
	The main window.
	"""
	def __init__(self, cfg):
		"""
		Build the window.
		@param cfg settings from load_config()
		"""
		self.cfg = cfg
		set_language(cfg["language"])
		self.root = TkinterDnD.Tk()
		self.root.attributes("-alpha", 0.0)           # hidden until loaded, see _restore_window()
		self.root.report_callback_exception = self._callback_error
		self.scanned, self.summary, self.shown = 0, "", ""
		set_theme(cfg["theme"])
		apply_theme(self.root)
		set_icon(self.root, ASSET_DIR)
		self.rows, self.busy, self.bound = {}, False, []
		self.listed = list(cfg["input"])            # folders of the list shown
		self.wanted, self.found = 0, queue.Queue()
		self.inbox, self.status = queue.Queue(), tk.StringVar()
		self.actions = {
			"repo.add": self.add_folder,
			"backup.selected": lambda: self.backup(list(self.tree.selection())),
			"backup.all": lambda: self.backup(list(self.tree.get_children())),
			"backup.zip": lambda: self.backup(list(self.tree.get_children()), as_zip=True),
			"repo.gui": lambda: self.launch(["git", "gui"]),
			"repo.chloe": self.chloe,
			"repo.folder": lambda: [open_path(p) for p in self.tree.selection()],
			"repo.patch": self.pick_patches,
			"view.refresh": self.refresh,
			"app.settings": lambda: CacheSettingsDialog(self),
			"app.open_appfolder": lambda: open_path(os.path.dirname(ASSET_DIR)),
			"app.open_userdata": lambda: open_path(userdata.userdata_dir()),
			"app.restart": self.restart,
			"app.quit": self.quit}
		self._build()
		self.dock = build_dock(self)
		self._menus()
		self._bind_hotkeys()
		self._restore_window()
		self.root.drop_target_register(DND_FILES)    # covers the widgets inside too
		self.root.dnd_bind("<<Drop>>", self._drop)

	def _build(self):
		"""
		Create the status bar, the list of repositories and the right panel.
		"""
		root = self.root
		root.title(t("app.title", version=VERSION))
		root.minsize(640, 360)
		root.protocol("WM_DELETE_WINDOW", self.quit)
		bar = ttk.Frame(root)
		bar.pack(side="bottom", fill="x", padx=8, pady=(4, 8))
		for action in ("backup.zip", "backup.all", "backup.selected", "repo.chloe", "repo.gui"):
			ttk.Button(bar, text=t("action." + action), command=self.actions[action]).pack(side="right", padx=(4, 0))
		self.git_var = tk.BooleanVar(value=self.cfg["backup_git"])
		ttk.Checkbutton(bar, text=t("field.backup_git"), variable=self.git_var,
						command=self.toggle_git).pack(side="right", padx=(4, 8))
		# the window must not get too narrow for this row: buttons, their gaps and the padding of the bar.
		buttons = bar.winfo_children()              # without the status text added below
		root.after_idle(lambda: root.minsize(max(640, sum(w.winfo_reqwidth() for w in buttons) + 5 * 4 + 12 + 16), 360))
		ttk.Label(bar, textvariable=self.status, anchor="w").pack(side="left", fill="x", expand=True)
		columns = ttk.PanedWindow(root, orient="horizontal")    # list and log left, script panels right
		columns.pack(fill="both", expand=True, padx=8, pady=(8, 4))
		outer = ttk.PanedWindow(columns, orient="vertical")     # repositories above, log below
		columns.add(outer, weight=1)
		panes = ttk.PanedWindow(outer, orient="horizontal")
		self.columns, self.outer, self.panes = columns, outer, panes
		outer.add(panes, weight=3)
		outer.add(self._log_view(outer), weight=0)    # resizing the window keeps the log height
		box, side = ttk.Frame(panes), ttk.Frame(panes, padding=(8, 0, 0, 0), width=300)
		panes.add(box, weight=1)
		panes.add(side, weight=0)
		side.grid_propagate(False)
		side.columnconfigure(1, weight=1)
		head = ttk.Frame(side)
		head.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
		self.picture = ttk.Label(head)
		self.picture.pack(side="left")
		self.title = ttk.Label(head, justify="left")
		self.title.pack(side="left", padx=(8, 0))
		self.facts = {}
		for row, key in enumerate(("path", "branch", "commit", "remote", "copy"), 1):
			ttk.Label(side, text=t("detail." + key)).grid(row=row, column=0, sticky="nw", pady=2)
			self.facts[key] = ttk.Label(side, wraplength=200, justify="left")
			self.facts[key].grid(row=row, column=1, sticky="nw", padx=(8, 0), pady=2)
		ttk.Label(side, text=t("detail.files")).grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 2))
		self.files = ttk.Treeview(side, show="tree", selectmode="none")
		self.files.grid(row=7, column=0, columnspan=2, sticky="nsew")
		side.rowconfigure(7, weight=1)
		# no expand arrow: the list is flat, so the name column starts at the left edge
		ttk.Style(root).layout("Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
			("Treeitem.image", {"side": "left", "sticky": ""}), ("Treeitem.text", {"side": "left", "sticky": ""})]})])
		self.tree = ttk.Treeview(box, columns=[c for c, _w in COLUMNS], show="tree headings")
		self.tree.heading("#0", text=t("col.name"), anchor="w")
		self.tree.column("#0", width=200, stretch=False)
		self.icons = {} # path -> PhotoImage (Tk needs the reference)
		for column, width in COLUMNS:
			self.tree.heading(column, text=t("col." + column), anchor="w")
			self.tree.column(column, width=width, stretch=column == "path")
		self._show_columns()
		scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
		self.tree.configure(yscrollcommand=scroll.set)
		scroll.pack(side="right", fill="y")
		self.tree.pack(side="left", fill="both", expand=True)
		self.tree.bind("<Double-1>", lambda e: self.actions["repo.gui"]())
		self.tree.bind("<<TreeviewSelect>>", self._details)
		for sequence in (("<Button-2>", "<Control-Button-1>") if IS_MAC else ("<Button-3>",)):
			self.tree.bind(sequence, self._popup)

	def _log_view(self, parent):
		"""
		@param parent widget that holds the view
		@return the read-only log of the program's actions, the newest line at the bottom
		"""
		frame = ttk.Frame(parent)
		self.log = tk.Text(frame, height=7, wrap="word", state="disabled", relief="flat", borderwidth=0,
						   highlightthickness=0)
		scroll = ttk.Scrollbar(frame, orient="vertical", command=self.log.yview)
		self.log.configure(yscrollcommand=scroll.set)
		scroll.pack(side="right", fill="y")
		self.log.pack(side="left", fill="both", expand=True)
		bg, fg = resolve_color(frame, "viewer", "canvas_bg"), resolve_color(frame, "viewer", "info_text")
		if bg and fg:
			self.log.configure(background=bg, foreground=fg)
		self.log.tag_configure("error", foreground=resolve_color(frame, "viewer", "error_text") or "#f85149")
		return frame

	def log_line(self, level, text, link="", label="", repo="", command=None):
		"""
		Append a line to the log.
		@param level "info" or "error"
		@param text line without the time
		@param link folder or web address that follows the text and opens on a click
		@param label shown instead of `link`
		@param repo repository whose name starts `text`; a click on the name selects it in the list
		@param command called on a click on `label`, instead of opening `link`
		"""
		self.log.configure(state="normal")
		self.log.insert("end", time.strftime("%H:%M:%S") + "  ")
		if repo:
			name = os.path.basename(repo)
			self._insert_link(name, lambda: self._select_repo(repo))
			text = text[len(name):]
		self.log.insert("end", text, level if level == "error" else "")
		if link or command:
			self._insert_link(label or link, command or (lambda: self._open_link(link)))
		self.log.insert("end", "\n")
		self.log.see("end")
		self.log.configure(state="disabled")

	def _insert_link(self, text, command):
		"""
		@param text clickable text added at the end of the log
		@param command called on a click
		"""
		tag = "link%d" % len(self.log.tag_names())        # no spaces: Tk would split the name
		self.log.tag_configure(tag, underline=True, foreground="#3b8eea")
		self.log.tag_bind(tag, "<Button-1>", lambda e: command())
		self.log.tag_bind(tag, "<Enter>", lambda e: self.log.configure(cursor="hand2"))
		self.log.tag_bind(tag, "<Leave>", lambda e: self.log.configure(cursor=""))
		self.log.insert("end", text, tag)

	def _select_repo(self, path):
		"""
		@param path repository clicked in the log
		"""
		if self.tree.exists(path):
			self.tree.selection_set(path)
			self.tree.focus(path)
			self.tree.see(path)

	def _open_link(self, link):
		"""
		@param link folder or web address clicked in the log
		"""
		if link.startswith("https://"):
			opened = webbrowser.open(link)
		else:
			opened = os.path.isdir(link) and open_path(link)
		if not opened:
			self.log_line("error", "Cannot open " + link)

	def _zoomed(self):
		"""
		@return True if the window is maximized
		"""
		try:
			return self.root.state() == "zoomed" if IS_WIN or IS_MAC else bool(self.root.attributes("-zoomed"))
		except tk.TclError:
			return False

	def _restore_window(self):
		"""
		Restore the column widths, the maximized state and then the splitters, which need the final window size.
		"""
		self.root.geometry(self.cfg["geometry"])      # after the menu and the button row, which change the size
		for column, width in self.cfg["column_width"].items():
			if column in ["#0"] + [c for c, _w in COLUMNS] and type(width) is int and width > 0:
				self.tree.column(column, width=width)
		if self.cfg["zoomed"]:
			try:
				self.root.state("zoomed") if IS_WIN or IS_MAC else self.root.attributes("-zoomed", True)
			except tk.TclError:
				pass                                    # the window manager cannot do it

		def show():
			self.root.update()                          # the window has its final size now
			self.dock.fit()
			self.root.update_idletasks()                # the dock changes the width of the list
			if self.cfg["split_h"] > 0:
				self.panes.sashpos(0, self.cfg["split_h"])
			height = self.cfg["log_height"]
			if height > 0 and self.outer.winfo_height() > height:
				self.outer.sashpos(0, self.outer.winfo_height() - height)
			self.root.update()                          # paint while still hidden
			self.root.attributes("-alpha", 1.0)
		def loaded(_event):
			self.outer.unbind("<Map>")
			self.root.after_idle(show)
		self.outer.bind("<Map>", loaded)            # the splitters have a size only from here on

	def toggle_git(self):
		"""
		Save the "Include .git" choice and show which backups are outdated by it.
		"""
		self.cfg["backup_git"] = self.git_var.get()
		self._save()

	def _show_columns(self):
		"""
		Show the columns that are not hidden.
		"""
		self.tree.configure(displaycolumns=[c for c, _w in COLUMNS if c not in self.cfg["hidden_column"]])

	def _toggle_column(self, column):
		"""
		@param column id of the column to hide or show
		"""
		hidden = self.cfg["hidden_column"]
		hidden.remove(column) if column in hidden else hidden.append(column)
		self._show_columns()
		self._save()

	def _column_menu(self, event):
		"""
		Show a menu with a check mark per column; the name column cannot be hidden.
		@param event mouse button event on a column heading
		"""
		self.popup = tk.Menu(self.root, tearoff=0)
		for column in ["name"] + [c for c, _w in COLUMNS]:
			shown = tk.BooleanVar(self.popup, value=column not in self.cfg["hidden_column"])
			self.popup.add_checkbutton(label=t("col." + column), variable=shown,
									   state="disabled" if column == "name" else "normal",
									   command=lambda c=column, keep=shown: self._toggle_column(c))
		try:
			self.popup.tk_popup(event.x_root, event.y_root)
		finally:
			self.popup.grab_release()

	def _popup(self, event):
		"""
		Show the menu of the repository under the mouse.
		A row outside the selection becomes the selection. A selected row keeps the whole selection.
		@param event mouse button event of the list
		"""
		if self.tree.identify_region(event.x, event.y) == "heading":
			self._column_menu(event)
			return
		row = self.tree.identify_row(event.y)
		if not row:
			return
		if row not in self.tree.selection():
			self.tree.selection_set(row)
		self.tree.focus(row)
		table = hotkey.merge(DEFAULT_HOTKEYS, self.cfg["hotkey"])
		self.popup = tk.Menu(self.root, tearoff=0) # a new one, so that changed shortcuts show
		for action in ("repo.gui", "repo.chloe", "repo.folder", "backup.selected", "repo.patch"):
			self.popup.add_command(label=t("action." + action), command=self.actions[action],
								   accelerator=hotkey.label(table[action], IS_MAC))
		try:
			self.popup.tk_popup(event.x_root, event.y_root)
		finally:
			self.popup.grab_release()

	def _details(self, _event=None):
		"""
		Show the first selected repository in the right panel.
		The name and path appear at once. The icon and git facts are filled in when a thread has read them,
		so that the window never waits for them.
		"""
		selected = self.tree.selection()
		self.wanted += 1
		path = selected[0] if selected else ""
		self._fill(path, {"path": path}, [], "")
		if not path:
			return
		ticket, size, dest = self.wanted, self.cfg["icon_size"], self.cfg["backup"]

		def read():
			"""
			Read the facts in a thread and queue them for the window thread.
			"""
			facts, files, icon = {"path": path}, [], ""
			try:
				icon = repos.icon(path, size)
				facts, files = repos.details(path, dest)
			except Exception as exc: # shown in the panel
				write_error_log(traceback.format_exc())
				facts = {"path": "%s\n%s" % (path, exc)}
			self.found.put((ticket, path, facts, files, icon))
		threading.Thread(target=read, daemon=True).start()
		self._receive(ticket)

	def _receive(self, ticket):
		"""
		Wait for the thread of `ticket` without blocking the window.
		Results of earlier selections are dropped.
		@param ticket number of the selection that is waited for
		"""
		if ticket != self.wanted:
			return
		while not self.found.empty():
			done, path, facts, files, icon = self.found.get()
			if done == ticket:
				self._fill(path, facts, files, self._picture(icon, self.cfg["icon_size"]))
				return
		self.root.after(30, self._receive, ticket)

	def _fill(self, path, facts, files, picture):
		"""
		Put the values into the right panel.
		@param path repository, "" to empty the panel
		@param facts texts of the labels, and "version"
		@param files uncommitted file names, at most 500 are listed
		@param picture PhotoImage of the icon, "" for none
		"""
		self.big = picture # Tk needs the reference
		self.picture.configure(image=self.big)
		name = os.path.basename(path)
		self.title.configure(text="%s\n%s" % (name, facts.get("version", "")), wraplength=max(80, 280 - self.cfg["icon_size"]))
		for key, label in self.facts.items():
			label.configure(text=facts.get(key, ""))
		self.files.delete(*self.files.get_children())
		for file in files[:500]:
			self.files.insert("", "end", text=file)

	def _picture(self, path, size):
		"""
		Scale by copying one column or row at a time, so no image larger than the source or the result is made.
		@param path PNG file, "" for none
		@param size length of the longer side of the result in px
		@return the scaled icon, "" if it cannot be read
		"""
		if not path:
			return ""
		try:
			image = tk.PhotoImage(master=self.root, file=path)
		except tk.TclError:
			return ""
		width, height = image.width(), image.height()
		side = max(width, height)
		if side == size:
			return image
		new_width, new_height = max(1, width * size // side), max(1, height * size // side)
		columns = tk.PhotoImage(master=self.root, width=new_width, height=height)
		for x in range(new_width):
			source = x * width // new_width
			columns.tk.call(columns, "copy", image, "-from", source, 0, source + 1, height, "-to", x, 0)
		result = tk.PhotoImage(master=self.root, width=new_width, height=new_height)
		for y in range(new_height):
			source = y * height // new_height
			result.tk.call(result, "copy", columns, "-from", 0, source, new_width, source + 1, "-to", 0, y)
		return result

	def _bind_hotkeys(self):
		"""
		Bind the shortcuts of the settings, replacing the earlier ones.
		"""
		for sequence in self.bound:
			self.root.unbind(sequence)
		self.bound = []
		for action, combo in hotkey.merge(DEFAULT_HOTKEYS, self.cfg["hotkey"]).items():
			for sequence in hotkey.tk_sequences(combo, IS_MAC):
				try:
					self.root.bind(sequence, lambda e, a=action: (self.actions[a](), "break")[1])
					self.bound.append(sequence)
				except tk.TclError:
					continue

	def _menus(self):
		"""
		Create the menu bar.
		"""
		table = hotkey.merge(DEFAULT_HOTKEYS, self.cfg["hotkey"])
		bar = tk.Menu(self.root)

		def menu(parent, label):
			"""
			@return a new submenu of `parent` titled with the translation of `label`
			"""
			sub = tk.Menu(parent, tearoff=0)
			parent.add_cascade(label=t(label), menu=sub)
			return sub

		def items(target, *ids):
			"""
			Add the actions `ids` to the menu `target`.
			"""
			for action in ids:
				target.add_command(label=t("action." + action), command=self.actions[action],
								   accelerator=hotkey.label(table[action], IS_MAC))

		file = menu(bar, "menu.file")
		items(file, "repo.add", "view.refresh", "backup.selected", "backup.all", "backup.zip")
		file.add_separator()
		items(file, "app.restart", "app.quit")
		items(menu(bar, "menu.repo"), "repo.gui", "repo.chloe", "repo.folder", "repo.patch")
		settings = menu(bar, "menu.settings_menu")
		for key, choices, current in (("theme", list_themes(), resolve_theme(self.cfg["theme"])),
									  ("language", list_languages(), self.cfg["language"] or "en")):
			sub, var = menu(settings, "menu." + key), tk.StringVar(value=current)
			setattr(self, key + "_var", var)
			for code, name in choices:
				sub.add_radiobutton(label=name, variable=var, value=code,
									command=lambda k=key, c=code: self.choose(k, c))
		items(settings, "app.settings")
		bar.add_cascade(label=t("menu.panel"), menu=panel_menu(bar, lambda: self.dock))
		help_menu = menu(bar, "menu.help")
		items(help_menu, "app.open_appfolder", "app.open_userdata")
		help_menu.add_command(label=t("menu.about_item"), command=lambda: AboutDialog(self))
		self.root.config(menu=bar)

	def _work(self, job):
		"""
		Run job(say) in a thread; say(...) and the end are handled in the window thread.
		@param job function to run, ignored while another one runs
		"""
		if self.busy:
			return
		self.busy = True

		def run():
			"""
			Run the job and report its end.
			"""
			try:
				job(self.inbox.put)
			except Exception as exc:                # shown in the window
				write_error_log(traceback.format_exc())
				self.inbox.put(("status", str(exc)))
				self.inbox.put(("log", ("error", str(exc))))
				appcloud.finish(True)
			self.inbox.put(("done", None))
		threading.Thread(target=run, daemon=True).start()
		self._poll()

	def _poll(self):
		"""
		Handle the messages of the job until it is done.
		"""
		while not self.inbox.empty():
			kind, value = self.inbox.get()
			if kind == "status":
				self.status.set(value)
			elif kind == "log":
				self.log_line(*value)
			elif kind == "rows":
				self._show(value)
			elif kind == "update":
				self._merge(value)
			elif kind == "errors" and value:
				messagebox.showerror(t("dlg.error"), "\n\n".join(value[:8]), parent=self.root)
			elif kind == "done":
				self.busy = False
				return
		self.root.after(100, self._poll)

	def refresh(self, errors=()):
		"""
		Scan the input folders again.
		@param errors messages to show after the scan
		"""
		cfg = dict(self.cfg, input=list(self.cfg["input"]))    # the settings of this scan
		folders, dest = cfg["input"], cfg["backup"]
		self.listed = list(folders)
		full, cloud = self.cfg["backup_git"], self.cfg["cloud"]

		def job(say):
			"""
			Find the repositories and read their state.
			"""
			say(("status", t("msg.scanning")))
			paths, rows = repos.find(folders), []
			for i, repo in enumerate(paths):
				say(("status", t("msg.scanning_repo", percent=i * 100 // len(paths), n=i + 1, count=len(paths), name=os.path.basename(repo))))
				rows.append(repos.state(repo, dest, full, cloud))
			self.scanned = time.time()
			cache.save_rows(cfg, rows, self.scanned)
			say(("rows", rows))
			say(("errors", list(errors)))
		self._work(job)

	def update_rows(self, paths, errors=()):
		"""
		Read the state of these repositories again, without scanning the folders.
		@param paths repositories that were changed
		@param errors messages to show afterwards
		"""
		paths = [p for p in paths if p in self.rows]
		dest, full, cloud = self.cfg["backup"], self.cfg["backup_git"], self.cfg["cloud"]

		def job(say):
			"""
			Read the repositories.
			"""
			say(("update", [repos.state(p, dest, full, cloud) for p in paths]))
			say(("errors", list(errors)))
		self._work(job)

	def _merge(self, rows):
		"""
		Replace the changed rows of the list and remember them.
		@param rows results of repos.state()
		"""
		self.rows.update((r["path"], r) for r in rows)
		cache.save_rows(self.cfg, list(self.rows.values()), self.scanned)
		self._show(list(self.rows.values()))

	def _show(self, rows):
		"""
		Fill the list.
		@param rows results of repos.state()
		"""
		rows.sort(key=lambda r: (r["name"].lower(), r["path"].lower()))
		self.rows = {r["path"]: r for r in rows}
		selected = self.tree.selection()
		self.tree.delete(*self.tree.get_children())
		for r in rows:
			when = t("backup.never") if r["backup"] == "never" else r["time"]
			if r["backup"] == "old":
				when = t("backup.old", time=r["time"])
			image = self._icon(r["icon"])
			self.tree.insert("", "end", iid=r["path"], text=(" " if image else "") + r["name"], image=image, values=(
				r["changed"] or "", r["since"], r["tag"], when, r["error"] or r["path"]))
		self.tree.selection_set([p for p in selected if self.tree.exists(p)])
		due = sum(r["backup"] != "ok" for r in rows)
		self.summary = t("msg.summary", count=len(rows), due=due) if self.cfg["input"] else ""
		self.shown = self.summary or t("msg.no_input")
		self.status.set(self.shown)
		self._age()

	def _age(self):
		"""
		Add how long ago the scan was to the summary, unless another message replaced it.
		"""
		if not self.summary or self.status.get() != self.shown:
			return
		minutes = int(max(0, time.time() - self.scanned) // 60)
		if minutes < 1:
			ago = t("ago.now")
		elif minutes < 60:
			ago = t("ago.minutes", n=minutes)
		elif minutes < 1440:
			ago = t("ago.hours", n=minutes // 60)
		else:
			ago = t("ago.days", n=minutes // 1440)
		self.shown = "%s - %s" % (self.summary, t("msg.scanned", ago=ago))
		self.status.set(self.shown)

	def _tick(self):
		"""
		Keep the scan age current.
		"""
		self._age()
		self.root.after(30000, self._tick)

	def _icon(self, path):
		"""
		@return the icon at `path` shrunk to about 16 px, "" if there is none or Tk cannot read it
		"""
		if not path:
			return ""
		try:
			image = tk.PhotoImage(master=self.root, file=path)
			step = max(1, -(-max(image.width(), image.height()) // 16))
			self.icons[path] = image.subsample(step) if step > 1 else image
		except tk.TclError:
			return ""
		return self.icons[path]

	def backup(self, paths, as_zip=False):
		"""
		Back up repositories, asking for the backup folder first if none is set.
		@param paths repositories
		@param as_zip True to pack them into one zip
		"""
		if not paths or self.busy:
			return
		if not self.cfg["backup"]:
			folder = filedialog.askdirectory(parent=self.root, title=t("field.backup"))
			if not folder:
				return
			self.cfg["backup"] = folder
			self._save()
		dest, errors = self.cfg["backup"], []
		full, cloud = self.cfg["backup_git"], self.cfg["cloud"]

		def job(say):
			"""
			Back up one repository after another, collecting the errors.
			"""
			def progress(i, path):
				text = t("msg.backup", n=i, count=len(paths), name=os.path.basename(path))
				say(("status", text))
			def saved(i, path):
				"""
				Log one finished repository.
				"""
				line = "%s: %s" % (os.path.basename(path), repos.backup_size([path], dest))
				if not as_zip:
					say(("log", ("info", line + " -> ", repos.target(path, os.path.abspath(dest)), "", path)))
					return
				say(("log", ("info", line, "", "", path)))
				if i == len(paths):
					say(("log", ("info", "Writing " + repos.ALL_ZIP + ("" if not cloud else " and uploading it"))))
			say(("log", ("info", t("msg.backup_start", count=len(paths)))))
			if as_zip:
				try:
					errors.extend(repos.backup_zip(paths, dest, full, cloud, progress, saved))
				except (OSError, RuntimeError) as exc:
					errors.append(str(exc))
				finish(say)
				return
			for i, path in enumerate(paths, 1):
				progress(i, path)
				try:
					repos.backup(path, dest, full, cloud)
					saved(i, path)
				except (OSError, RuntimeError) as exc:
					errors.append("%s: %s" % (path, exc))
			finish(say)

		def finish(say):
			"""
			Log the sizes and the result.
			"""
			appcloud.finish(errors)
			for error in errors:
				say(("log", ("error", error)))
			if errors:
				say(("log", ("error", t("msg.failed", count=len(errors)))))
				return
			full_dest = os.path.abspath(dest)
			done = t("msg.done", count=len(paths), size=repos.backup_size(paths, dest, as_zip))
			if as_zip:
				say(("log", ("info", done)))
				say(("log", ("info", "%s: %s" % (repos.ALL_ZIP, repos.backup_size(paths, dest, True)))))
				say(("log", ("info", "Backed up to ", full_dest)))
			else:
				say(("log", ("info", done + " -> ", full_dest)))
			if cloud:
				names = [repos.ALL_ZIP] if as_zip else [os.path.basename(repos.target(p, full_dest)) for p in paths]
				for name in names:
					say(("log", ("info", "Cloud: ",) + cloud_link(cloud, name)))
		self._work(job)
		self._after_backup(paths, errors)

	def _after_backup(self, paths, errors):
		"""
		Update the rows once the backup is done.
		@param paths repositories of the backup
		@param errors messages of the backup
		"""
		if self.busy:
			self.root.after(200, self._after_backup, paths, errors)
		else:
			self.update_rows(paths, errors)

	def add_folder(self):
		"""
		Ask for an input folder and scan it.
		"""
		folder = filedialog.askdirectory(parent=self.root)
		if folder and folder not in self.cfg["input"]:
			self.cfg["input"].append(folder)
			self._save()
			self.refresh()

	def _drop(self, event):
		"""
		Install dropped scripts and preview dropped zips and patches after the drag has ended, so that the source program does not wait.
		@param event drop event with the file names
		@return the drop action
		"""
		self.root.after_idle(self.dropped, list(self.root.tk.splitlist(event.data)))
		return event.action

	def dropped(self, files):
		"""
		Sort dropped files: .py files are scripts, the rest goes to the preview.
		@param files dropped files
		"""
		scripts = [f for f in files if f.lower().endswith(".py")]
		if scripts:
			self.install_scripts(scripts)
		others = [f for f in files if f not in scripts]
		if others:
			self.preview(others)

	def install_scripts(self, files):
		"""
		Ask for each script, copy it to the script folder and reload the panels.
		@param files .py files
		"""
		done = False
		for file in files:
			name = os.path.basename(file)
			target = os.path.join(script_dir(), name)
			replaces = os.path.exists(target) and not os.path.samefile(file, target)
			text = t("msg.script_replace" if replaces else "msg.script_install", name=name)
			if not messagebox.askyesno(APP_NAME, text, default="no", parent=self.root):
				continue
			try:
				install(file)
			except (OSError, ValueError) as exc:
				self.log_line("error", "%s: %s" % (name, exc))
				continue
			self.log_line("info", t("msg.script_installed", name=name))
			done = True
		if done:
			load_panels(self, self.dock)

	def pick_patches(self):
		"""
		Ask for patch and zip files.
		"""
		files = filedialog.askopenfilenames(parent=self.root, filetypes=[("Patch / ZIP", "*.patch *.diff *.zip"), ("*", "*")])
		if files:
			self.preview(list(self.root.tk.splitlist(files)))

	def preview(self, files):
		"""
		Find the repository of each file and show what Apply would do.
		@param files dropped files, other types are named in the log
		"""
		for file in files:
			if not file.lower().endswith(dropin.TYPES):
				self.log_line("error", "%s: %s" % (os.path.basename(file), t("msg.drop_type")))
		files = [f for f in files if f.lower().endswith(dropin.TYPES)]
		paths = list(self.tree.get_children())
		if not files:
			return
		if self.busy or not paths:
			self.log_line("error", t("msg.drop_busy" if self.busy else "msg.no_input"))
			return
		found = []

		def job(say):
			"""
			Check the files; git is too slow for the window thread.
			"""
			say(("status", t("msg.checking")))
			found.extend(dropin.plan(files, paths))

		def wait():
			"""
			Open the window when the check is done.
			"""
			if self.busy:
				self.root.after(50, wait)
				return
			self.status.set(self.shown)
			if found:
				DropDialog(self.root, found, paths, self.apply_items)
		self._work(job)
		wait()

	def apply_items(self, items):
		"""
		Apply the ticked files. A failure does not stop the others, except later patches of the same repository.
		@param items dropin.Item of the preview
		"""
		if self.busy:
			self.log_line("error", t("msg.drop_busy"))
			return
		changes, failed = [], set()
		for item in items:
			if item.on and item.repo and dropin.kept(item):
				self.log_line("info", "%s: %s" % (item.name, t("msg.already")))
		for item in dropin.ordered(items):
			if item.is_patch and item.repo in failed:
				self.log_line("error", "%s: %s" % (item.name, t("msg.skipped")))
				continue
			try:
				change = dropin.apply(item)
			except dropin.ERRORS as exc:
				write_error_log(traceback.format_exc())
				self.log_line("error", "%s: %s" % (item.name, exc))
				if item.is_patch:
					failed.add(item.repo)
				continue
			changes.append(change)
			self._log_change(change, "msg.reverted_one" if item.revert else "msg.applied")
		if len(changes) > 1:
			self.log_line("info", t("msg.applied_all", count=len(changes)) + "  ", label=t("btn.revert_all"),
						  command=lambda: self.revert(changes[::-1]))
		if changes:
			self.update_rows(sorted({c.repo for c in changes}))

	def _log_change(self, change, key, label="btn.patch_revert"):
		"""
		@param change dropin.Change
		@param key text of the log line
		@param label text of the link that takes it back
		"""
		name = os.path.basename(change.repo)
		self.log_line("info", "%s: %s  " % (name, t(key, count=len(change.after), patch=change.name)), repo=change.repo,
					  label=t(label), command=lambda: self.revert([change], label))

	def revert(self, changes, label="btn.patch_revert"):
		"""
		Take changes back, newest first.
		@param changes dropin.Change list
		@param label link that was clicked, to offer the opposite one
		"""
		if self.busy:
			self.log_line("error", t("msg.drop_busy"))
			return
		again = label == "btn.patch_again"
		done = []
		for change in changes:
			try:
				redo = change.revert()
			except dropin.ERRORS as exc:
				self.log_line("error", "%s: %s" % (change.name, exc))
				continue
			done.append(change.repo)
			self._log_change(redo, "msg.applied" if again else "msg.reverted_one",
							 "btn.patch_revert" if again else "btn.patch_again")
		if done:
			self.update_rows(sorted(set(done)))

	def launch(self, command):
		"""
		Start a program in every selected repository.
		@param command program and arguments
		"""
		for path in self.tree.selection():
			try:
				subprocess.Popen(command + ([path] if command[0] != "git" else []), cwd=path,
								 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
			except OSError as exc:
				messagebox.showerror(t("dlg.error"), str(exc), parent=self.root)

	def chloe(self):
		"""
		Open the selected repositories in Chloe Git, asking for chloe_git.py once.
		"""
		script = self.cfg["chloe_git"]
		if not os.path.isfile(script):
			script = filedialog.askopenfilename(parent=self.root, title="chloe_git.py", filetypes=[("Python", "*.py")])
			if not script:
				return
			self.cfg["chloe_git"] = script
			self._save()
		self.launch([sys.executable, script])

	def _save(self):
		"""
		@return True if the settings were saved
		"""
		try:
			save_config(self.cfg)
			return True
		except OSError as exc:
			messagebox.showerror(t("dlg.error"), t("msg.save_failed", error=exc), parent=self.root)
			return False

	def choose(self, key, code):
		"""
		Change a setting from the menu and offer a restart.
		@param key setting name
		@param code new value
		"""
		if code != self.cfg[key]:
			self.cfg[key] = code
			if self._save():
				self.offer_restart()

	def apply_settings(self):
		"""
		Apply changed settings.
		"""
		self._menus()
		self._bind_hotkeys()
		if self.cfg["input"] != self.listed:
			self.refresh()

	def offer_restart(self):
		"""
		Restart the program if the user agrees.
		"""
		if messagebox.askyesno(APP_NAME, t("msg.restart"), parent=self.root):
			self.restart()

	def restart(self):
		"""
		Quit and start the program again.
		"""
		self.quit()
		subprocess.Popen([sys.executable, os.path.abspath(sys.argv[0])], close_fds=True)

	def _callback_error(self, kind, value, tb):
		"""
		Log and show an error of a Tk callback.
		"""
		write_error_log("".join(traceback.format_exception(kind, value, tb)))
		messagebox.showerror(t("dlg.error"), "%s: %s" % (kind.__name__, value), parent=self.root)

	def quit(self):
		"""
		Save the settings and close the window.
		"""
		self.cfg["zoomed"] = self._zoomed()
		if not self.cfg["zoomed"]:                      # keep the size to go back to
			self.cfg["geometry"] = self.root.geometry()
		self.cfg["split_h"] = self.panes.sashpos(0)
		if self.outer.winfo_height() > 1:
			self.cfg["log_height"] = self.outer.winfo_height() - self.outer.sashpos(0)
		self.cfg["column_width"] = {c: self.tree.column(c, "width") for c in ["#0"] + [c for c, _w in COLUMNS]}
		self.dock.save()
		self._save()
		self.root.destroy()

	def run(self):
		"""
		Show the last scan, or scan if there is none, and run the window until it is closed.
		"""
		saved = cache.load_rows(self.cfg)
		if saved:
			rows, self.scanned = saved
			self._show(rows)
		else:
			self.refresh()
		self._tick()
		self.root.mainloop()
