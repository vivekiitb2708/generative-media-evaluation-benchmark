"""Descriptive controls on four public-domain Met photographs, never customer data."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from fidelity import compare
from product_masks import Masker

SOURCES = {
    "104865": "https://images.metmuseum.org/CRDImages/es/original/DP-12990-011.jpg",
    "250672": "https://images.metmuseum.org/CRDImages/gr/original/DP-41426-001.jpg",
    "465119": "https://images.metmuseum.org/CRDImages/md/original/sf17-191-7s1b.jpg",
    "479780": "https://images.metmuseum.org/CRDImages/md/original/DP317609.jpg"
}


def source(key, url, folder, cache):
    if cache:
        data = (cache / (key + ".jpg")).read_bytes()
    else:
        req = Request(url, headers={"User-Agent": "GenMediaBench/0.7 public photo check"})
        with urlopen(req, timeout=35) as response:
            data = response.read(25000000)
    path = folder / (key + ".jpg")
    path.write_bytes(data)
    with Image.open(path) as photo:
        photo.thumbnail((720, 720), Image.Resampling.LANCZOS)
        im = photo.convert("RGB")
    return im, hashlib.sha256(data).hexdigest()


def controls(image, folder):
    image.save(folder / "original.png")
    image.save(folder / "jpeg.jpg", quality=90, subsampling=0)
    data = np.array(image)
    # A global chromatic perturbation, not a simulation of a particular editor.
    colour = np.clip(data * [0.72, 1., 1.22], 0, 255).astype("uint8")
    Image.fromarray(colour).save(folder / "colour.png")
    shift = data.copy()
    shift[:, 1:] = data[:, :-1]
    Image.fromarray(shift).save(folder / "shift.png")


def check(out, cache=None):
    out.mkdir(parents=True, exist_ok=False)
    model = Masker()
    results = []
    for key, url in SOURCES.items():
        folder = out / key
        folder.mkdir()
        row = {"id": key, "source": url}
        results.append(row)
        try:
            image, digest = source(key, url, out, cache)
            row["sha256"] = digest
            controls(image, folder)
            mask, info = model.make(image.convert("RGBA"))
            row["coverage"] = info["foreground_fraction"]
            mask.save(folder / "mask.png")
            scores = {}
            for name in ("original.png", "jpeg.jpg", "colour.png", "shift.png"):
                metrics, _ = compare(folder / "original.png", folder / name, folder / "mask.png")
                scores[name.split(".")[0]] = metrics
            row["scores"] = scores
            print(key, row["coverage"], [(k, v["verdict"], v["changed_pct"])
                                         for k, v in scores.items()], flush=True)
        except (OSError, ValueError) as exc:
            row["error"] = str(exc)
            print(key, str(exc), flush=True)
    (out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    if any("error" in r or r["scores"]["original"]["verdict"] != "PASS" for r in results):
        raise SystemExit("Incomplete evaluation or failed identity check. Inspect results.json.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Directory of original JPEGs named by Met ID")
    parser.add_argument("-o", type=Path, required=True)
    args = parser.parse_args()
    check(args.o, args.cache)
