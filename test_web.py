"""Exercise the shipped JavaScript against the Python controls. Requires Node."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest

from fidelity import controls, compare, load


@unittest.skipUnless(shutil.which("node"), "Needs Node.js")
class WebTests(unittest.TestCase):
    def test_web_engine(self):
        engine = Path("index.html").read_text(encoding="utf8").split(
            '<script id="engine">')[1].split('</script>')[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cases = controls(root)
            expected = []
            for name in ["master"] + [c["id"] for c in cases]:
                path = root / (name+".png")
                (root/name).write_bytes(load(path).tobytes())
                if name != "master":
                    expected.append(compare(root/"master.png", path, align=False)[0])
            code = """
const read=require("node:fs").readFileSync, assert=require("node:assert/strict")
const a=read("master")
const results=["background","absent-stone","recolour"].map(
 name=>inspect(a,read(name),240,240,null).metrics)
const solid=Buffer.alloc(400,255)
assert.throws(()=>segment(solid,10,10,null,false))
for(let i of [44,45,54,55])solid[i*4]=0
assert.equal(segment(solid,10,10,null,false).size,4)
assert.equal(segment(solid,10,10,null,true).size,100)
assert.equal(inspect(solid,solid,10,10,null).metrics.verdict,'PASS')
const pattern=Buffer.from(Array.from({length:1600},(_,i)=>i%4===3?255:(i*31)%251))
const moved=Buffer.from(pattern)
for(let y=0;y<20;y++)pattern.copy(moved,80*y+4,80*y,80*y+76)
const aligned=inspect(pattern,moved,20,20,null,true).metrics
assert.equal(aligned.verdict,'REVIEW')
assert.deepEqual(aligned.shift_xy,[1,0])
assert.equal(aligned.result,'INCONCLUSIVE')
console.log(JSON.stringify({results,NOT_CHECKED}))
"""
            actual = json.loads(subprocess.check_output(["node", "-e", engine+code], cwd=root))
            self.assertTrue(any("line up" in item for item in actual["NOT_CHECKED"]))
            actual = actual["results"]
            self.assertEqual(len(actual), 3)
            for item, truth in zip(actual, expected):
                for key, value in truth.items():
                    if key in ("position", "outline_gap_px", "colour_shift", "beside", "busy_background"):
                        self.assertIsNone(value)  # The browser cannot align or check tone yet.
                        continue
                    if isinstance(value, float):
                        self.assertAlmostEqual(item[key], value, places=4)
                    else:
                        self.assertEqual(item[key], value)
