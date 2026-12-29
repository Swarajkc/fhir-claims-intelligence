import contextlib
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from payer.common import HOME
from payer.maintenance import backup, inventory, verify


@unittest.skipUnless(sys.platform == "linux", "Linux WSL safety checks")
class DataBackup(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.source = self.base / "data/demo"
        shutil.copytree(HOME / "samples/demo", self.source)
        (self.source / "writer.lock").touch()
        (self.source / "pending.json").write_text("{}")
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_backup_and_restore_integrity(self):
        start = inventory(self.base / "data")
        a, b = backup(self.base), backup(self.base)
        self.assertNotEqual(a,b)
        self.assertEqual(inventory(self.base / "data"),start)
        self.assertEqual(inventory(a/"data"),start)
        (a / "data/demo/pending.json").write_text("changed")
        with self.assertRaisesRegex(RuntimeError,"inventory"):
            verify(a)
        verify(b)

    def test_lock(self):
        import fcntl
        with (self.source/"writer.lock").open("rb") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            with self.assertRaisesRegex(RuntimeError, "writing"):
                backup(self.base)

    def test_link(self):
        (self.source/"link").symlink_to(self.source/"pending.json")
        with self.assertRaises(RuntimeError):
            backup(self.base)
