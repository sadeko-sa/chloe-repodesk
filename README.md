<p align="center">
  <img width="48" height="48" alt="icon_48" src="https://github.com/user-attachments/assets/01a3a12a-6af3-4613-a42c-3f36d5c32578" />
</p>
<h1 align="center">Chloe RepoDesk</h1>

<p align="center">
    <a href="LICENSE">
        <img src="https://img.shields.io/github/license/sadeko-sa/chloe-repodesk" alt="License">
    </a>
    <img src="https://img.shields.io/badge/python-%3E%3D3.8-34D058" alt="Python 3.8+">
</p>

Lists every git repository in your folders and backs them up. Python 3.8+, Tkinter, git.

# Install and run
    python -m pip install -r requirements.txt
    python chloe_repodesk.py

# Screenshot
<img width="1250" height="709" alt="sdfsdfsdfsdfsdf" src="https://github.com/user-attachments/assets/63fe90f3-4874-4389-9dbd-911350924a39" />

# Usage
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
* **Apply patches and ZIPs**: drop any number of `.patch`, `.diff` or changed-file `.zip` files on the window. One
  preview shows the repository of each, then **Apply**. The repository comes from the file name (`<repo>.patch`,
  `<repo>-changed.zip`), else from the content if exactly one repository fits; otherwise pick it in the window.
  Nothing is committed. The log has **Revert** and **Revert all** links until the program closes.
* **Scripts**: drop a `.py` panel script on the window. After a confirmation it is copied to `script/` in the user\n  data folder and the panels are reloaded.\n* **Scan cache**: the list of the last scan is shown at start, with its age. Folders are scanned again only on F5
  or when the folder list changes. Applying or backing up updates just the rows concerned.
* **Restore**: `git clone repo.bundle myrepo`, then unzip `files.zip` over it.
* Git GUI, Chloe Git (asks for `chloe_git.py` once) and open folder work on the selected rows.
