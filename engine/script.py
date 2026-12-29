"""script.py - The panel column of RepoDesk, filled by the scripts in <user data>/script/."""

import os
import queue

from chloe_ui.dock import Dock, script_panels
from chloe_ui.script import Context, discover
from engine import userdata


class RepoContext(Context):
	"""The ctx of a RepoDesk script."""

	def __init__(self, app, script, frame):
		"""
		@param app    the App
		@param script the script of the panel
		@param frame  the frame of the panel
		"""
		super().__init__(app.root, script.path, app.posted.put, frame)
		self._app = app

	def selected(self):
		"""@return paths of the selected repositories"""
		return list(self._app.tree.selection())

	def folder(self):
		"""@return the selected repository, else the first one listed, "" if the list is empty"""
		rows = self._app.tree.selection() or self._app.tree.get_children()
		return rows[0] if rows else ""

	def on_select(self, function):
		"""Call function() whenever the selection changes, as long as the panel exists."""
		self._app.tree.bind("<<TreeviewSelect>>", lambda e, f=self.guard(function): f(), add="+")

	def log(self, text, level="info"):
		"""Write a line into the log of the app."""
		self._app.log_line(level, str(text))


def build_dock(app):
	"""
	@param app the App, after its widgets were built
	@return    the Dock, filled with the panels of the scripts
	"""
	app.posted = queue.Queue()

	def drain():
		"""Run what other threads posted."""
		while not app.posted.empty():
			app.posted.get()()
		app.root.after(100, drain)

	drain()
	dock = Dock(app.columns, app.cfg["dock"], on_change=app._save,
				on_error=lambda title, exc, _trace: app.log_line("error", "%s: %s" % (title, exc)))
	found = discover(os.path.join(userdata.userdata_dir(), "script"))
	for script in found:
		if script.error:
			app.log_line("error", "%s: %s" % (script.name, script.error))
	panels = script_panels(found, lambda s, frame: RepoContext(app, s, frame))
	dock.set_panels([p + (False,) for p in panels])          # False: no close button
	return dock
