import unittest
import numpy as np
from PIL import Image

from fidelity import alignment


class AlignmentTest(unittest.TestCase):
    def test_four_directions_and_extra_defect(self):
        a = np.random.default_rng(1).integers(0, 256, (24, 25, 4), dtype='uint8')
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            b = np.roll(a, (dy, dx), axis=(0, 1))
            self.assertEqual(alignment(Image.fromarray(a), Image.fromarray(b)), [dx, dy])
            b[8, 12, 1] ^= 1
            self.assertIsNone(alignment(Image.fromarray(a), Image.fromarray(b)))
