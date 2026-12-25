"""Things added beside the product, and normal scenery that must stay quiet."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

from benchmark import beside
from benchmark.edits import place, warp, matrix
from benchmark.render import product, render
from fidelity import compare


class Scenes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def check(self, name):
        row = next(r for r in beside.pairs("development") if r["id"] == name)
        files = beside.build(row, self.root)
        return compare(files["original"], files["edit"])[0], files["added_box"]

    def test_each_kind_of_addition_is_located(self):
        for name in ("R01-loose_stone", "R03-extra_jewellery", "R05-prop", "R12-text", "R09-watermark"):
            result, box = self.check(name)
            self.assertIn("object_beside", result["reasons"], name)
            self.assertEqual(result["result"], "REVIEW")
            self.assertTrue(any(min(box[2], b[2]) > max(box[0], b[0]) and min(box[3], b[3]) > max(box[1], b[1])
                                for b in result["beside"]), name)

    def test_normal_scenery_is_not_flagged(self):
        for kind in beside.SCENERY:
            result, _ = self.check(f"R05-{kind}")
            self.assertEqual(result["result"], "NO CHANGE FOUND", (kind, result["reasons"]))

    def test_busy_background_is_reported(self):
        self.assertTrue(self.check("R05-blurred_lights")[0]["busy_background"])
        self.assertFalse(self.check("R05-gradient")[0]["busy_background"])

    def test_objects_already_in_the_original_are_not_additions(self):
        cut = warp(render(product(3)), matrix(scale=.7))
        scene = place(cut)
        ImageDraw.Draw(scene).rectangle((20, 380, 90, 450), fill="#335577")
        scene.save(self.root/"a.png")
        cut.getchannel("A").save(self.root/"mask.png")
        scene.save(self.root/"b.png")
        self.assertEqual(compare(self.root/"a.png", self.root/"b.png", self.root/"mask.png")[0]["beside"], [])
        ImageDraw.Draw(scene).ellipse((390, 30, 450, 90), fill="#aa3344")
        scene.save(self.root/"b.png")
        found = compare(self.root/"a.png", self.root/"b.png", self.root/"mask.png")[0]["beside"]
        self.assertEqual(len(found), 1)
        np.testing.assert_allclose(found[0], (390, 30, 451, 91), atol=5)

    def test_location_is_given_in_the_delivered_file(self):
        cut = render(product(1))
        cut.save(self.root/"a.png")
        big = place(warp(cut, matrix(scale=.7))).resize((1920, 1920), Image.Resampling.LANCZOS)
        ImageDraw.Draw(big).rectangle((100, 100, 300, 300), fill="#7722aa")
        big.save(self.root/"b.png")
        found = compare(self.root/"a.png", self.root/"b.png")[0]["beside"]
        np.testing.assert_allclose(found[0], (100, 100, 301, 301), atol=16)

    def test_locked_split_needs_a_reason(self):
        done = subprocess.run([sys.executable, "-m", "benchmark.run_beside", "--split", "test", "-o", "unused.json"],
                              capture_output=True)
        self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()
