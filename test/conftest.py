"""
conftest.py - Keep the temporary files of the tests in cache/, see CONTRIBUTING.md.
"""

import os

from engine import cache


def pytest_configure(config):
	"""
	Put tmp_path below cache/.
	@param config pytest configuration
	"""
	os.makedirs(cache.DEFAULT_DIR, exist_ok=True)
	config.option.basetemp = os.path.join(cache.DEFAULT_DIR, "test")
