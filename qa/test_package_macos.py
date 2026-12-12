"""Exercise the packager's destination checks without invoking Godot or codesign."""
import contextlib
import io
import os
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import package_macos as package


class PackageDestinationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.app = self.root / "dist" / "Local.app"
        self.sidecar = self.app.parent / "CREDITS.md"
        self.project = self.root / "source"
        self.project.mkdir()
        self.manifest = self.project / "materials.json"
        self.manifest.write_text("[]")
        self.credits, _ = package.credits_from_manifest(self.manifest)

    def invoke(self, *, credits_only=True):
        args = ["package_macos.py", "--project", str(self.project), "--dest", str(self.app),
                "--asset-manifest", str(self.manifest), "--godot", str(self.root / "missing")]
        if credits_only:
            args.append("--credits-only")
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()):
            package.main()

    def test_credits_only_creates_once_and_reuses_identical_file(self):
        self.invoke()
        self.assertEqual(self.sidecar.read_bytes(), self.credits.encode())
        os.utime(self.sidecar, (1, 1))
        before = self.sidecar.stat()
        self.invoke()
        after = self.sidecar.stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.assertFalse(self.app.exists())

    def test_both_modes_reject_foreign_credits_before_build_or_replacement(self):
        info = self.app / "Contents" / "Info.plist"
        info.parent.mkdir(parents=True)
        original = plistlib.dumps({"CFBundleIdentifier": package.BUNDLE_ID})
        info.write_bytes(original)
        self.sidecar.write_bytes(b"Another project's credits")
        for mode in (True, False):
            with self.subTest(credits_only=mode), self.assertRaisesRegex(ValueError, "CREDITS.md"):
                self.invoke(credits_only=mode)
            self.assertEqual(self.sidecar.read_bytes(), b"Another project's credits")
            self.assertEqual(info.read_bytes(), original)

    def test_rejects_link_even_if_identical_or_dangling(self):
        self.app.parent.mkdir()
        target = self.root / "notices"
        self.sidecar.symlink_to(target)
        with self.assertRaisesRegex(ValueError, "CREDITS.md"):
            self.invoke()
        self.assertFalse(target.exists())
        target.write_text(self.credits)
        with self.assertRaisesRegex(ValueError, "CREDITS.md"):
            self.invoke()
        self.assertTrue(self.sidecar.is_symlink())

    def test_credits_only_validates_the_app_path(self):
        self.app.parent.mkdir()
        for name in ("not-an-app", "unrelated.app", "link.app"):
            self.app = self.app.parent / name
            if name == "unrelated.app":
                self.app.mkdir()
            if name == "link.app":
                self.app.symlink_to(self.root / "Other.app")
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.invoke()
        self.app = self.project / "Source.app"
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertFalse(self.sidecar.exists())
        self.assertFalse((self.project / "CREDITS.md").exists())
        self.assertFalse((self.root / "CREDITS.md").exists())

    def test_conflict_appearing_during_build_stops_publication(self):
        package.prepare_destination(self.project, self.app, self.credits, write_credits=False)
        self.assertFalse(self.app.parent.exists())
        self.app.parent.mkdir()
        self.sidecar.write_bytes(b"New file")
        with self.assertRaisesRegex(ValueError, "CREDITS.md"):
            package.prepare_destination(self.project, self.app, self.credits, write_credits=True)
        self.assertEqual(self.sidecar.read_bytes(), b"New file")


if __name__ == "__main__":
    unittest.main()
