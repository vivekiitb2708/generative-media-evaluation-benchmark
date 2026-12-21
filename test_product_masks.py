import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from product_masks import Masker, generate


class ProductMaskTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "masks"
        self.source = self.root / "A.jpg"
        Image.new("RGB", (20, 20), "red").save(self.source)
        self.model = Masker()

    def test_threshold_and_stem(self):
        raw = Image.new("L", (20, 20), 127)
        raw.putpixel((1, 1), 128)
        with patch.object(self.model, "predict", return_value=raw):
            rows = generate([self.source], self.out, self.model)
        self.assertEqual(rows[0]["foreground_fraction"], 1/400)
        with Image.open(self.out / "A.png") as mask:
            self.assertEqual(mask.getpixel((1, 1)), 255)
            self.assertEqual(mask.getpixel((2, 2)), 0)

    def test_cutout_does_not_load_weights(self):
        im = Image.new("RGBA", (10, 10))
        im.putpixel((5, 5), (0, 0, 0, 255))
        self.assertEqual(self.model.make(im)[1]["source"], "alpha")
        self.assertIsNone(self.model.session)

    def test_reject_unusable_masks(self):
        for raw in [Image.new("L", (20, 20), c) for c in (0, 255)] + [Image.new("L", (9, 9))]:
            with patch.object(self.model, "predict", return_value=raw), self.assertRaises(ValueError):
                generate([self.source], self.out, self.model)
            self.assertFalse(self.out.exists())

    def test_duplicate_or_existing(self):
        with self.assertRaises(ValueError):
            generate([self.source, self.root / "a.png"], self.out)
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            generate([self.source], self.out)
