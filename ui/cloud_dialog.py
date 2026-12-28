"""cloud_dialog.py - Sign in to a cloud."""

import os
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

import appcloud
from chloe_ui import Dialog, t
from engine import userdata

HELP = {"dropbox": "https://www.dropbox.com/developers/apps", "gdrive": "https://console.cloud.google.com/apis/credentials"}
STEPS = {
	"dropbox": "Create app > Scoped access > App folder.\nPermissions: enable files.content.write, Submit.\n"
			   "Settings: add redirect URI http://localhost:53682/\nCopy the App key.",
	"gdrive": "Enable the Google Drive API.\nOAuth consent screen: External, then Publish app.\n"
			  "Credentials > OAuth client ID > Desktop app.\nCopy the client ID and secret."}


class CloudDialog(Dialog):
	"""Modal; `result` is the Cloud field text after a sign in, else None."""

	def __init__(self, parent):
		super().__init__(parent, "tab.cloud")
		self.result, self.thread, self.error = None, None, None
		self.cancel = threading.Event()
		self.cloud = appcloud.Cloud(os.path.join(userdata.userdata_dir(), "cloud.json"))
		self.resizable(False, False)
		page = ttk.Frame(self, padding=12)
		page.pack(fill="both", expand=True)
		self.name, self.ident, self.secret = tk.StringVar(value="dropbox"), tk.StringVar(), tk.StringVar()
		box = ttk.Combobox(page, textvariable=self.name, values=list(appcloud.SERVICES), state="readonly", width=44)
		rows = (("field.service", box), ("field.client_id", ttk.Entry(page, textvariable=self.ident, width=46)),
				("field.client_secret", ttk.Entry(page, textvariable=self.secret, width=46, show="*")))
		for row, (label, widget) in enumerate(rows):
			ttk.Label(page, text=t(label)).grid(row=row, column=0, sticky="w", pady=3)
			widget.grid(row=row, column=1, sticky="we", padx=(12, 0), pady=3)
		self.steps = self._text(page, 3)
		self.status = self._text(page, 4)
		bar = ttk.Frame(page)
		bar.grid(row=5, column=0, columnspan=2, sticky="e")
		ttk.Button(bar, text=t("btn.help"), command=self._help).pack(side="left", padx=(0, 24))
		self.ok = ttk.Button(bar, text=t("btn.sign_in"), command=self._sign_in)
		self.ok.pack(side="left", padx=(0, 6))
		ttk.Button(bar, text=t("btn.cancel"), command=self._close).pack(side="left")
		box.bind("<<ComboboxSelected>>", lambda e: self._picked())
		self.bind("<Escape>", lambda e: self._close())
		self.protocol("WM_DELETE_WINDOW", self._close)
		self._picked()
		self.show(focus=self.ok, close_keys=False)		# centered on the parent

	def _text(self, page, row):
		"""@return read only text in the theme's colors; select and Ctrl+C, or right click to copy all"""
		style = ttk.Style(self)
		box = tk.Text(page, height=1, width=56, wrap="word", relief="flat", borderwidth=0, highlightthickness=0,
					  font="TkDefaultFont", foreground=style.lookup("TLabel", "foreground") or "black",
					  background=style.lookup("TFrame", "background") or self.cget("background"))
		box.grid(row=row, column=0, columnspan=2, sticky="w", pady=(10, 0))

		def copy_all(event):
			self.clipboard_clear()
			self.clipboard_append(box.get("1.0", "end-1c"))

		box.bind("<Button-1>", lambda e: box.focus_set())
		box.bind("<Button-2>" if self.tk.call("tk", "windowingsystem") == "aqua" else "<Button-3>", copy_all)
		return box

	def _show(self, box, text):
		"""Put text into a box of _text(); an empty box is hidden."""
		box.configure(state="normal")
		box.delete("1.0", "end")
		box.insert("1.0", text)
		box.configure(state="disabled", height=min(8, max(text.count("\n") + 1, len(text) // 55 + 1)))
		box.grid() if text else box.grid_remove()

	def _picked(self):
		ident, secret = self.cloud.client(self.name.get())
		self.ident.set(ident)
		self.secret.set(secret)
		self._show(self.steps, STEPS[self.name.get()])
		self._show(self.status, "")

	def _help(self):
		webbrowser.open(HELP[self.name.get()])

	def _sign_in(self):
		name, ident, secret = self.name.get(), self.ident.get().strip(), self.secret.get().strip()
		if not ident or (name == "gdrive" and not secret):
			self._show(self.status, t("msg.need_key"))
			return
		self.ok.state(["disabled"])
		self._show(self.status, t("msg.waiting"))

		def work():
			try:
				self.cloud.sign_in(name, ident, secret, self.cancel)
			except Exception as exc:		# shown by the window
				self.error = exc

		self.thread = threading.Thread(target=work, daemon=True)
		self.thread.start()
		self._poll(name)

	def _poll(self, name):
		if self.thread.is_alive():
			self.after(200, self._poll, name)
		elif self.cancel.is_set():
			self.destroy()
		elif self.error:
			self._show(self.status, str(self.error))
			self.error = None
			self.ok.state(["!disabled"])
		else:
			self.result = name + ":backups"
			self.destroy()

	def _close(self):
		self.cancel.set()
		if not (self.thread and self.thread.is_alive()):
			self.destroy()
