"""GenMediaBench • paired, full-reference diagnostics for trusted local files."""
import argparse
import json
from pathlib import Path
import subprocess
import wave
from fractions import Fraction

import numpy as np
from PIL import Image


def image(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=float) / 255


def audio(path):
    with wave.open(str(path), "rb") as f:
        if f.getsampwidth() != 2:
            raise ValueError("Expected PCM16 WAV")
        samples = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
        return f.getframerate(), samples.reshape(-1, f.getnchannels()) / 32768


def video(path):
    meta = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,avg_frame_rate", "-of", "json", str(path)])
    streams = json.loads(meta)["streams"]
    if not streams:
        raise ValueError("Missing video stream")
    s = streams[0]
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-xerror", "-noautorotate", "-i", str(path),
        "-map", "0:v:0", "-vsync", "0", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, s["height"], s["width"], 3)
    return Fraction(s["avg_frame_rate"]), frames.astype(float) / 255


def measure(kind, reference, candidate):
    if kind == "image":
        a, b = image(reference), image(candidate)
    else:
        read = {"video": video, "audio": audio}[kind]
        rate, a = read(reference)
        other, b = read(candidate)
        if rate != other or rate <= 0:
            raise ValueError("Rate mismatch or invalid rate")
    if a.shape != b.shape or not a.size:
        raise ValueError("Empty or unaligned pair")
    delta = b - a
    if kind == "image":
        return {"pixel_mae": np.abs(delta).mean(),
                "edge_error": np.mean([np.abs(np.diff(delta, axis=i)).mean()
                                       for i in (0, 1) if a.shape[i] > 1] or [0])}
    if kind == "video":
        if len(a) < 2:
            raise ValueError("Need at least two frames")
        return {"pixel_mae": np.abs(delta).mean(),
                "temporal_error": np.abs(np.diff(delta, axis=0)).mean()}
    return {"sample_rmse": np.sqrt(np.mean(delta ** 2)),
            "rail_fraction": ((b == -1) | (b == 32767 / 32768)).mean()}


def evaluate(manifest):
    root = manifest.resolve().parent
    rows, seen = [], set()
    for case in json.loads(manifest.read_text(encoding="utf8")):
        labels = {k: case[k] for k in ("id", "variant", "kind")}
        key = tuple(labels.values())
        if not all(isinstance(v, str) and v.strip() for v in key) or key in seen:
            raise ValueError("Invalid or duplicate case labels")
        seen.add(key)
        metrics = measure(case["kind"], root / case["reference"], root / case["candidate"])
        rows.append({**labels, "metrics": {k: round(float(v), 8) for k, v in metrics.items()}})
    if not rows:
        raise ValueError("Empty manifest")
    return {"schema": "gmb/1", "rows": rows}


def demo(root):
    """Generate deterministic signal controls, with no network or model calls."""
    root.mkdir(parents=True, exist_ok=True)
    y, x = np.indices((48, 64))
    pattern = np.stack([50 + 2*x, 60 + 3*y, 90 + 60*((x//6 + y//6) % 2)], axis=-1)
    tone = np.sin(2*np.pi*440*np.arange(8000)/8000)
    cases = []
    for level, label in enumerate(["Reference", "Mild", "Severe"]):
        gain = [0, 8, 32][level]
        pixels = pattern + gain * (2*((x+y) % 2)-1)[..., None]
        Image.fromarray(pixels.astype("uint8")).save(root / f"{label}.png")
        frames = np.array([np.roll(pattern, i, axis=1) + (-1)**i * gain
                           for i in range(12)], dtype="uint8")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt",
                        "rgb24", "-s", "64x48", "-r", "12", "-i", "-", "-c:v", "ffv1",
                        "-pix_fmt", "bgr0", str(root / f"{label}.mkv")],
                       input=frames.tobytes(), check=True)
        with wave.open(str(root / f"{label}.wav"), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", "NONE"))
            f.writeframes(np.clip(np.rint(tone * [16000, 24000, 48000][level]),
                                 -32768, 32767).astype("<i2").tobytes())
        for kind, name, ext in [("image", "Checker noise", "png"),
                                ("video", "Exposure flicker", "mkv"),
                                ("audio", "Tone gain", "wav")]:
            cases.append(dict(id=name, kind=kind, variant=label,
                              reference=f"Reference.{ext}", candidate=f"{label}.{ext}"))
    path = root / "manifest.json"
    path.write_text(json.dumps(cases, indent=2), encoding="utf8")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--manifest", type=Path)
    source.add_argument("--demo", type=Path, help="New directory for synthetic inputs")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if args.demo and args.demo.exists():
        parser.error("Choose a new directory for the demo")
    result = evaluate(args.manifest or demo(args.demo))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
