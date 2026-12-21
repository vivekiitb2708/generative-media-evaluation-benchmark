"""Assemble optional, same-origin inference assets from pinned upstream releases."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

VERSION = "1.20.1"
URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"


def assemble(destination):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        subprocess.run(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund",
                        "--prefix", temp, f"onnxruntime-web@{VERSION}"], check=True)
        package = root / "node_modules/onnxruntime-web"
        stage = root / "assets"
        stage.mkdir()
        for name in ("ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"):
            shutil.copyfile(package / "dist" / name, stage / name)
        for name, url in {
            "ORT-LICENSE.txt": "https://raw.githubusercontent.com/microsoft/onnxruntime/v1.20.1/LICENSE",
            "ORT-NOTICES.txt": "https://raw.githubusercontent.com/microsoft/onnxruntime/v1.20.1/ThirdPartyNotices.txt",
            "U2NET-LICENSE.txt": "https://raw.githubusercontent.com/xuebinqin/U-2-Net/master/LICENSE",
            "coffee.png": "https://raw.githubusercontent.com/scikit-image/scikit-image/v0.24.0/skimage/data/coffee.png",
            "u2netp.onnx": URL,
        }.items():
            with urlopen(url, timeout=90) as response:
                data = response.read()
            if name == "coffee.png" and hashlib.sha256(data).hexdigest() != "cc02f8ca188b167c775a7101b5d767d1e71792cf762c33d6fa15a4599b5a8de7":
                raise ValueError("Unexpected photograph")
            if name.endswith(".onnx") and hashlib.sha256(data).hexdigest() != "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8":
                raise ValueError("Model differs from the published rembg fixture")
            (stage / name).write_bytes(data)
        manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(stage.iterdir())}
        print(json.dumps(manifest))
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2))
        shutil.copytree(stage, destination)


if __name__ == "__main__":
    assemble(Path("web-assets"))
