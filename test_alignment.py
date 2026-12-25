from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from benchmark.dataset import build, pairs
from benchmark.edits import IDENTITY, matrix, place, warp
from benchmark.render import product, render
from benchmark.score import position_error
from fidelity import NotComparable, alignment, compare, load, locate


class AlignmentTest(unittest.TestCase):
    def test_four_directions_and_extra_defect(self):
        a = np.random.default_rng(1).integers(0, 256, (24, 25, 4), dtype='uint8')
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            b = np.roll(a, (dy, dx), axis=(0, 1))
            self.assertEqual(alignment(Image.fromarray(a), Image.fromarray(b)), [dx, dy])
            b[8, 12, 1] ^= 1
            self.assertIsNone(alignment(Image.fromarray(a), Image.fromarray(b)))


HALF = np.array([[1, 0, .5], [0, 1, .5], [0, 0, 1.0]])  # The benchmark counts from pixel edges.


def find(original, edit):
    """The transform found by the checker, in benchmark coordinates."""
    a = np.asarray(load(original))
    solid = np.uint8(a[..., :3]*(a[..., 3:]/255)+128*(1-a[..., 3:]/255)+.5)
    return HALF @ locate(solid, a[..., 3] >= 128, np.asarray(load(edit))[..., :3].copy()).matrix @ np.linalg.inv(HALF)


class FindProductTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def save(self, number, m=IDENTITY, change=lambda im: im):
        cutout = render(product(number))
        cutout.save(self.root/"a.png")
        change(place(warp(cutout, m))).save(self.root/"b.png")
        return self.root/"a.png", self.root/"b.png"

    def test_position_on_development_pairs(self):
        """One product from each family, every edit that moves or resizes it."""
        moving = ("movement", "rotation", "perspective", "resize", "crop", "combined")
        for row in pairs("development"):
            if row["number"] <= 6 and row["category"] in moving:
                files = build(row, self.root)
                error = position_error(find(files["original"], files["edit"]), files["matrix"])
                self.assertLess(error, 2, row["id"])

    def test_identical_stones_are_not_matched_one_place_along(self):
        for number in (2, 8):  # Rings of identical stones, 15 to 25 degrees apart.
            for turn in (-6, 6):
                m = matrix(angle=turn)
                self.assertLess(position_error(find(*self.save(number, m)), m), 1.5)

    def test_unmoved_product_is_not_resampled(self):
        a, b = self.save(3)
        metrics = compare(a, b)[0]
        self.assertEqual(metrics["position"]["largest_move_px"], 0)
        self.assertEqual(metrics["changed_pct"], 0)

    def refused(self, files):
        with self.assertRaises(NotComparable) as caught:
            compare(*files)
        return caught.exception.reason

    def test_unusable_views_are_refused(self):
        self.assertIn(self.refused(self.save(1, matrix(squash=.6))), ("camera_angle", "too_different", "not_found"))
        self.assertEqual(self.refused(self.save(1, matrix(dx=120))), "cut_off")
        self.assertIn(self.refused(self.save(1, matrix(angle=90))), ("too_different", "not_found"))
        self.assertIn(self.refused(self.save(4, change=lambda im: im.point(lambda v: min(255, int(v*2.6))))),
                      ("overexposed", "too_different", "not_found"))
        render(product(1)).save(self.root/"a.png")
        place(render(product(4))).save(self.root/"b.png")
        self.assertIn(self.refused((self.root/"a.png", self.root/"b.png")), ("too_different", "not_found"))

    def test_location_is_given_in_the_delivered_file(self):
        def spot(im):
            im = im.resize((960, 960), Image.Resampling.LANCZOS)
            im.paste("#101010", (470, 470, 500, 500))
            return im
        metrics = compare(*self.save(1, change=spot))[0]
        self.assertAlmostEqual(metrics["position"]["scale"], 2, places=1)
        np.testing.assert_allclose(metrics["largest_change_xyxy"], [470, 470, 500, 500], atol=6)

    def test_growth_and_added_parts_are_noticed(self):
        self.assertEqual(compare(*self.save(1))[0]["result"], "NO CHANGE FOUND")
        for row in pairs("development"):
            if row["id"] in ("R04-geometry", "R09-geometry", "R01-invented_structure"):
                files = build(row, self.root)
                metrics = compare(files["original"], files["edit"])[0]
                self.assertEqual(metrics["result"], "REVIEW", row["id"])
                self.assertIn("outline_unclear", metrics["reasons"])


if __name__ == "__main__":
    unittest.main()
