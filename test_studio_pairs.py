import csv
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from benchmark import edits
from benchmark.dataset import product
from benchmark.render import render
import studio_pairs as sp

HEADER = ["Pair", "What changed", "Where and how", "Would the client accept it?", "Edited by", "Product", "Original file",
          "Edited file", "May be shown publicly?", "Filled in by", "Use (tester fills in)"]


class StudioTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.images, self.out = self.root/"images", self.root/"private"
        self.images.mkdir()
        self.rows = []
        for n in range(1, 5):
            cutout = render(product(n))
            cutout.save(self.images/f"r{n}.png")
            edits.place(cutout).save(self.images/f"r{n}-ok.png")
            edits.gain(edits.place(cutout), (1, .8, .6)).save(self.images/f"r{n}-bad.png")
            self.rows += [[f"P{n}a", "Background or shadow", "", "Yes", "", f"R{n}", f"r{n}.png", f"r{n}-ok.png", "", "", ""],
                          [f"P{n}b", "Metal colour, Engraving", "", "No", "", f"R{n}", f"r{n}.png", f"r{n}-bad.png", "", "", ""]]

    def sheet(self, rows=None):
        path = self.root/"pairs.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as file:
            csv.writer(file).writerows([HEADER, *(self.rows if rows is None else rows), ["P20"]+[""]*10])
        return path

    def plan(self, **options):
        return sp.plan(self.sheet(), self.images, self.out, **options)

    def run_main(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["gmb-studio", *map(str, words)]), redirect_stdout(out), redirect_stderr(err):
            return sp.main(), out.getvalue(), err.getvalue()

    def test_products_never_cross_the_halves(self):
        self.rows += [[f"P{n}c", "Nothing", "", "Not sure", "", "r1 ", "r1.png", "r1-ok.png", "", "", ""] for n in range(5)]
        rows = sp.read_sheet(self.sheet(), self.images)
        for seed in range(30):
            final = sp.split(rows, seed)
            self.assertTrue(0 < len(final) < 4)
        plan = self.plan(seed="x")
        uses = {}
        for p in plan["pairs"]:
            uses.setdefault(p["product"].casefold(), set()).add(p["use"])
        self.assertTrue(all(len(u) == 1 for u in uses.values()))

    def test_half_is_locked_and_cannot_be_chosen_again(self):
        plan = self.plan()
        self.assertEqual(sum(p["use"] == sp.FINAL for p in plan["pairs"]), 4)
        with self.assertRaisesRegex(ValueError, "already has a plan"):
            self.plan()

    def test_choice_made_in_the_sheet_is_kept(self):
        for r in self.rows:
            r[-1] = sp.FINAL if r[5] == "R2" else sp.DEVELOPMENT
        self.assertEqual({p["product"] for p in self.plan()["pairs"] if p["use"] == sp.FINAL}, {"R2"})
        self.rows[0][-1] = ""
        with self.assertRaisesRegex(ValueError, "same use"):
            sp.read_sheet(self.sheet(), self.images)

    def test_all_sheet_problems_are_listed_together(self):
        self.rows[0][3] = "Maybe"
        self.rows[1][7] = "gone.png"
        self.rows[2][0] = "P1a"
        self.rows[3][6] = "../pairs.csv"
        self.rows[4][5] = ""
        with self.assertRaises(ValueError) as caught:
            sp.read_sheet(self.sheet(), self.images)
        for words in ("must be Yes, No or Not sure", "gone.png is not in", "used twice", "../pairs.csv is not in", "'Product' is empty"):
            self.assertIn(words, str(caught.exception))

    def test_same_image_in_both_halves_is_refused(self):
        self.rows[2][5:8] = ["R2", "r1.png", "r2-ok.png"]
        for r in self.rows:
            r[-1] = sp.FINAL if r[5] == "R2" else sp.DEVELOPMENT
        with self.assertRaisesRegex(ValueError, "other half"):
            self.plan()

    def test_folders_inside_a_repository_are_refused(self):
        (self.root/".git").mkdir()
        with self.assertRaisesRegex(ValueError, "inside the Git repository"):
            self.plan()
        self.assertFalse(self.out.exists())

    def test_development_never_reads_the_final_half(self):
        plan = self.plan()
        locked = {self.images/p[k] for p in plan["pairs"] if p["use"] == sp.FINAL for k in ("original", "edited")}
        seen, real = set(), sp.digest
        with patch.object(sp, "digest", side_effect=lambda p: seen.add(p) or real(p)):
            summary, place = sp.check(self.out)
        self.assertFalse(seen & locked)
        ids = {r["id"] for r in json.loads((place/"audit.json").read_text(encoding="utf8"))["rows"]}
        self.assertEqual(ids, {p["id"] for p in plan["pairs"] if p["use"] == sp.DEVELOPMENT})
        self.assertEqual((summary["missed"], summary["flagged_though_accepted"], summary["times_final_opened"]), ([], [], 0))
        self.assertEqual(summary["by_change"]["Engraving"]["sent_to_a_person"], 2)

    def test_final_openings_are_recorded(self):
        self.plan()
        sp.check(self.out, reason="First")
        code, out, _ = self.run_main("check", self.out, "--open-final-test", "Second")
        self.assertEqual(code, 0)
        self.assertIn("opened 2 times", out)
        log = json.loads((self.out/"plan.json").read_text(encoding="utf8"))["final_opened"]
        self.assertEqual([entry["reason"] for entry in log], ["First", "Second"])
        self.assertEqual(self.run_main("check", self.out, "--open-final-test", " ")[0], 2)

    def test_missing_mask_or_changed_image_does_not_use_up_the_final_test(self):
        for n in range(1, 5):
            edits.place(render(product(n))).convert("RGB").save(self.images/f"r{n}.png")
        self.plan()
        with self.assertRaisesRegex(ValueError, "needs a mask"):
            sp.check(self.out, reason="Try")
        masks = self.root/"masks"
        masks.mkdir()
        for n in range(1, 5):
            render(product(n)).getchannel("A").save(masks/f"r{n}.png")
            Image.new("RGB", (9, 9)).save(self.images/f"r{n}-ok.png")
        with self.assertRaisesRegex(ValueError, "has changed since"):
            sp.check(self.out, masks, "Try")
        self.assertEqual(json.loads((self.out/"plan.json").read_text(encoding="utf8"))["final_opened"], [])

    def test_missed_and_false_alarms_are_counted_apart(self):
        pairs = [dict(id=i, accept=a, changed="Nothing") for i, a in zip("abcde", ("No", "No", "Yes", "Yes", "Not sure"))]
        rows = [dict(id=i, result=r) for i, r in zip("abcde", ("NO CHANGE FOUND", "INCONCLUSIVE", "REVIEW", "NO CHANGE FOUND", "REVIEW"))]
        result = sp.tally(pairs, rows)
        self.assertEqual((result["missed"], result["flagged_though_accepted"]), (["a"], ["c"]))
        self.assertEqual(result["by_client_answer"]["No"]["no_answer"], 1)

    def test_command_line(self):
        run = [sys.executable, "studio_pairs.py"]
        made = subprocess.run([*run, "plan", self.sheet(), self.images, "-o", self.out], capture_output=True, text=True)
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertIn("4 pairs, 2 products", made.stdout)
        done = subprocess.run([*run, "check", self.out], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Missed (client would reject, nothing found): none", done.stdout)
        self.assertEqual(subprocess.run([*run, "check", self.root], capture_output=True).returncode, 2)


if __name__ == "__main__":
    unittest.main()
