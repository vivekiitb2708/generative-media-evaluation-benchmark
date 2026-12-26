"""Real-photo smoke test with controlled perturbations. No customer files needed."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import urlopen

import numpy as np
from PIL import Image, ImageDraw

from fidelity import audit, load
from product_masks import generate

URL = "https://raw.githubusercontent.com/scikit-image/scikit-image/v0.24.0/skimage/data/coffee.png"
DIGEST = "cc02f8ca188b167c775a7101b5d767d1e71792cf762c33d6fa15a4599b5a8de7"


def fetch(url, tries=5, wait=5):
    """The host is sometimes briefly overloaded. A wrong file is still caught by its checksum."""
    for attempt in range(1, tries+1):
        try:
            with urlopen(url, timeout=30) as response:
                return response.read(1000000)
        except OSError as error:
            if attempt == tries or (isinstance(error, HTTPError) and error.code < 500 and error.code != 429):
                raise
            time.sleep(wait*attempt)


def run(out, local=None, manual=False):
    if local:
        data = local.read_bytes()
    else:
        data = fetch(URL)
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected test fixture")
    out.mkdir(parents=True, exist_ok=False)
    ref = out / "coffee.png"
    ref.write_bytes(data)
    original = load(ref).convert("RGB")
    if manual:
        # An approximate central cup region to isolate comparator behaviour.
        mask = Image.new("L", original.size)
        ImageDraw.Draw(mask).ellipse((181, 28, 395, 215), fill=255)
        region = out / "manual.png"
        mask.save(region)
    else:
        generate([ref], out / "masks")
        region = out / "masks/coffee.png"
    with Image.open(region) as mask_image:
        selected = np.asarray(mask_image) >= 128
    cup = float(selected[70:160, 235:350].mean())
    table = float(selected[50:350, 510:580].mean())
    print(json.dumps(dict(manual=manual, cup=cup, table=table)), flush=True)
    if cup < .8 or table > .2:
        raise AssertionError("Inspect foreground coverage in the two probe rectangles")
    original.save(out / "quality95.jpg", quality=95, subsampling=0)
    for name, coords in [("outside", (520, 130, 560, 180)), ("inside", (270, 95, 300, 120))]:
        test = original.copy()
        ImageDraw.Draw(test).rectangle(coords, fill=(12, 170, 160))
        test.save(out / (name + ".png"))
    cases = [dict(id=name, reference=ref.name, candidate=name, mask=str(region.relative_to(out)))
             for name in ("coffee.png", "quality95.jpg", "outside.png", "inside.png")]
    audit(cases, out, out / "report")
    rows = json.loads((out / "report/audit.json").read_text())["rows"]
    print(json.dumps([(r["id"], r["result"], r["reasons"], r["changed_pct"]) for r in rows]))
    same, saved, outside, inside = rows
    # The manual mask leaves the saucer and spoon outside, so the scene counts as busy. The patch is then missed,
    # which is a known limit, but the report must warn about it.
    beside = outside["busy_background"] if manual else outside["reasons"] == ["object_beside"]
    if (same["result"] != "NO CHANGE FOUND" or saved["result"] != "NO CHANGE FOUND" or not beside
            or inside["result"] != "REVIEW" or "difference" not in inside["reasons"]):
        raise AssertionError("Unexpected decision on a known control")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photo", type=Path)
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("-o", type=Path, required=True)
    args = parser.parse_args()
    run(args.o, args.photo, args.manual)
