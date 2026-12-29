"""drop_dialog.py - The preview of dropped zips and patches."""

import os
import tkinter as tk
from tkinter import ttk

from chloe_ui import Dialog, ok_cancel, t
from engine import dropin


class DropDialog(Dialog):
	"""One row per file. A click on the file name ticks it; the box below sets the repository of the row,
	and the button beside it takes an already applied patch back."""

	def __init__(self, parent, items, paths, apply):
		"""
		@param parent main window
		@param items  result of dropin.plan()
		@param paths  repositories
		@param apply  called with the items when Apply is clicked
		"""
		super().__init__(parent, "drop.title")
		self.items, self.done = items, apply
		names = [os.path.basename(p) for p in paths]
		# the folder is added where two repositories share a name
		self.choices = {(n if names.count(n) == 1 else "%s  (%s)" % (n, p)): p for n, p in zip(names, paths)}
		self.labels = {p: label for label, p in self.choices.items()}
		body = ttk.Frame(self, padding=12)
		body.pack(fill="both", expand=True)
		self.tree = ttk.Treeview(body, columns=("repo", "status"), height=min(12, max(4, len(items))),
								 selectmode="browse")
		for column, key, width in (("#0", "drop.file", 280), ("repo", "drop.repo", 180), ("status", "drop.status", 360)):
			self.tree.heading(column, text=t(key), anchor="w")
			self.tree.column(column, width=width)
		self.tree.pack(fill="both", expand=True)
		# the selected file by name, and under it the repository it goes into
		self.filename = ttk.Label(body, anchor="w")
		self.filename.pack(fill="x", pady=(8, 0))
		row = ttk.Frame(body)
		row.pack(fill="x", pady=8)
		ttk.Label(row, text=t("drop.pick")).pack(side="left")
		self.pick = ttk.Combobox(row, state="readonly", values=sorted(self.choices, key=str.lower), width=40)
		self.pick.pack(side="left", padx=8)
		# reverting is asked for by its own button, so that a tick never means two things
		self.undo = ttk.Button(row, command=self._revert)
		self.undo.pack(side="right")
		# the shared row keeps the order of every other dialog: Apply on the left, Cancel at the right edge
		ok_cancel(body, self._apply, self.destroy).pack(fill="x")
		self.ok = self.ok_button                       # _fill() puts the number of ticked files on it
		for i, _item in enumerate(items):
			self.tree.insert("", "end", iid=str(i))
		self.tree.bind("<Button-1>", self._click)
		self.tree.bind("<space>", lambda e: self._toggle(self.tree.focus()))
		self.tree.bind("<<TreeviewSelect>>", self._selected)
		self.pick.bind("<<ComboboxSelected>>", self._picked)
		self.bind("<Return>", lambda e: self._apply())
		# start on the first row that needs a decision
		first = next((str(i) for i, item in enumerate(items) if not item.repo), "0")
		self.tree.selection_set(first)
		self.tree.focus(first)
		self._fill()
		self.show(focus=self.tree)

	def _fill(self):
		"""Show the state of every row and the number on the Apply button."""
		for i, item in enumerate(self.items):
			status = t("drop." + ("reverting" if item.revert else item.state), count=len(item.files))
			self.tree.item(str(i), text="%s %s" % ("\u2611" if item.on else "\u2610", item.name),
						   values=(self.labels.get(item.repo, ""), status + (" - " + item.note if item.note else "")))
		count = len(dropin.ordered(self.items))         # only the rows that change something
		self.ok.configure(text=t("drop.apply", count=count), state="normal" if count else "disabled")
		self._button()

	def _button(self):
		"""Label the revert button for the selected row; only an applied patch can use it."""
		item = next((self.items[int(row)] for row in self.tree.selection()), None)
		usable = item is not None and item.is_patch and item.state == dropin.APPLIED
		self.undo.configure(text=t("drop.keep" if usable and item.revert else "drop.revert"),
							state="normal" if usable else "disabled")

	def _revert(self):
		"""Switch the selected applied patch between being reverted and being left alone."""
		for row in self.tree.selection():
			item = self.items[int(row)]
			item.revert = not item.revert
			item.on = True                              # an unticked row would ignore the choice
			self._fill()

	def _toggle(self, row):
		"""Tick or untick a row that can do something."""
		if row:
			item = self.items[int(row)]
			if item.state not in (dropin.NO, dropin.CHOOSE):
				item.on = not item.on
				item.revert = item.revert and item.on       # unticking also drops a requested revert
				self._fill()

	def _click(self, event):
		"""A click in the first column ticks."""
		if self.tree.identify_column(event.x) == "#0":
			self._toggle(self.tree.identify_row(event.y))

	def _selected(self, _event=None):
		"""Show the repository of the selected row in the box."""
		for row in self.tree.selection():
			self.pick.set(self.labels.get(self.items[int(row)].repo, ""))
			self.filename.configure(text=t("drop.name", name=self.items[int(row)].name))
		self._button()

	def _picked(self, _event=None):
		"""Check the selected file against the chosen repository."""
		for row in self.tree.selection():
			dropin.inspect(self.items[int(row)], self.choices[self.pick.get()])
			dropin.settle(self.items)
			self._fill()

	def _apply(self):
		"""Close, then apply the ticked rows."""
		if dropin.ordered(self.items):
			self.destroy()
			self.done(self.items)
