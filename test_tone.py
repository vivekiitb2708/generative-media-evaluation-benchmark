"""Colour, export, colour-profile and image-size handling."""
import io
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageCms

from benchmark import edits
from benchmark.render import clone, product, render
from fidelity import compare, load
from tone import ciede2000


class Ciede2000Test(unittest.TestCase):
    def test_published_pairs(self):
        """Pairs from the CIEDE2000 test data of Sharma, Wu and Dalal (2005)."""
        for a, b, expected in (((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
                               ((50, -1.3802, -84.2814), (50, 0, -82.7485), 1.0),
                               ((50, 2.5, 0), (73, 25, -18), 27.1492),
                               ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
                               ((2.0776, .0795, -1.1350), (.9033, -.0636, -.5514), .9082)):
            self.assertAlmostEqual(float(ciede2000(a, b)), expected, places=4)
            self.assertAlmostEqual(float(ciede2000(b, a)), expected, places=4)


class Pairs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def check(self, number, image, name="edit.png", **options):
        render(product(number)).save(self.root/"original.png")
        image.save(self.root/name, **options)
        return compare(self.root/"original.png", self.root/name)[0]


class ColourTest(Pairs):
    def test_permitted_corrections_pass(self):
        for number in (1, 3, 5):
            image = edits.place(render(product(number)))
            for gain in (.93, 1.07, (1.03, 1, .97), (.95, .97, .99)):
                result = self.check(number, edits.gain(image, gain))
                self.assertEqual(result["result"], "NO CHANGE FOUND", (number, gain, result["colour_shift"]))

    def test_metal_tint_names_the_colours(self):
        for number in (1, 3, 5):
            p = clone(product(number))
            p["tint"] = (1, .95, .9)
            result = self.check(number, edits.place(render(p)))
            self.assertEqual((result["result"], result["reasons"]), ("REVIEW", ["colour_shift"]))
            self.assertRegex(result["colour_shift"]["after"], "^#[0-9a-f]{6}$")

    def test_too_large_a_correction_is_flagged(self):
        image = edits.place(render(product(3)))
        self.assertIn("colour_shift", self.check(3, edits.gain(image, (1.1, 1, .9)))["reasons"])


class ExportTest(Pairs):
    def test_jpeg_alone_passes(self):
        for number in (2, 3, 6):
            for quality in (80, 90, 97):
                for sampling in (0, 2):
                    result = self.check(number, edits.place(render(product(number))), "edit.jpg",
                                        quality=quality, subsampling=sampling)
                    self.assertEqual(result["result"], "NO CHANGE FOUND", (number, quality, sampling))

    def test_jpeg_does_not_hide_a_missing_stone(self):
        for number in (1, 2, 5):
            p = clone(product(number))
            del p["stones"][-1]
            result = self.check(number, edits.place(render(p)), "edit.jpg", quality=80, subsampling=2)
            self.assertEqual(result["result"], "REVIEW", number)


class FileTest(Pairs):
    def profile(self, broken=False, odd=False):
        data = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        if odd:  # Swap the red and green primaries, which gives a valid but very different profile.
            data = data.replace(b"rXYZ", b"tmpX").replace(b"gXYZ", b"rXYZ").replace(b"tmpX", b"gXYZ")
        return data[:60] if broken else data

    def test_embedded_profile_is_applied(self):
        image = edits.place(render(product(1)))
        image.save(self.root/"same.png", icc_profile=self.profile())
        image.save(self.root/"odd.png", icc_profile=self.profile(odd=True))
        plain = np.asarray(image, dtype=int)
        self.assertLessEqual(np.abs(np.asarray(load(self.root/"same.png"))[..., :3]-plain).max(), 2)
        self.assertGreater(np.abs(np.asarray(load(self.root/"odd.png"))[..., :3]-plain).max(), 30)

    def test_profile_keeps_transparency(self):
        cutout = render(product(1))
        cutout.save(self.root/"cut.png", icc_profile=self.profile())
        np.testing.assert_array_equal(np.asarray(load(self.root/"cut.png"))[..., 3], np.asarray(cutout)[..., 3])

    def test_unreadable_profile_is_an_error(self):
        edits.place(render(product(1))).save(self.root/"bad.png", icc_profile=self.profile(broken=True))
        with self.assertRaisesRegex(ValueError, "colour profile"):
            load(self.root/"bad.png")

    def test_cmyk_without_a_profile_is_an_error(self):
        Image.new("CMYK", (40, 40)).save(self.root/"print.jpg")
        with self.assertRaisesRegex(ValueError, "CMYK"):
            load(self.root/"print.jpg")

    def test_sixteen_megapixels(self):
        p = clone(product(1))
        del p["stones"][3]
        big = (4000, 4000)
        render(product(1)).resize(big).save(self.root/"a.png", compress_level=1)
        place = edits.place(render(p)).resize(big)
        place.save(self.root/"b.jpg", quality=92)
        metrics, images = compare(self.root/"a.png", self.root/"b.jpg")
        self.assertEqual(metrics["result"], "REVIEW")
        x0, y0, x1, y1 = metrics["largest_change_xyxy"]
        stone = product(1)["stones"][3]
        self.assertTrue(x0 <= (stone["x"]+1)*2000 <= x1 and y0 <= (stone["y"]+1)*2000 <= y1)
        self.assertEqual(images[2].size, (2000, 2000))

    def test_too_many_pixels_is_an_error(self):
        Image.new("L", (10000, 5001)).save(self.root/"huge.png")
        with self.assertRaisesRegex(ValueError, "50 MP"):
            load(self.root/"huge.png")


if __name__ == "__main__":
    unittest.main()
