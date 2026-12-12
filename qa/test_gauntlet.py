"""Run from an imported Vehicle Physics checkout with Godot on PATH."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class GauntletTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "run"

    def run_scenario(self, name, *, failure=None):
        result = subprocess.run(
            ["godot", "--headless", "--fixed-fps", "60", "--path", str(ROOT), "--",
             f"--gauntlet={name}", f"--qa-output={self.output}"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120,
        )
        if failure:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(f"GAUNTLET_ERROR {failure}", result.stdout)
            self.assertNotIn("GAUNTLET_RESULT ", result.stdout)
        else:
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("GAUNTLET_RESULT ", result.stdout)

    def test_unknown_scenario_cannot_become_a_file_path(self):
        self.run_scenario("../escape", failure="Unknown scenario")
        self.assertEqual(list(self.output.parent.iterdir()), [])

    def test_file_in_place_of_directory(self):
        self.output.write_text("keep this")
        self.run_scenario("straight", failure="Cannot create output directory")
        self.assertEqual(self.output.read_text(), "keep this")

    def test_cannot_open_report(self):
        (self.output / "beauty.json").mkdir(parents=True)
        self.run_scenario("beauty", failure="Cannot open")
        self.assertTrue((self.output / "beauty.json").is_dir())

    def test_headless_report(self):
        self.run_scenario("beauty")
        report = json.loads((self.output / "beauty.json").read_text())
        self.assertEqual(report["scenario"], "beauty")
        self.assertTrue(report["headless"])
        self.assertEqual(report["captures"], [])
        self.assertGreater(len(report["samples"]), 0)
        self.assertGreaterEqual(report["duration_simulation_seconds"], 6)


if __name__ == "__main__":
    unittest.main()
