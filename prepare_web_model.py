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
            "u2netp.onnx": URL,
        }.items():
            with urlopen(url, timeout=90) as response:
                data = response.read()
            if name.endswith(".onnx") and hashlib.md5(data, usedforsecurity=False).hexdigest() != "8e83ca70e441ab06c318d82300c84806":
                raise ValueError("Model differs from the published rembg fixture")
            (stage / name).write_bytes(data)
        manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(stage.iterdir())}
        print(json.dumps(manifest))
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2))
        shutil.copytree(stage, destination)


if __name__ == "__main__":
    assemble(Path("web-assets"))
