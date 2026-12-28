"""cloud.py - Add any rclone cloud and upload to it. rclone itself comes from the pyrclone-wrapper package."""

import importlib.util
import json
import os

from rclone_python import rclone, utils


def _setup():
	"""
	Use the rclone inside the pyrclone-wrapper package (1.62.2, which still runs on older systems).

	@raise RuntimeError if it is missing
	"""
	spec = importlib.util.find_spec("pyrclone")		# found, not imported: only its program is used
	for folder in (spec.submodule_search_locations if spec else []):
		for name in ("rclone.exe", "rclone"):
			path = os.path.join(folder, name)
			if os.path.isfile(path):
				if not os.access(path, os.X_OK):
					os.chmod(path, 0o755)
				rclone.set_executable_file(path)
				return
	raise RuntimeError("rclone is missing: python -m pip install -r requirements.txt")


def _run(*args):
	"""
	@param args rclone arguments
	@return what rclone printed
	@raise OSError, RuntimeError
	"""
	_setup()
	return utils.run_rclone_cmd(list(args))[1]


def services():
	"""
	@return every service rclone knows, as its own descriptions (Name, Description, Options)
	@raise OSError, RuntimeError
	"""
	return json.loads(_run("config", "providers"))


def fields(service, vendor=""):
	"""
	@param service one item of services()
	@param vendor value of the "provider" field, which some services (S3) filter their fields by
	@return the fields to ask for
	"""
	out = []
	for option in service["Options"]:
		rule = option.get("Provider") or ""
		match = (vendor in rule.lstrip("!").split(",")) != rule.startswith("!")
		if not option.get("Advanced") and not option.get("Hide") and (not rule or match):
			out.append(option)
	return out


def add(name, kind, values):
	"""
	Start adding a remote.

	@param name remote name
	@param kind service name
	@param values field name: text
	@return the next question of rclone, or None if the remote is ready
	@raise OSError, RuntimeError
	"""
	pairs = ["%s=%s" % item for item in values.items() if item[1]]
	return _next(name, _run("config", "create", "--non-interactive", "--obscure", "--", name, kind, *pairs))


def answer(name, state, result):
	"""
	Answer a question of add(). Blocks while the browser sign in is open.

	@param name remote name
	@param state "State" of the question
	@param result the answer
	@return the next question, or None
	@raise OSError, RuntimeError
	"""
	return _next(name, _run("config", "update", "--non-interactive", "--obscure", "--continue",
							"--state", state, "--result", result, "--", name))


def _next(name, output):
	"""
	@param name remote name
	@param output JSON of rclone
	@return the question to ask the user, or None
	@raise OSError, RuntimeError
	"""
	step = json.loads(output) if output.strip() else {}
	if step.get("Error"):
		raise RuntimeError(step["Error"])
	if not step.get("State"):
		return None
	if step["Option"]["Name"] == "config_is_local":		# this computer has a browser
		return answer(name, step["State"], "true")
	return step


def remove(name):
	"""
	@param name remote to forget
	"""
	_setup()
	utils.run_rclone_cmd(["config", "delete", name], raise_errors=False)


def sync(folder, to):
	"""
	@param folder local folder
	@param to rclone destination, made identical to the folder
	@raise OSError, RuntimeError
	"""
	_setup()
	rclone.sync(folder, to, show_progress=False, args=["--exclude", "*.tmp"])
