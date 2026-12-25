"""Audit aligned product edits in sRGB. All processing is local."""
import argparse
import base64
from html import escape
import io
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError
from scipy.ndimage import find_objects, label, uniform_filter


# CHANGED is reserved. Without alignment, a large difference may only mean the product moved.
RESULTS = ("NO CHANGE FOUND", "REVIEW", "CHANGED", "INCONCLUSIVE", "ERROR")
NOT_CHECKED = ["slight overall colour shifts, such as a metal tint",
               "objects added outside the checked area",
               "small marks and details below the change limits",
               "whether the camera angle matches"]


class NotComparable(ValueError):
    """The pair was read, but a comparison would not mean anything."""


def interpret(raw_verdict, shift, lost):
    """Turn threshold decisions into a result and reasons that claim no more than was measured."""
    if shift:
        return "INCONCLUSIVE", ["possible_shift"]
    if raw_verdict == "PASS":
        return "NO CHANGE FOUND", []
    return "REVIEW", ["large_difference" if raw_verdict == "FAIL" else "difference"] + ["lost_opacity"]*bool(lost)


def lab(rgb):
    """D65 sRGB [0,1] to CIELAB."""
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    xyz = linear @ np.array([[.4124564, .3575761, .1804375],
                             [.2126729, .7151522, .0721750],
                             [.0193339, .1191920, .9503041]]).T
    v = xyz / [.95047, 1, 1.08883]
    x, y, z = np.where(v > (6/29)**3, np.cbrt(v), v * 841/108 + 4/29).transpose(2, 0, 1)
    return np.stack([116*y - 16, 500*(x-y), 200*(y-z)], axis=-1)


def similarity(a, b, mask):
    """Mean foreground SSIM with mask-normalized 7x7 population moments."""
    x, y = (im @ [.299, .587, .114] for im in (a, b))
    weight = np.maximum(uniform_filter(mask.astype(float), 7), 1e-12)

    def avg(v):
        return uniform_filter(v * mask, 7) / weight

    u, v = avg(x), avg(y)
    contrast = (2*(avg(x*y)-u*v) + .03**2) / (
        avg(x*x)-u*u + avg(y*y)-v*v + .03**2)
    return float(np.clip(((2*u*v + .01**2)/(u*u+v*v + .01**2)*contrast)[mask].mean(), -1, 1))


def load(path):
    with Image.open(path) as im:
        if im.width * im.height > 2_000_000 or getattr(im, 'n_frames', 1) != 1:
            raise ValueError("Use a single still up to 2 MP")
        return ImageOps.exif_transpose(im).convert("RGBA")


def alignment(ref, edit):
    """Detect exact one-pixel translations over the overlapping RGBA region."""
    a, b = np.asarray(ref), np.asarray(edit)
    h, w = a.shape[:2]
    if min(h, w) < 7:
        return None
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        y, x = max(0, -dy), max(0, -dx)
        end_y, end_x = h-max(0, dy), w-max(0, dx)
        if np.array_equal(a[y:end_y, x:end_x], b[y+dy:end_y+dy, x+dx:end_x+dx]):
            return [dx, dy]
    return None


def compare(reference, candidate, mask_path=None):
    ref, edit = load(reference), load(candidate)
    region = load(mask_path).convert("L") if mask_path else ref.getchannel("A")
    if ref.size != edit.size:
        raise NotComparable("The original and edit have different dimensions")
    if region.size != ref.size:
        raise ValueError("The mask and original have different dimensions")
    mask = np.asarray(region) >= 128
    if not mask.any() or (mask.all() and not mask_path):
        raise ValueError("Provide a white-on-black mask or transparent reference cutout")
    if np.any(np.asarray(ref)[..., 3][mask] < 128):
        raise ValueError("Mask covers transparent reference pixels")
    a, b = [np.asarray(im.convert("RGB"), dtype=float)/255 for im in (ref, edit)]
    missing = (np.asarray(edit)[..., 3] < 128) & mask
    b[missing] = 0
    delta = np.linalg.norm(lab(a) - lab(b), axis=2)
    changed = ((delta >= 10) & mask) | missing
    area = int(mask.sum())
    fraction = changed.sum() / area
    score = similarity(a, b, mask)
    groups, count = label(changed, np.ones((3, 3)))
    sizes = np.bincount(groups.ravel())[1:]
    box = None
    if count:
        row, col = find_objects(groups, max_label=count)[sizes.argmax()]
        box = [col.start, row.start, col.stop, row.stop]
    if fraction >= .15 or score < .75:
        verdict = "FAIL"
    elif fraction >= .005 or score < .97 or missing.any() or (count and sizes.max() >= 16):
        verdict = "REVIEW"
    else:
        verdict = "PASS"
    raw_verdict = verdict
    offset = alignment(ref, edit) if verdict != "PASS" else None
    if offset:
        verdict = "REVIEW"
    result, reasons = interpret(raw_verdict, offset, missing.any())
    metrics = dict(result=result, reasons=reasons, raw_verdict=raw_verdict, shift_xy=offset, verdict=verdict, mean_delta_e=round(float(delta[mask].mean()), 4),
                   masked_ssim=round(score, 6), changed_pct=round(float(fraction)*100, 4),
                   lost_alpha_pixels=int(missing.sum()), largest_change_xyxy=box)
    heat = np.zeros_like(a)
    heat[mask] = [.15, .24, .3]
    strength = np.clip(delta/40, 0, 1)
    heat[mask] += strength[mask, None] * [.85, .25, -.18]
    heat[missing] = [1, 0, .55]
    overlay = Image.fromarray(np.uint8(heat*255))
    if box:
        ImageDraw.Draw(overlay).rectangle([*box[:2], box[2]-1, box[3]-1], outline="white")
    return metrics, (ref, edit, overlay)


def controls(folder):
    """Procedural jewellery test pattern with a ring of accent stones."""
    ref = Image.new("RGBA", (240, 240))
    draw = ImageDraw.Draw(ref)
    draw.ellipse((32, 32, 208, 208), fill="#9c641e")
    draw.ellipse((35, 35, 205, 205), fill="#e6b661")
    draw.ellipse((54, 54, 186, 186), fill="#ffdf95")
    draw.ellipse((60, 60, 180, 180), fill="#113e58")
    for i in range(16):
        t = np.pi*i/8
        x, y = round(120+75*np.cos(t)), round(120+75*np.sin(t))
        draw.ellipse((x-8, y-8, x+8, y+8), fill="white", outline="#886432", width=2)
        draw.polygon([(x-5,y), (x,y-5), (x+5,y), (x,y+5)], fill="#b1d4e8")
        p, q = [(120+int(57*np.cos(k)), 120+int(57*np.sin(k))) for k in (t,t+np.pi/8)]
        draw.polygon([(120,120),p,q], fill=["#168792","#085465","#479ca2","#126c75"][i%4])
    draw.regular_polygon((120,120,35), 8, fill="#0b444e", outline="#69b8b4")
    ref.save(folder/"master.png")
    cases = []
    for name in ("background", "absent-stone", "recolour"):
        im = Image.new("RGB", ref.size, "#e3ddd2")
        im.paste(ref, mask=ref.getchannel("A"))
        if name == "absent-stone":
            ImageDraw.Draw(im).ellipse((187,112,203,128), fill="#e6b661")
        if name == "recolour":
            ImageDraw.Draw(im).regular_polygon((120,120,35), 8, fill="#a12949")
            # Change all gemstone facets while preserving the setting.
            pixels = np.array(im)
            blue = pixels[..., 2] > pixels[..., 0]
            yy, xx = np.indices(blue.shape)
            select = blue & ((xx-120)**2+(yy-120)**2 < 60**2)
            pixels[select] = pixels[select][:, [2,0,1]]
            im = Image.fromarray(pixels)
        im.save(folder/f"{name}.png")
        cases.append(dict(id=name, reference="master.png", candidate=f"{name}.png"))
    return cases


STYLE = """
*{box-sizing:border-box}body{margin:auto;max-width:990px;padding:4%;background:#f3f5f4;color:#112e38;font:16px/1.5 system-ui}
header,article{padding:4%;border-radius:16px;margin-bottom:20px;break-inside:avoid}
header{background:#10373e;color:white}small{color:#8bdfca;letter-spacing:2px}
h1,h2,p{margin:6px 0}h1{font:normal clamp(32px,6vw,55px) Georgia}
article{background:white;border:1px solid #dee5e4}
b{float:right;padding:6px 12px;border-radius:6px;font-size:13px}
.NO-CHANGE-FOUND{background:#cdf5df}.CHANGED{background:#ffd8d5}.INCONCLUSIVE{background:#e2dcf5}.REVIEW{background:#ffe5ac}.ERROR{background:#dfe4e6}
section{display:grid;grid-template-columns:repeat(3,1fr);gap:2%;margin:18px 0}
figure{margin:0;text-align:center;font-size:13px;color:#44616c}
img{width:100%;display:block;background:#eef3f4;border-radius:10px;margin-bottom:6px}
h2{overflow-wrap:anywhere;font-size:21px}footer{font-size:14px}
@media print{body{background:white}header{background:white;color:black}small{color:black}}
"""


def preview(im, title):
    im.thumbnail((640, 640))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode()
    return f'<figure><img alt="{title}" src="data:image/png;base64,{encoded}">{title}</figure>'


class BatchError(ValueError):
    """The whole batch cannot start, for example because an ID is repeated."""


def check_batch(cases):
    """Reject problems that make every result ambiguous before reading any image."""
    if not isinstance(cases, list) or not cases:
        raise BatchError("Supply a nonempty JSON array")
    seen = set()
    for case in cases:
        name = case.get("id") if isinstance(case, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise BatchError("Every pair needs a nonempty text ID")
        if name in seen:
            raise BatchError(f"Repeated ID: {name}")
        seen.add(name)


def reason(error, case):
    """Explain a failed pair without exposing full folder paths in a shared report."""
    if isinstance(error, KeyError):
        return f"Missing entry in the manifest: {error.args[0]}"
    if isinstance(error, FileNotFoundError):
        names = [Path(case[k]).name for k in ("reference", "candidate", "mask")
                 if isinstance(case.get(k), str) and Path(case[k]).name == Path(error.filename or "").name]
        return "File not found: " + (names[0] if names else "check the manifest")
    if isinstance(error, UnidentifiedImageError):
        return "A file is not a readable image"
    if type(error) in (ValueError, NotComparable):
        return str(error)
    return f"This pair could not be read or compared ({type(error).__name__})"


def exit_code(rows):
    """0: no change found in any pair. 1: something was flagged. 2: nothing flagged, but a pair has no answer."""
    results = {row["result"] for row in rows}
    if results & {"REVIEW", "CHANGED"}:
        return 1
    return 0 if results == {"NO CHANGE FOUND"} else 2


def count(rows):
    """Summarise results. CHANGED is left out while no check can support it."""
    totals = [(name, sum(row["result"] == name for row in rows)) for name in RESULTS]
    return " · ".join(f"{total} {name.lower()}" for name, total in totals if total or name != "CHANGED")


def audit(cases, root, out, synthetic=False):
    check_batch(cases)
    if out.exists():
        raise BatchError("Choose a new output folder")
    rows, cards = [], []
    for case in cases:
        name = case["id"]
        try:
            result, images = compare(root/case["reference"], root/case["candidate"],
                                     root/case["mask"] if "mask" in case else None)
        except Exception as error:  # One unreadable pair must never hide the others.
            message = reason(error, case)
            outcome = "INCONCLUSIVE" if isinstance(error, NotComparable) else "ERROR"
            rows.append({"id": name, "result": outcome,
                         "reasons": ["different_size" if outcome == "INCONCLUSIVE" else "unreadable"],
                         "verdict": "ERROR", "error": message})
            cards.append(f"""<article><b class="{outcome}">{outcome}</b><h2>{escape(name)}</h2>
        <p><strong>Not checked.</strong> {escape(message)}. Fix the pair and run it again.</p></article>""")
            continue
        rows.append({"id": name, **result})
        figures = "".join(preview(im, title) for im, title in
                          zip(images, ["Original", "Edit", "Change map"]))
        outcome, reasons = result["result"], result["reasons"]
        action = {"NO CHANGE FOUND": "These checks found no product change. Include it in spot checks.",
                  "REVIEW": "Inspect the highlighted area against the original.",
                  "INCONCLUSIVE": "Possible one-pixel shift. Realign and rerun, or review by hand."}[outcome]
        if "large_difference" in reasons:
            action = "Large difference. The product may have changed, or only moved or been resized. Hold and compare by hand."
        cards.append(f"""<article><b class="{outcome.replace(' ', '-')}">{outcome}</b><h2>{escape(name)}</h2>
        <section>{figures}</section><strong>{result['changed_pct']:.2f}% changed</strong>
        &nbsp; · &nbsp; Mean ΔE76 {result['mean_delta_e']:.2f}
        &nbsp; · &nbsp; SSIM {result['masked_ssim']:.4f}<p>{action}</p></article>""")
    source = "Synthetic jewellery controls" if synthetic else "Local product comparisons"
    summary = count(rows)
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Product fidelity audit</title><style>{STYLE}</style>
    <header><small>GENMEDIABENCH / 0.10</small><h1>Product fidelity audit</h1>
    <p>{source} · {len(rows)} pairs</p><strong>{summary}</strong>
    <p>Not checked: {"; ".join(NOT_CHECKED)}.</p></header>
    {''.join(cards)}<footer>Orange indicates colour change. Pink marks lost opacity.
    Black excludes background. The white box marks the largest connected change.
    Changed pixels have ΔE76 ≥ 10 or lost opacity. SSIM near 1 indicates similar structure.
    These provisional rules assume aligned sRGB images. They cannot certify product accuracy.
    This report contains image previews.</footer></html>"""
    out.mkdir(parents=True, exist_ok=False)
    (out/"audit.html").write_text(html, encoding="utf8")
    (out/"audit.json").write_text(json.dumps({"schema": "fidelity/1", "synthetic": synthetic,
                                             "not_checked": NOT_CHECKED, "rows": rows}, indent=2)+"\n", encoding="utf8")
    print(summary)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--manifest", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path, help="New output folder")
    args = parser.parse_args()
    try:
        if args.demo:
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                audit(controls(root), root, args.output, synthetic=True)
            return 0  # The demo contains deliberate defects, so flags are expected.
        cases = json.loads(args.manifest.read_text(encoding="utf8"))
        return exit_code(audit(cases, args.manifest.resolve().parent, args.output))
    except (OSError, ValueError) as error:
        print(f"Batch not run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
