import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from fidelity import NotComparable, audit, compare, controls, lab


class FidelityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cases = controls(self.root)
        self.ref = self.root / "master.png"

    def test_colour_conversion(self):
        samples = np.array([[[1., 0, 0], [1., 1., 1.], [0., 0., 0.]]])
        np.testing.assert_allclose(lab(samples)[0], [[53.24, 80.09, 67.20],
                                                     [100, 0, 0], [0, 0, 0]], atol=.01)

    def test_background_invariance(self):
        result, _ = compare(self.ref, self.root / "background.png")
        self.assertEqual(result["mean_delta_e"], 0)
        self.assertEqual(result["masked_ssim"], 1)
        self.assertEqual(result["verdict"], "PASS")

    def test_small_change(self):
        result, _ = compare(self.ref, self.root / "absent-stone.png")
        self.assertEqual(result["verdict"], "REVIEW")
        self.assertEqual(result["largest_change_xyxy"], [187, 112, 204, 129])

    def test_recolour(self):
        result, _ = compare(self.ref, self.root / "recolour.png")
        self.assertEqual(result["verdict"], "FAIL")

    def test_mask_required(self):
        bg = self.root / "background.png"
        with self.assertRaises(ValueError):
            compare(bg, bg)
        with Image.open(self.ref) as im:
            im.getchannel("A").save(self.root / "mask.png")
        self.assertEqual(compare(bg, bg, self.root / "mask.png")[0]["verdict"], "PASS")

    def test_wrong_size(self):
        Image.new("RGB", (10, 10)).save(self.root / "tiny.png")
        with self.assertRaisesRegex(NotComparable, "could"):
            compare(self.ref, self.root / "tiny.png")

    def test_lost_opacity(self):
        with Image.open(self.ref) as im:
            im.putpixel((120, 120), (0, 0, 0, 0))
            im.save(self.root / "hole.png")
        result, _ = compare(self.ref, self.root / "hole.png")
        self.assertEqual(result["lost_alpha_pixels"], 1)
        self.assertEqual(result["verdict"], "REVIEW")

    def test_report(self):
        out = self.root / "reports"
        self.cases[0]["id"] = "<script>"
        audit(self.cases, self.root, out, synthetic=True)
        html = (out/"audit.html").read_text(encoding="utf8")
        self.assertIn("&lt;script&gt;", html)
        self.assertEqual(html.count("data:image/png"), 9)
        self.assertTrue(json.loads((out/"audit.json").read_text())["synthetic"])
