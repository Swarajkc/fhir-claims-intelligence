"""Release checks for the Git index, aggregate export and generated dashboard."""
import json
from pathlib import Path
import subprocess
import unittest

from payer.common import HOME
from export_viewer import render, SAMPLES


class Handoff(unittest.TestCase):
    def test_web_copy_pinned(self):
        self.assertEqual((HOME / "dashboard.html").read_text(encoding="utf-8"), render())
        for source, pin in SAMPLES.items():
            self.assertEqual(json.loads((HOME / "samples" / source / "serving/current.json").read_text()), pin)

    @unittest.skipUnless((HOME / ".git").exists(), "Requires a Git checkout")
    def test_index_has_no_runtime_data(self):
        files = subprocess.check_output(["git","ls-files","-z"],cwd=HOME).decode().split("\0")
        approved = {f"samples/{k}/serving/{name}" for k,v in SAMPLES.items()
                    for name in ("current.json",v["snapshot_id"]+".sqlite")}
        self.assertTrue(approved.issubset(files))
        forbidden = {".venv",".git","venv","data","backups","spool","raw","runs","bronze","silver","gold",
                     "serving","snapshots","samples","exports","_delta_log","secrets","private","__pycache__"}
        extensions = {".db",".sqlite",".ndjson",".jsonl",".parquet",".csv",".env",".jar",".key",".pem",
                      ".zip",".gz",".dump",".pfx",".log",".p12",".pyc",".bak",".avro",".orc"}
        for name in files:
            if not name or name in approved or name == "config/services.csv":
                continue
            path = Path(name.lower())
            self.assertFalse(forbidden.intersection(path.parts), name)
            self.assertFalse(any(p.startswith(".env") for p in path.parts), name)
            self.assertNotIn(path.suffix, extensions, name)
            self.assertFalse((HOME / name).is_symlink(), name)
