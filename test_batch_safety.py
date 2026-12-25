"""A batch must finish, say what was not checked, and never exit cleanly when it should not."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fidelity import controls, exit_code
from validate_batch import score


class BatchSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        controls(self.root)

    def pair(self, name, candidate="background.png", **extra):
        return dict(id=name, reference="master.png", candidate=candidate, **extra)

    def run_batch(self, rows, out="out"):
        manifest = self.root/"pairs.json"
        manifest.write_text(rows if isinstance(rows, str) else json.dumps(rows), encoding="utf8")
        done = subprocess.run([sys.executable, "fidelity.py", "--manifest", str(manifest),
                               "-o", str(self.root/out)], capture_output=True, text=True)
        report = self.root/out/"audit.json"
        return done, json.loads(report.read_text(encoding="utf8")) if report.exists() else None

    def test_exit_codes(self):
        cases = ((["background.png"], 0), (["absent-stone.png"], 1), (["recolour.png"], 1),
                 (["gone.png"], 2), (["background.png", "gone.png"], 2),
                 (["gone.png", "recolour.png"], 1))
        for number, (candidates, expected) in enumerate(cases):
            with self.subTest(candidates=candidates):
                rows = [self.pair(str(i), c) for i, c in enumerate(candidates)]
                done, _ = self.run_batch(rows, f"run{number}")
                self.assertEqual(done.returncode, expected, done.stderr)

    def test_no_rows_is_not_success(self):
        self.assertEqual(exit_code([]), 2)

    def test_every_kind_of_bad_pair_is_reported_in_order(self):
        (self.root/"text.png").write_text("not an image", encoding="utf8")
        broken = (self.root/"background.png").read_bytes()
        (self.root/"cut.png").write_bytes(broken[:len(broken)//2])
        (self.root/"empty.png").write_bytes(b"")
        rows = [self.pair("missing", "gone.png"), self.pair("text", "text.png"),
                self.pair("cut", "cut.png"), self.pair("empty", "empty.png"),
                {"id": "incomplete", "reference": "master.png"},
                self.pair("number", 7), self.pair("folder", "."),
                self.pair("mask", mask="gone-mask.png"), self.pair("good")]
        done, report = self.run_batch(rows)
        self.assertEqual([r["id"] for r in report["rows"]], [r["id"] for r in rows])
        self.assertEqual([r["verdict"] for r in report["rows"]], ["ERROR"]*8 + ["PASS"])
        self.assertTrue(all(r["error"] for r in report["rows"][:-1]))
        self.assertIn("8 error", done.stdout)
        self.assertIn("gone-mask.png", report["rows"][7]["error"])

    def test_report_does_not_expose_folder_paths(self):
        self.run_batch([self.pair("<b>x</b>", "gone.png")])
        for name in ("audit.json", "audit.html"):
            text = (self.root/"out"/name).read_text(encoding="utf8")
            self.assertNotIn(self.root.name, text)
        self.assertNotIn("<b>x</b>", text)
        self.assertIn("Not checked", text)

    def test_unusable_batches_stop_with_code_two(self):
        good = self.pair("a")
        for label, rows in (("empty", []), ("not a list", {}), ("repeated", [good, good]),
                            ("blank ID", [self.pair(" ")]), ("not an object", ["a"]),
                            ("bad JSON", "[{")):
            with self.subTest(label=label):
                done, report = self.run_batch(rows)
                self.assertEqual(done.returncode, 2)
                self.assertIsNone(report)
                self.assertIn("Batch not run", done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_existing_output_is_kept(self):
        self.run_batch([self.pair("a")])
        before = (self.root/"out"/"audit.json").read_bytes()
        done, _ = self.run_batch([self.pair("b", "recolour.png")])
        self.assertEqual(done.returncode, 2)
        self.assertEqual((self.root/"out"/"audit.json").read_bytes(), before)

    def test_demo_exits_cleanly(self):
        code = subprocess.run([sys.executable, "fidelity.py", "--demo", "-o", str(self.root/"demo")],
                              capture_output=True).returncode
        self.assertEqual(code, 0)

    def test_validator_counts_unchecked_pairs(self):
        _, report = self.run_batch([self.pair("a"), self.pair("b", "recolour.png"),
                                    self.pair("c", "gone.png")])
        result = score(report, {"a": "ok", "b": "defect", "c": "defect"})
        self.assertEqual(result["cases"]["unscored"], ["c"])
        self.assertEqual(result["scored_recall"], 1)
        self.assertAlmostEqual(result["coverage"], 2/3)


if __name__ == "__main__":
    unittest.main()
