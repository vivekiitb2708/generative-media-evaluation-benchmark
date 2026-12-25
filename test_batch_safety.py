"""A batch must finish, say what was not checked, and never exit cleanly when it should not."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from fidelity import NOT_CHECKED, controls, exit_code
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

    def test_a_resized_edit_is_checked(self):
        with Image.open(self.root/"background.png") as im:
            im.resize((200, 200)).save(self.root/"small.png")
        done, report = self.run_batch([self.pair("a", "small.png"), self.pair("b")])
        self.assertEqual(done.returncode, 0)
        self.assertEqual(report["rows"][0]["result"], "NO CHANGE FOUND")
        self.assertAlmostEqual(report["rows"][0]["position"]["scale"], 200/240, places=2)

    def test_another_product_is_inconclusive_and_shown(self):
        noise = np.random.default_rng(1).integers(0, 256, (240, 240, 3), dtype="uint8")
        Image.fromarray(noise).save(self.root/"other.png")
        done, report = self.run_batch([self.pair("a", "other.png")])
        self.assertEqual(done.returncode, 2)
        self.assertEqual(report["rows"][0]["result"], "INCONCLUSIVE")
        self.assertIn(report["rows"][0]["reasons"][0], ("not_found", "too_different"))
        self.assertIn("1 inconclusive", done.stdout)
        page = (self.root/"out"/"audit.html").read_text(encoding="utf8")
        self.assertEqual(page.count("data:image/png"), 2)
        self.assertIn("Compare this pair by hand", page)

    def test_mask_of_another_size_is_an_error(self):
        Image.new("L", (9, 9), 255).save(self.root/"tiny.png")
        _, report = self.run_batch([self.pair("a", mask="tiny.png")])
        self.assertEqual(report["rows"][0]["result"], "ERROR")

    def test_whole_frame_shift_is_followed(self):
        with Image.open(self.root/"background.png") as im:
            moved = im.copy()
            moved.paste(im, (1, 0))
            Image.new("L", im.size, 255).save(self.root/"all.png")
        moved.save(self.root/"moved.png")
        done, report = self.run_batch([dict(id="a", reference="background.png",
                                            candidate="moved.png", mask="all.png")])
        self.assertEqual(report["rows"][0]["result"], "NO CHANGE FOUND")
        self.assertEqual(report["rows"][0]["position"]["largest_move_px"], 1)
        self.assertEqual(done.returncode, 0)

    def test_movement_is_not_a_product_change(self):
        with Image.open(self.root/"master.png") as ref:
            moved = Image.new("RGB", ref.size, "#e3ddd2")
            moved.paste(ref, (2, 0), ref)
        moved.save(self.root/"moved.png")
        _, report = self.run_batch([self.pair("a", "moved.png")])
        row = report["rows"][0]
        self.assertEqual((row["verdict"], row["result"]), ("PASS", "NO CHANGE FOUND"))

    def test_reports_say_what_was_not_checked(self):
        done, report = self.run_batch([self.pair("a")])
        self.assertEqual(report["not_checked"], NOT_CHECKED)
        page = (self.root/"out"/"audit.html").read_text(encoding="utf8")
        for item in NOT_CHECKED:
            self.assertIn(item, page)
        self.assertNotIn("changed ·", done.stdout)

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
        self.assertEqual(result["inconclusive_rate"], 0)


if __name__ == "__main__":
    unittest.main()
