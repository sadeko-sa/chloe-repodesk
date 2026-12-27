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
* **Restore**: `git clone repo.bundle myrepo`, then unzip `files.zip` over it.
* Git GUI, Chloe Git (asks for `chloe_git.py` once) and open folder work on the selected rows.
