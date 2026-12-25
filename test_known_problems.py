"""Known problems, written as tests of the behaviour we want.

Tests marked expectedFailure describe problems that are still open. When a fix
lands, unittest fails the run with an "unexpected success": remove the marker
in the same pull request. KNOWN_LIMITATIONS.md explains each one.
"""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from fidelity import compare, controls


class KnownProblems(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        controls(self.root)
        self.master = self.root/"master.png"
        with Image.open(self.root/"background.png") as im:
            self.edit = im.convert("RGB")

    def verdict(self, image, name="edit.png", **options):
        image.save(self.root/name, **options)
        return compare(self.master, self.root/name)[0]

    def run_cli(self, rows, out="out"):
        manifest = self.root/"pairs.json"
        manifest.write_text(json.dumps(rows), encoding="utf8")
        code = subprocess.run([sys.executable, "fidelity.py", "--manifest", str(manifest),
                               "-o", str(self.root/out)], capture_output=True).returncode
        return code, self.root/out

    def test_metal_tint_is_not_a_pass(self):
        tint = np.uint8(np.asarray(self.edit)*[1, .95, .90])
        self.assertNotEqual(self.verdict(Image.fromarray(tint))["verdict"], "PASS")

    def test_soft_cutout_edge_on_new_background_passes(self):
        """Found by the benchmark: the new background shows through half-transparent edge pixels."""
        with Image.open(self.master) as im:
            soft = im.resize((480, 480), Image.Resampling.LANCZOS)
        soft.save(self.root/"soft.png")
        scene = Image.new("RGB", soft.size, "#f4f4f4")
        scene.paste(soft, mask=soft.getchannel("A"))
        scene.save(self.root/"scene.png")
        self.assertEqual(compare(self.root/"soft.png", self.root/"scene.png")[0]["verdict"], "PASS")

    def test_ordinary_jpeg_export_passes(self):
        result = self.verdict(self.edit, "edit.jpg", quality=95, subsampling=2)
        self.assertEqual(result["verdict"], "PASS")

    def test_one_pixel_move_on_new_background_is_recognised(self):
        with Image.open(self.master) as ref:
            moved = Image.new("RGB", ref.size, "#e3ddd2")
            moved.paste(ref, (1, 0), ref)
        self.assertEqual(self.verdict(moved)["verdict"], "PASS")

    def test_object_added_beside_product_is_reported(self):
        added = self.edit.copy()
        added.paste("#d01040", (2, 2, 25, 41))
        self.assertNotEqual(self.verdict(added)["verdict"], "PASS")

    def test_four_megapixel_images_are_accepted(self):
        with Image.open(self.master) as im:
            big = im.resize((2000, 2000))
        big.save(self.root/"big.png")
        self.assertEqual(compare(self.root/"big.png", self.root/"big.png")[0]["verdict"], "PASS")

    def test_flagged_batch_has_nonzero_exit_code(self):
        code, _ = self.run_cli([dict(id="a", reference="master.png", candidate="recolour.png")])
        self.assertNotEqual(code, 0)

    def test_one_bad_file_keeps_the_other_results(self):
        _, out = self.run_cli([dict(id="a", reference="master.png", candidate="background.png"),
                               dict(id="b", reference="master.png", candidate="absent.png")])
        self.assertTrue((out/"audit.json").exists())

    def test_validator_accepts_command_line_report(self):
        from validate_batch import score
        _, out = self.run_cli([dict(id="a", reference="master.png", candidate="background.png")])
        try:
            score(json.loads((out/"audit.json").read_text(encoding="utf8")), {"a": "ok"})
        except ValueError as error:
            self.fail(str(error))

    def test_reports_show_the_package_version(self):
        """Fixed: the browser HTML and PDF reports used to say 0.7."""
        def text(name):
            return Path(name).read_text(encoding="utf8")

        version = re.search(r'^version = "(\d+\.\d+)', text("pyproject.toml"), re.M)[1]
        labels = {"browser HTML": re.findall(r"Fidelity · v?(\d+\.\d+)", text("index.html")),
                  "browser PDF": re.findall(r"FIDELITY\s+(\d+\.\d+)", text("catalogue.js")),
                  "browser counts": re.findall(r"'Fidelity (\d+\.\d+)", text("catalogue.js")),
                  "command line": re.findall(r"GENMEDIABENCH / (\d+\.\d+)", text("fidelity.py"))}
        for report, found in labels.items():
            with self.subTest(report=report):
                self.assertTrue(found, "version label not found")
                self.assertEqual(set(found), {version})


    @unittest.expectedFailure
    def test_faint_watermark_on_marble_is_reported(self):
        from benchmark.beside import build, pairs
        row = next(r for r in pairs("development") if r["id"] == "R10-watermark")
        files = build(row, self.root)
        self.assertNotEqual(compare(files["original"], files["edit"])[0]["result"], "NO CHANGE FOUND")


if __name__ == "__main__":
    unittest.main()
