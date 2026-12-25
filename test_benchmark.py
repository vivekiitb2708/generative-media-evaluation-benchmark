"""Check the benchmark itself: fixed pairs, correct truth, correct arithmetic and a locked test split."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from benchmark import dataset, edits, methods, render, score


def row(truth, answer, product="A", **extra):
    return dict(truth=truth, answer=answer, product=product, category="x", family="halo",
                setting="alone", seconds=.1, **extra)


class Dataset(unittest.TestCase):
    def test_pair_list_is_fixed(self):
        self.assertEqual(dataset.manifest_hash(), dataset.MANIFEST_SHA256)

    def test_products_never_cross_splits(self):
        rows = dataset.pairs()
        owner = {}
        for r in rows:
            self.assertEqual(owner.setdefault(r["product"], r["split"]), r["split"])
        sizes = {s: list(owner.values()).count(s) for s in ("development", "validation", "test")}
        self.assertEqual(sizes, dict(development=12, validation=8, test=20))
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        for split in sizes:
            part = [r for r in rows if r["split"] == split]
            self.assertEqual({r["family"] for r in part}, set(render.FAMILIES))
            self.assertEqual({r["category"] for r in part if r["truth"] == "changed"}, set(edits.CHANGES))
        locked = [r["truth"] for r in rows if r["split"] == "test"]
        self.assertGreaterEqual(locked.count("changed"), 100)
        self.assertGreaterEqual(locked.count("acceptable"), 100)

    def test_no_two_products_are_the_same(self):
        seen = [str({k: v for k, v in render.product(n).items() if k != "id"}) for n in dataset.PRODUCTS]
        self.assertEqual(len(set(seen)), len(seen))

    def test_pairs_repeat_exactly(self):
        rows = [r for r in dataset.pairs("development") if r["number"] == 1]
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for r in rows:
                one, two = (dataset.build(r, Path(folder)) for folder in (a, b))
                self.assertEqual(one["edit"].read_bytes(), two["edit"].read_bytes(), r["id"])
                self.assertTrue(one["allowed"])

    def test_change_edits_touch_only_what_they_name(self):
        for number in range(1, 7):
            for name in edits.CHANGES:
                before, after = render.product(number), dataset.changed(number, name)
                if after:
                    self.assertNotEqual(before, after, name)
                    self.assertEqual(before["family"], after["family"])
        self.assertEqual(len(dataset.changed(1, "missing_stone")["stones"]), len(render.product(1)["stones"])-1)

    def test_true_position_matches_the_picture(self):
        cutout = render.render(render.product(3))
        alpha = np.asarray(cutout.getchannel("A"), dtype=float)
        yy, xx = np.mgrid[0:480, 0:480]+.5
        centre = np.array([(xx*alpha).sum(), (yy*alpha).sum()])/alpha.sum()
        for m in (edits.matrix(7, -4), edits.matrix(angle=3), edits.matrix(dx=2, scale=.98)):
            moved = np.asarray(edits.warp(cutout, m).getchannel("A"), dtype=float)
            found = np.array([(xx*moved).sum(), (yy*moved).sum()])/moved.sum()
            wanted = m @ [*centre, 1]
            np.testing.assert_allclose(found, wanted[:2]/wanted[2], atol=.15)


class SymmetricalProducts(unittest.TestCase):
    def test_a_turned_ring_looks_right_but_is_measured_as_wrong(self):
        """The trap for alignment: identical stones line up after a turn by one stone."""
        p = render.product(2)
        self.assertEqual(p["family"], "eternity")
        cutout, pitch = render.render(p), 360/len(p["stones"])
        still, one, half = (np.asarray(edits.place(edits.warp(cutout, edits.matrix(angle=a))), dtype=float)
                            for a in (0, pitch, pitch/2))
        self.assertLess(np.abs(one-still).mean(), .5*np.abs(half-still).mean())
        self.assertGreater(score.position_error(edits.matrix(angle=pitch), edits.IDENTITY), 30)
        self.assertLess(score.position_error(edits.matrix(dx=1), edits.IDENTITY), 1.01)


class Scores(unittest.TestCase):
    def test_rates_by_hand(self):
        rows = ([row("changed", "flag")]*6+[row("changed", "clear")]*2+[row("changed", "none")]*2
                + [row("acceptable", "flag")]*2+[row("acceptable", "clear")]*6+[row("acceptable", "none")]*2)
        r = score.rates(rows)
        self.assertEqual((r["precision"], r["recall"], r["f1"]), (.75, .75, .75))
        self.assertEqual((r["false_negative_rate"], r["false_positive_rate"]), (.25, .25))
        self.assertEqual(r["inconclusive_rate"], .2)
        self.assertEqual((r["caught_of_all_changed"], r["cleared_of_all_acceptable"]), (.6, .6))

    def test_unjudgeable_pairs_stay_out_of_accuracy(self):
        rows = [row("changed", "flag"), row("acceptable", "clear"), row("unjudgeable", "flag"), row("unjudgeable", "none")]
        result = score.summarise(rows)
        self.assertEqual((result["precision"], result["unjudgeable"]["correctly_unanswered"]), (1, .5))

    def test_no_answers_give_no_rates(self):
        result = score.rates([row("changed", "none")])
        self.assertIsNone(result["recall"])
        self.assertEqual(result["caught_of_all_changed"], 0)

    def test_perfect_score_still_has_a_range(self):
        rows = [row("changed", "flag", product=str(i)) for i in range(8)]
        low, high = score.interval(rows, "recall")
        self.assertLess(low, .7)
        self.assertEqual(high, 1)

    def test_range_treats_a_product_as_one_unit(self):
        rows = [row("changed", "flag" if i % 2 else "clear", product=str(i)) for i in range(10)]
        self.assertEqual(score.interval(rows, "recall"), score.interval(rows*20, "recall"))

    def test_limit_is_learned_from_scores(self):
        rows = [row("changed", None, score=s) for s in (5, 6)]+[row("acceptable", None, score=s) for s in (1, 2)]
        self.assertEqual(methods.best_limit(rows), 5)


class LockedSplit(unittest.TestCase):
    def test_test_split_needs_a_reason_and_fixed_limits(self):
        for extra in ([], ["--open-locked-test", "check"]):
            done = subprocess.run([sys.executable, "-m", "benchmark.run", "--split", "test", "-o", "unused.json", *extra],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 2)
            self.assertFalse(Path("unused.json").exists())


if __name__ == "__main__":
    unittest.main()
