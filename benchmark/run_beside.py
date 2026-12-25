"""Score things added beside the product: python -m benchmark.run_beside --split validation -o runs/beside.json"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

from benchmark.beside import ADDED, SCENERY, build, pairs
from benchmark.run import code_hash
from benchmark.score import interval, summarise
from fidelity import NotComparable, compare


def touches(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def measure(split):
    """An addition counts as caught only when one of the reported boxes is on it."""
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        for row in pairs(split):
            files = build(row, Path(folder))
            start, busy = time.perf_counter(), None
            try:
                m = compare(files["original"], files["edit"])[0]
                busy = m["busy_background"]
                if row["truth"] == "changed":
                    answer = "flag" if any(touches(files["added_box"], b) for b in m["beside"]) else "clear"
                else:
                    answer = "clear" if m["result"] == "NO CHANGE FOUND" else "flag"
            except NotComparable:
                answer = "none"
            rows.append(dict(row, answer=answer, busy=busy, seconds=time.perf_counter()-start))
            files["edit"].unlink()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["development", "validation", "test"], required=True)
    parser.add_argument("--open-locked-test", metavar="REASON", help="Required for the test split. Recorded in the report")
    parser.add_argument("--expect", type=Path, help="Fail if any answer differs from this report")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if args.split == "test" and not args.open_locked_test:
        parser.error("The test split is locked. Open it once per release with --open-locked-test and a reason")
    rows = measure(args.split)
    source = Path(__file__).with_name("beside.py").read_text(encoding="utf8")
    report = dict(schema="benchmark-beside/1", data="Rendered illustrations, not photographs or real AI edits",
                  split=args.split, opened_because=args.open_locked_test,
                  drawing_sha256=hashlib.sha256((source+code_hash()).encode()).hexdigest(),
                  result=summarise(rows), answers={r["id"]: r["answer"] for r in rows},
                  missed_on_busy_background=sum(r["truth"] == "changed" and r["answer"] == "clear" and bool(r["busy"]) for r in rows))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1)+"\n", encoding="utf8")
    by = report["result"]["by_category"]
    for title, names, wrong in (("Missed additions", ADDED, "clear"), ("False alarms", SCENERY, "flag")):
        rate = "false_negative_rate" if wrong == "clear" else "false_positive_rate"
        low, high = interval(rows, rate)
        print(f"{title}: {report['result'][rate]:.0%} ({low:.0%} to {high:.0%})")
        for name in names:
            print(f"  {name.replace('_', ' ')}: {by[name][wrong]} of {by[name]['pairs']}")
    if args.expect:
        old = json.loads(args.expect.read_text(encoding="utf8"))
        if old["drawing_sha256"] != report["drawing_sha256"]:
            raise SystemExit("The drawing code changed. Publish new results before comparing")
        moved = [k for k, v in report["answers"].items() if old["answers"].get(k) != v]
        if moved:
            raise SystemExit("Answers differ from the published report: "+", ".join(moved))
        print("Matches the published report")


if __name__ == "__main__":
    main()
