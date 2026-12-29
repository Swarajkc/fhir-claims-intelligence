"""Offline WSL maintenance. Run via run_ubuntu.sh as the Linux account that owns the data."""
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile

from .store import opened


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def safe_dir(path):
    check(not path.is_symlink() and path.is_dir() and path.stat().st_uid == os.getuid(),
          "Expected a local directory owned by this Ubuntu account.")


def digest(path):
    check(not path.is_symlink() and stat.S_ISREG(path.lstat().st_mode),
          "Refusing a link or special file in the data tree.")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    safe_dir(root)
    result = {}
    def fail(error):
        raise error
    for current, folders, files in os.walk(root, onerror=fail):
        here = Path(current)
        for folder in folders:
            safe_dir(here / folder)
        for name in files:
            item = here / name
            result[item.relative_to(root).as_posix()] = digest(item)
    check(result, "No data files found.")
    return result


def status(root, *, show_path=True):
    safe_dir(root)
    if show_path:
        print("Linux data directory", root)
    found = False
    for source in ("demo", "hapi"):
        folder = root / source
        if not folder.exists():
            continue
        safe_dir(folder)
        if (folder / "serving/current.json").exists():
            with opened(root, source, samples=None) as (_, meta):
                print(source, "verified", meta["snapshot_id"], "through", meta["as_of_utc"])
                found = True
        else:
            print(source, "has no local publication")
        if (folder / "pending.json").exists():
            print(source, "has a pending extraction")
    if not found:
        print("No local release. A packaged sample does not count as a local release.")


def verify(folder):
    safe_dir(folder)
    receipt = folder / "files.json"
    check(not receipt.is_symlink() and receipt.is_file(), "Missing backup manifest.")
    hashes = inventory(folder / "data")
    check(hashes == json.loads(receipt.read_text(encoding="utf-8")), "Backup inventory differs.")
    status(folder / "data", show_path=False)
    print("PASS  Verified", len(hashes), "files")


def backup(base):
    import fcntl
    root = base / "data"
    safe_dir(root)
    outputs = base / "backups"
    if not outputs.exists():
        outputs.mkdir(mode=0o700)
    safe_dir(outputs)
    check(outputs.stat().st_mode & 0o077 == 0, "Use a private backup directory.")
    with ExitStack() as stack:
        # Never create or modify lock files. A new tree cannot be copied mid-run.
        for folder in sorted(root.iterdir()):
            safe_dir(folder)
            check(folder.name in ("demo", "hapi"), "Unexpected data folder. Check the data root.")
            lock = folder / "writer.lock"
            if lock.exists():
                check(not lock.is_symlink() and lock.is_file(), "Invalid writer lock.")
                stream = stack.enter_context(lock.open("rb"))
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise RuntimeError("A pipeline is writing. Stop it first.") from None
        original = inventory(root)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        target = outputs / stamp
        check(not target.exists(), "Backup already exists.")
        with tempfile.TemporaryDirectory(dir=outputs, prefix=".working-") as tmp:
            pending = Path(tmp) / "copy"
            pending.mkdir(mode=0o700)
            shutil.copytree(root, pending / "data", symlinks=True)
            (pending / "files.json").write_text(json.dumps(original, sort_keys=True), encoding="utf-8")
            check(inventory(root) == original, "Source changed during copy. Retry with writers stopped.")
            verify(pending)
            pending.rename(target)
        print("Verified private backup", target)
        print("Backup ID", stamp)
        return target


def main(args):
    os.umask(0o077)
    base = Path.home() / "FHIRClaimsWSL"
    check(sys.platform == "linux" and os.geteuid() != 0, "Use your normal Ubuntu account.")
    safe_dir(base)
    if args == ["--status"]:
        status(base / "data")
    elif args == ["--backup"]:
        backup(base)
    elif len(args) == 2 and args[0] == "--verify-backup" and re.fullmatch(r"[0-9]{8}T[0-9]{12}Z", args[1]):
        safe_dir(base / "backups")
        verify(base / "backups" / args[1])
    else:
        raise RuntimeError("Use --status, --backup or --verify-backup ID.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except RuntimeError as exc:
        sys.exit("STOP. " + str(exc))
    except Exception as exc:
        sys.exit("STOP. Unable to verify the private data. " + type(exc).__name__)
