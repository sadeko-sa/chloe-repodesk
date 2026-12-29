# Chloe RepoDesk
Lists every git repository in your folders and backs them up. Python 3.8+, Tkinter, git.

    python -m pip install -r requirements.txt
    python chloe_repodesk.py

* **Add folder** (Ctrl+O) or Settings > General: the folders to scan (4 levels deep).
* The list is sorted by name and shows uncommitted files, commits since the last tag, latest tag,
  last backup. A repository's icon is shown if it has `icon*.png` in `asset/`, `assets/`, `icons/` or its top folder.
* **Back up** writes `<backup folder>/<repo>-<id>/`: `repo.bundle` (all branches and tags, test restored) and
  `files.zip` (uncommitted and new files, `DELETED.txt`, `git-config.txt`). Ignored files are not saved. Of the
  stashes only the latest is saved. Submodules and LFS files are not in the bundle.
* **Back up all ZIP** (Ctrl+Alt+B): the same backups, then packed into `<backup folder>/repodesk-backup.zip`. With a
  cloud set, only that zip is copied there. Restore: unzip it, then restore a repository folder as below.
* **Backup .git** (checkbox in the main window): `files.zip` holds `.git/` and the uncommitted files, without a bundle.
  Restore: unzip into an empty folder, run `git ls-files -d -z | git checkout-index -z --stdin` (Git Bash),
  then delete the files listed in `DELETED.txt`. Worktrees, submodules and shared clones still use the bundle.
* **Cloud** (Settings > Cloud): each backup is also copied to a folder, or to Dropbox or Google Drive after
  **Sign in to a cloud...** (the bundled `appcloud` library). Each service needs your own
  free app key; the sign-in window shows the steps. Sign-ins are kept in `cloud.json` in the user data folder.
* **Apply a ZIP**: drop a ZIP of changed files on the window to overwrite those files in the selected repository
  (asks first).
* **Patches**: drop a `.patch` or `.diff` on the window (or Repository > Apply or revert patch...) to change the
  selected repository's files, without a commit. An applied patch is offered for revert. The log has a
  **Revert** link until the program closes; later, open the same patch again. A patch that does not fit changes nothing.
* **Scan cache**: the list of the last scan is shown at start, with its age. Press F5 to scan again.
* **Restore**: `git clone repo.bundle myrepo`, then unzip `files.zip` over it.
* Git GUI, Chloe Git (asks for `chloe_git.py` once) and open folder work on the selected rows.
