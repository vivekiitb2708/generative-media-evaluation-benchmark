"""Test the checker on private before-and-after pairs from studios.

plan   reads the record sheet, checks the files and locks about half the pairs, by product, as a final test
check  compares one half and sets the results beside what the client would accept

Nothing is uploaded. Folders inside a Git repository are refused, so client images cannot be committed by accident.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import random
import secrets
import sys

from fidelity import audit, load
from tone import STRICT, ColourLimits

PAIR, CHANGED, ACCEPT, PRODUCT = "Pair", "What changed", "Would the client accept it?", "Product"
ORIGINAL, EDITED, USE = "Original file", "Edited file", "Use (tester fills in)"
COLUMNS = (PAIR, CHANGED, ACCEPT, PRODUCT, ORIGINAL, EDITED, USE)
ANSWERS = ("Yes", "No", "Not sure")
DEVELOPMENT, FINAL = "Development", "Final test (locked)"
PLAN = "plan.json"


def outside_git(folder):
    folder = Path(folder).resolve()
    for parent in (folder, *folder.parents):
        if (parent/".git").exists():
            raise ValueError(f"{folder} is inside the Git repository {parent}. Keep client images outside it")
    return folder


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_sheet(path, images):
    """Return the filled rows. Every problem is reported at once, so the sheet is corrected in one go."""
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        absent = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if absent:
            raise ValueError("The sheet has no column named: "+", ".join(absent))
        rows = [{k: (r[k] or "").strip() for k in COLUMNS} for r in reader]
    rows = [r for r in rows if any(r[c] for c in COLUMNS if c not in (PAIR, USE))]
    wrong, seen, stems, uses = [], set(), {}, {}
    for r in rows:
        name = r[PAIR] or "A row without a pair number"
        wrong += [f"{name}: '{c}' is empty" for c in COLUMNS[:-1] if not r[c]]
        if r[PAIR].casefold() in seen:
            wrong.append(f"{name}: the pair number is used twice")
        seen.add(r[PAIR].casefold())
        if r[ACCEPT] and r[ACCEPT] not in ANSWERS:
            wrong.append(f"{name}: '{ACCEPT}' must be Yes, No or Not sure")
        for c in (ORIGINAL, EDITED):
            place = (images/r[c]).resolve()
            if r[c] and (not place.is_relative_to(images) or not place.is_file()):
                wrong.append(f"{name}: {r[c]} is not in the images folder")
        if r[ORIGINAL] and r[ORIGINAL] == r[EDITED]:
            wrong.append(f"{name}: the original and the edit are the same file")
        if stems.setdefault(Path(r[ORIGINAL]).stem.casefold(), r[ORIGINAL]) != r[ORIGINAL]:
            wrong.append(f"{name}: two originals share the name {Path(r[ORIGINAL]).stem}, so their masks would clash")
        if r[USE] not in ("", DEVELOPMENT, FINAL):
            wrong.append(f"{name}: '{USE}' must be {DEVELOPMENT} or {FINAL}")
        if uses.setdefault(r[PRODUCT].casefold(), r[USE]) != r[USE]:
            wrong.append(f"{name}: all pairs of product {r[PRODUCT]} must have the same use")
    if rows and len({bool(r[USE]) for r in rows}) > 1:
        wrong.append(f"Fill in '{USE}' for every pair, or leave it empty for all of them")
    if len(uses) < 2:
        wrong.append("At least two products are needed, one for each half")
    if wrong:
        raise ValueError("Correct the sheet or files first:\n- "+"\n- ".join(wrong))
    return rows


def split(rows, seed):
    """Choose whole products at random until the final test holds at least half the pairs."""
    size = {}
    for r in rows:
        size[r[PRODUCT].casefold()] = size.get(r[PRODUCT].casefold(), 0)+1
    products = sorted(size)
    random.Random(seed).shuffle(products)
    final, total = set(), 0
    for p in products[:-1]:   # One product always stays for development.
        if total*2 >= len(rows):
            break
        final.add(p)
        total += size[p]
    return final


def plan(sheet, images, out, seed=None):
    images, out = outside_git(images), outside_git(out)
    if (out/PLAN).exists():
        raise ValueError("This folder already has a plan. Choosing the final test again would spoil it")
    rows = read_sheet(sheet, images)
    chosen = all(r[USE] for r in rows)
    seed = seed or secrets.token_hex(8)
    final = {r[PRODUCT].casefold() for r in rows if r[USE] == FINAL} if chosen else split(rows, seed)
    if chosen and not 0 < len(final) < len({r[PRODUCT].casefold() for r in rows}):
        raise ValueError("Each half needs at least one product")
    pairs = [dict(id=r[PAIR], product=r[PRODUCT], use=FINAL if r[PRODUCT].casefold() in final else DEVELOPMENT,
                  changed=r[CHANGED], accept=r[ACCEPT], original=r[ORIGINAL], edited=r[EDITED],
                  original_sha256=digest(images/r[ORIGINAL]), edited_sha256=digest(images/r[EDITED])) for r in rows]
    files = {}
    for p in pairs:   # The same picture under two product codes would leak from one half into the other.
        for kind in ("original_sha256", "edited_sha256"):
            if files.setdefault(p[kind], p["use"]) != p["use"]:
                raise ValueError(f"{p['id']}: this image is also listed under another product, in the other half")
    report = dict(schema="studio-plan/1", made=now(), chosen_by="record sheet" if chosen else "random", seed=None if chosen else seed,
                  images=str(images), pairs=pairs, final_opened=[])
    out.mkdir(parents=True, exist_ok=True)
    save(out/PLAN, report)
    return report


def is_cutout(path):
    try:
        return load(path).getchannel("A").getextrema()[0] < 128
    except (OSError, ValueError):
        return False


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n", encoding="utf8")


def tally(pairs, rows):
    """Counts only. A handful of pairs cannot support a percentage."""
    result = {r["id"]: r["result"] for r in rows}

    def count(group):
        flags = [result[p["id"]] for p in group]
        return dict(pairs=len(flags), sent_to_a_person=sum(f in ("REVIEW", "CHANGED") for f in flags),
                    nothing_found=flags.count("NO CHANGE FOUND"), no_answer=sum(f in ("INCONCLUSIVE", "ERROR") for f in flags))

    kinds = sorted({k.strip() for p in pairs for k in p["changed"].split(",") if k.strip()})
    return dict(by_client_answer={a: count([p for p in pairs if p["accept"] == a]) for a in ANSWERS},
                by_change={k: count([p for p in pairs if k in [x.strip() for x in p["changed"].split(",")]]) for k in kinds},
                missed=[p["id"] for p in pairs if p["accept"] == "No" and result[p["id"]] == "NO CHANGE FOUND"],
                flagged_though_accepted=[p["id"] for p in pairs if p["accept"] == "Yes" and result[p["id"]] in ("REVIEW", "CHANGED")])


def check(folder, masks=None, reason=None, limits=ColourLimits()):
    """Compare development pairs, or the final test when a reason for opening it is given."""
    folder = outside_git(folder)
    data = json.loads((folder/PLAN).read_text(encoding="utf8"))
    images, use = outside_git(data["images"]), FINAL if reason else DEVELOPMENT
    pairs = [p for p in data["pairs"] if p["use"] == use]
    cases, wrong = [], []
    for p in pairs:
        for kind in ("original", "edited"):
            place = images/p[kind]
            if not place.is_file() or digest(place) != p[kind+"_sha256"]:
                wrong.append(f"{p['id']}: {p[kind]} is missing or has changed since the plan was made")
        case = dict(id=p["id"], reference=str(images/p["original"]), candidate=str(images/p["edited"]))
        mask = Path(masks).resolve()/(Path(p["original"]).stem+".png") if masks else None
        if mask and mask.is_file():
            case["mask"] = str(mask)
        elif (images/p["original"]).is_file() and not is_cutout(images/p["original"]):
            wrong.append(f"{p['id']}: {p['original']} needs a mask named {Path(p['original']).stem}.png")
        cases.append(case)
    if wrong:   # Before opening is recorded, so a missing mask does not use up the final test.
        raise ValueError("Nothing was checked:\n- "+"\n- ".join(wrong))
    try:
        release = version("genmediabench")
    except PackageNotFoundError:
        release = "not installed"
    if reason:
        data["final_opened"].append(dict(when=now(), reason=reason, version=release))
        save(folder/PLAN, data)
    name = ("final" if reason else "development")+"-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    audit(cases, images, folder/name, limits=limits)
    rows = json.loads((folder/name/"audit.json").read_text(encoding="utf8"))["rows"]
    summary = dict(schema="studio-result/1", use=use, version=release, products=len({p["product"].casefold() for p in pairs}),
                   times_final_opened=len(data["final_opened"]), colour_limits=limits.words(), **tally(pairs, rows))
    save(folder/name/"summary.json", summary)
    return summary, folder/name


def describe(s):
    lines = [f"{s['use']}: {sum(v['pairs'] for v in s['by_client_answer'].values())} pairs, {s['products']} products. {s['colour_limits']}"]
    for answer, words in (("No", "Client would reject"), ("Yes", "Client would accept"), ("Not sure", "Client not sure")):
        n = s["by_client_answer"][answer]
        lines.append(f"{words}: {n['pairs']} pairs. {n['sent_to_a_person']} sent to a person, "
                     f"{n['nothing_found']} nothing found, {n['no_answer']} no answer")
    lines.append("Missed (client would reject, nothing found): "+(", ".join(s["missed"]) or "none"))
    lines.append("Flagged though accepted: "+(", ".join(s["flagged_though_accepted"]) or "none"))
    if s["use"] == FINAL and s["times_final_opened"] > 1:
        lines.append(f"The final test has now been opened {s['times_final_opened']} times. Only the first result counts as unseen.")
    lines.append("So few pairs show where the checker fails, not how often.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = parser.add_subparsers(dest="job", required=True)
    one = jobs.add_parser("plan", help="Check the sheet and files, and lock the final test")
    one.add_argument("sheet", type=Path, help="The Pairs tab of the record sheet, downloaded as CSV")
    one.add_argument("images", type=Path, help="Folder with the image files")
    one.add_argument("-o", "--output", type=Path, required=True, help="Private folder for the plan and reports")
    two = jobs.add_parser("check", help="Compare the development half")
    two.add_argument("folder", type=Path, help="The folder that holds plan.json")
    two.add_argument("--masks", type=Path, help="Folder of masks named after the originals")
    two.add_argument("--open-final-test", metavar="REASON", help="Compare the locked half instead. This is recorded")
    two.add_argument("--strict-colour", action="store_true", help="For clients who allow no colour change")
    args = parser.parse_args()
    try:
        if args.job == "plan":
            made = plan(args.sheet, args.images, args.output)["pairs"]
            for use in (DEVELOPMENT, FINAL):
                part = [p for p in made if p["use"] == use]
                print(f"{use}: {len(part)} pairs, {len({p['product'].casefold() for p in part})} products: "+", ".join(p["id"] for p in part))
                for answer, word in (("Yes", "accept"), ("No", "reject")):
                    if not any(p["accept"] == answer for p in part):
                        print(f"  Note: this half has no pair the client would {word}")
        else:
            if args.open_final_test is not None and not args.open_final_test.strip():
                raise ValueError("Give a reason for opening the final test")
            summary, place = check(args.folder, args.masks, args.open_final_test, STRICT if args.strict_colour else ColourLimits())
            print(describe(summary))
            print(f"Report: {place/'audit.html'}")
    except (OSError, ValueError, KeyError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
