"""Run the benchmark: python -m benchmark.run --split validation -o runs/validation.json"""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import tempfile
import time
import tracemalloc

from benchmark.dataset import MANIFEST_SHA256, build, manifest_hash, pairs
from benchmark.methods import METHODS, TUNED, best_limit
from benchmark.score import summarise


def code_hash():
    """Identify the drawing code. Two reports are comparable only when this and the pair list match."""
    folder = Path(__file__).parent
    text = "".join((folder/name).read_text(encoding="utf8") for name in ("render.py", "edits.py", "dataset.py"))
    return hashlib.sha256(text.encode()).hexdigest()


def measure(split, limits=None, only=None):
    """Answer every pair in a split. Tuned methods use limits learned on development only."""
    rows = {name: [] for name in METHODS}
    memory, cache = {}, {}
    with tempfile.TemporaryDirectory() as folder:
        for row in pairs(split):
            if only and row["number"] not in only:
                continue
            files = build(row, Path(folder), cache)
            for name, method in METHODS.items():
                if name not in memory:  # Traced once, apart from timing, because tracing is slow.
                    tracemalloc.start()
                    method(files["original"], files["edit"])
                    memory[name] = tracemalloc.get_traced_memory()[1]/1e6
                    tracemalloc.stop()
                start = time.perf_counter()
                answer, score = method(files["original"], files["edit"])
                rows[name].append(dict(row, answer=answer, score=score, seconds=time.perf_counter()-start))
            files["edit"].unlink()
    limits = limits or {name: best_limit(rows[name]) for name in TUNED}
    for name in TUNED:
        for r in rows[name]:
            r["answer"] = "flag" if r["score"] >= limits[name] else "clear"
    return rows, limits, memory


def table(report):
    def show(method, name):
        value, span = method[name], method["intervals"][name]
        return "n/a" if value is None else f"{value:.0%} ({span[0]:.0%} to {span[1]:.0%})"

    names = ("recall", "false_positive_rate", "precision", "f1", "inconclusive_rate")
    lines = ["| Method | Changes caught | False alarms | Precision | F1 | No answer |", "|---|---|---|---|---|---|"]
    lines += [f"| {k} | "+" | ".join(show(m, n) for n in names)+" |" for k, m in report["methods"].items()]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["development", "validation", "test"], required=True)
    parser.add_argument("--limits", type=Path, help="Development report that supplies tuned limits")
    parser.add_argument("--open-locked-test", metavar="REASON", help="Required for the test split. Recorded in the report")
    parser.add_argument("--expect", type=Path, help="Fail if the checker's answers differ, in default or strict mode from this report")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if args.split == "test" and not args.open_locked_test:
        parser.error("The test split is locked. Open it once per release with --open-locked-test and a reason")
    if args.split != "development" and not args.limits:
        parser.error("Give --limits, so no limit is learned from this split")
    if manifest_hash() != MANIFEST_SHA256:
        parser.error("The pair list has changed. Results would not be comparable")
    limits = json.loads(args.limits.read_text())["limits"] if args.limits else None
    rows, limits, memory = measure(args.split, limits)
    report = dict(schema="benchmark/1", data="Rendered illustrations, not photographs or real AI edits",
                  split=args.split, opened_because=args.open_locked_test, manifest_sha256=MANIFEST_SHA256,
                  drawing_sha256=code_hash(),
                  versions={k: version(k) for k in ("genmediabench", "numpy", "opencv-python-headless", "Pillow", "scipy")}
                  | dict(python=platform.python_version(), system=platform.system()),
                  limits=limits, methods={k: dict(summarise(v), peak_memory_mb=memory[k]) for k, v in rows.items()},
                  answers={k: {r["id"]: r["answer"] for r in v} for k, v in rows.items()})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1)+"\n", encoding="utf8")
    print(table(report))
    if args.expect:
        old = json.loads(args.expect.read_text(encoding="utf8"))
        if old["drawing_sha256"] != report["drawing_sha256"]:
            raise SystemExit("The drawing code changed. Publish new results before comparing")
        moved = [f"{name} {k}: {old['answers'][name].get(k)} -> {v}" for name in ("current", "strict")
                 for k, v in report["answers"][name].items() if old["answers"][name].get(k) != v]
        if moved:
            raise SystemExit("Answers differ from the published report:\n"+"\n".join(moved))
        print("Matches the published report")


if __name__ == "__main__":
    main()
