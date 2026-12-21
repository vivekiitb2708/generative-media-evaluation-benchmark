"""Create reviewable masks from original photos only. No image upload."""
import argparse
import json
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image

from fidelity import load


class Masker:
    """Lazily load one CPU session, reused across the batch."""

    def __init__(self):
        self.session = None

    def predict(self, image):
        if self.session is None:
            try:
                from rembg import new_session
            except ImportError as exc:
                raise RuntimeError('Install the optional model with python -m pip install ".[segment]"') from exc
            self.session = new_session("u2netp", providers=["CPUExecutionProvider"])
        return self.session.predict(image.convert("RGB"))[0]

    def make(self, image):
        alpha = image.getchannel("A")
        if alpha.getextrema()[0] < 128:
            raw, method = alpha, "alpha"
        else:
            raw, method = self.predict(image), "u2netp"
        if raw.size != image.size or raw.mode != "L":
            raise ValueError("Model did not return an aligned grayscale mask")
        data = np.asarray(raw) >= 128
        if not data.any() or data.all():
            raise ValueError("Empty or full mask. Supply a manually checked mask.")
        mask = Image.fromarray(data.astype("uint8") * 255)
        return mask, {"source": method, "foreground_fraction": round(float(data.mean()), 6)}


def generate(files, output, model=None):
    model = model or Masker()
    names = [f.stem.casefold() for f in files]
    if not names or len(set(names)) != len(names):
        raise ValueError("Select originals with unique filename stems")
    if output.exists():
        raise FileExistsError("Choose a fresh output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "masks"
        stage.mkdir()
        rows = []
        for source in files:
            mask, details = model.make(load(source))
            name = source.stem + ".png"
            mask.save(stage / name)
            rows.append(dict(original=source.name, mask=name, **details))
        (stage / "masks.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
        stage.rename(output)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("originals", type=Path, nargs="+")
    parser.add_argument("-o", "--output", required=True, type=Path)
    args = parser.parse_args()
    rows = generate(args.originals, args.output)
    print(f"Created {len(rows)} masks. Inspect edges and small details before scoring.")


if __name__ == "__main__":
    main()
