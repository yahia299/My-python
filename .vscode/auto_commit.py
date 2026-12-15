import hashlib
import os
import subprocess
import time
from pathlib import Path
from typing import Optional


POLL_INTERVAL_SECONDS = 1
QUIET_PERIOD_SECONDS = 5
COMMIT_MESSAGE = "Added login script"
COAUTHOR_TRAILER = "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"


def git(root: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout


def working_tree_snapshot(root: Path) -> Optional[bytes]:
    tracked_changes = git(root, "diff", "--binary", "HEAD")
    untracked_paths = git(
        root, "ls-files", "--others", "--exclude-standard", "-z"
    ).split(b"\0")
    digest = hashlib.sha256()
    has_changes = bool(tracked_changes)
    digest.update(tracked_changes)

    for path_bytes in untracked_paths:
        if not path_bytes:
            continue
        path = root / os.fsdecode(path_bytes)
        try:
            content = (
                os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
            )
        except FileNotFoundError:
            return None
        has_changes = True
        digest.update(path_bytes)
        digest.update(content)

    return digest.digest() if has_changes else None


def main() -> None:
    root = Path(
        git(Path(__file__).resolve().parent, "rev-parse", "--show-toplevel")
        .decode()
        .strip()
    )
    print(f"Watching {root} for changes to auto-commit.", flush=True)

    previous_snapshot = None
    unchanged_since = None

    while True:
        snapshot = working_tree_snapshot(root)
        now = time.monotonic()

        if snapshot is None:
            previous_snapshot = None
            unchanged_since = None
        elif snapshot != previous_snapshot:
            previous_snapshot = snapshot
            unchanged_since = now
        elif (
            unchanged_since is not None
            and now - unchanged_since >= QUIET_PERIOD_SECONDS
        ):
            git(root, "add", "--all")
            staged_changes = subprocess.run(
                ["git", "diff", "--cached", "--quiet"],
                cwd=root,
                check=False,
                stdout=subprocess.DEVNULL,
            )
            if staged_changes.returncode == 1:
                subprocess.run(
                    [
                        "git",
                        "commit",
                        "-m",
                        COMMIT_MESSAGE,
                        "-m",
                        COAUTHOR_TRAILER,
                    ],
                    cwd=root,
                    check=True,
                )
            elif staged_changes.returncode != 0:
                raise subprocess.CalledProcessError(
                    staged_changes.returncode,
                    ["git", "diff", "--cached", "--quiet"],
                )
            previous_snapshot = None
            unchanged_since = None

        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
