"""Local run state. Only the current pointer is replaced when a release succeeds."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import uuid

HOME = Path(__file__).resolve().parents[1]
CONFIG = json.loads((HOME / "config/pipeline.json").read_text())
TABLES = json.loads((HOME / "design/model.json").read_text())["tables"]
TYPES = CONFIG["resources"]
EOB = "ExplanationOfBenefit"
FHIR = CONFIG["base"]
DEMO = "urn:claims-intelligence:synthetic"
if FHIR != "https://hapi.fhir.org/baseR4" or set(TYPES.values()) != {
        t for t in TABLES if t.startswith("bronze_")}:
    raise ValueError("Only the five approved test resources and HAPI R4 are supported.")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def digest(*values):
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def read(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf8"))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(uuid.uuid4().hex + ".tmp")
    with temp.open("x", encoding="utf8") as f:
        json.dump(obj, f, indent=2, sort_keys=True, allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


@contextmanager
def writer(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    # An OS lock is released on process exit, including interrupted local runs.
    if os.name == "posix":
        require(root.stat().st_mode & 0o077 == 0, "Use a private directory readable only by the owner")
    with (root / "writer.lock").open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("Another local writer is active.") from None
        yield
