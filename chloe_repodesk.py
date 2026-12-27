#!/usr/bin/env python3
"""chloe_repodesk.py - Overview and backup of the git repositories in your folders. Needs Python 3.8+, Tkinter and git."""

from engine import cache, userdata
from engine.config import load_config


def main():
	"""
	Start the program.
	"""
	from chloe_ui import set_log_folder
	from ui.common import detach_console, install_error_log, win_setup
	detach_console(__file__, "CHLOE_REPODESK_KEEP_CONSOLE")
	userdata.init()
	set_log_folder(cache.DEFAULT_DIR)
	install_error_log()
	cfg = load_config()
	set_log_folder(cache.use(cfg))
	win_setup("ChloeRepoDesk")
	from ui.app import App                      # after win_setup(): DPI settings must come before Tk
	App(cfg).run()


if __name__ == "__main__":
	main()
