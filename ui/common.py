"""ui/common.py - Console and DPI setup, error.log, file manager."""

import os
import subprocess
import sys
import time
import tkinter as tk
import traceback
from tkinter import ttk

from engine import userdata
from chloe_ui import t
from chloe_ui.system import ERROR_LOG, detach_console, install_error_log, open_path, set_default_log, show_file, win_setup, write_error_log

set_default_log(lambda: userdata.userdata_dir())

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "asset")
"""Folder of the program icons."""

