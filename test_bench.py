import json
import tempfile
import unittest
import wave
from pathlib import Path

from genmediabench import demo, evaluate, measure


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.report = evaluate(demo(cls.root))

    def test_snapshot(self):
        self.assertEqual(self.report, json.loads(Path("example.json").read_text()))
        self.assertIn(Path("example.json").read_text().strip(), Path("signals.html").read_text())

    def test_identity(self):
        for row in self.report["rows"][:3]:
            self.assertEqual(sum(row["metrics"].values()), 0)

    def test_known_deltas(self):
        rows = self.report["rows"]
        self.assertAlmostEqual(rows[3]["metrics"]["pixel_mae"], 8/255)
        self.assertAlmostEqual(rows[7]["metrics"]["temporal_error"], 64/255)
        self.assertGreater(rows[8]["metrics"]["rail_fraction"], .5)

    def test_wrong_rate(self):
        with wave.open(str(self.root / "bad.wav"), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            f.writeframes(bytes(16000))
        with self.assertRaisesRegex(ValueError, "Rate"):
            measure("audio", self.root / "Reference.wav", self.root / "bad.wav")

    def test_empty(self):
        path = self.root / "empty.json"
        path.write_text("[]")
        with self.assertRaisesRegex(ValueError, "Empty"):
            evaluate(path)
