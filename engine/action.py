"""action.py - Ids and default shortcuts of what the user can trigger (no Tk in here)."""

ACTIONS = (
	("repo.add", "Ctrl+O"),
	("backup.selected", "Ctrl+B"),
	("backup.all", "Ctrl+Shift+B"),
	("backup.zip", "Ctrl+Alt+B"),
	("repo.gui", "Ctrl+G"),
	("repo.chloe", "Ctrl+E"),
	("repo.folder", "Ctrl+Shift+O"),
	("repo.patch", ""),
	("view.refresh", "F5"),
	("app.settings", "Ctrl+Alt+S"),
	("app.open_appfolder", ""),
	("app.open_userdata", "Ctrl+Shift+U"),
	("app.restart", "Ctrl+Alt+Shift+R"),
	("app.quit", "Ctrl+W"),
)
DEFAULT_HOTKEYS = dict(ACTIONS)
