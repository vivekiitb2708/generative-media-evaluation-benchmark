"""Run every regression suite. Fails if a required tool is missing, so nothing is skipped quietly."""
from importlib.metadata import version
import platform
import shutil
import subprocess
import sys

missing = [tool for tool in ("node", "ffmpeg", "ffprobe") if not shutil.which(tool)]
if missing:
    sys.exit("Install before testing: " + ", ".join(missing))

print("Python", platform.python_version(), "on", platform.system(),
      *(f"· {name} {version(name)}" for name in ("numpy", "opencv-python-headless", "Pillow", "scipy")), flush=True)
failed = []
for command in ([sys.executable, "-m", "unittest", "-v"],
                ["node", "test_catalogue.cjs"], ["node", "test_pilot.cjs"]):
    code = subprocess.run(command).returncode
    print(" ".join(command[-2:]), "passed" if not code else f"FAILED with exit code {code}", flush=True)
    if code:
        failed.append(command)
sys.exit(bool(failed))
