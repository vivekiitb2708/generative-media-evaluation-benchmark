"""Score a Fidelity report against independent labels.

Labels use the filename stem for browser batches and the pair ID for command-line reports.
"""
import argparse
import json
from pathlib import Path

from fidelity import RESULTS

OLD_NAMES = {"PASS": "NO CHANGE FOUND", "REVIEW": "REVIEW", "FAIL": "REVIEW", "ERROR": "ERROR"}
KEYS = {"fidelity-batch/1": "key", "fidelity/1": "id"}


def score(report, labels):
    field = KEYS.get(report.get("schema"))
    if not field or not report.get("rows"):
        raise ValueError("Expected a nonempty Fidelity batch or audit JSON")
    rows = report["rows"]
    keys = {r[field] for r in rows}
    if len(keys) != len(rows) or keys != set(labels):
        raise ValueError("Expected one independent label per unique report key")
    groups = {k: [] for k in ("detected", "missed", "false_alarm", "clear", "unscored")}
    for row in rows:
        key = row[field]
        result = row["result"] if "result" in row else OLD_NAMES.get(row.get("verdict"))
        if result not in RESULTS or labels[key] not in ("ok", "defect"):
            raise ValueError("Invalid result or label")
        flag = result != "NO CHANGE FOUND"
        if result in ("INCONCLUSIVE", "ERROR"):
            category = "unscored"
        elif labels[key] == "defect":
            category = "detected" if flag else "missed"
        else:
            category = "false_alarm" if flag else "clear"
        groups[category].append(key)

    def rate(a, b):
        x, y = len(groups[a]), len(groups[b])
        return x / (x+y) if x+y else None

    return dict(synthetic=report.get("synthetic"), total=len(rows), cases=groups,
                scored_recall=rate("detected", "missed"),
                scored_false_alarm_rate=rate("false_alarm", "clear"),
                inconclusive_rate=sum(r["result"] == "INCONCLUSIVE" for r in rows)/len(rows)
                if all("result" in r for r in rows) else None,
                coverage=1-len(groups["unscored"])/len(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("labels", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(json.loads(args.batch.read_text(encoding="utf8")),
                           json.loads(args.labels.read_text(encoding="utf8"))), indent=2))


if __name__ == "__main__":
    main()
