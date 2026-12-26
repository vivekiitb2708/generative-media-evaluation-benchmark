"""Audit aligned product edits in sRGB. All processing is local."""
import argparse
import base64
from dataclasses import asdict
from html import escape
import io
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageOps, JpegImagePlugin, UnidentifiedImageError
from scipy.ndimage import binary_erosion, find_objects, gaussian_filter, label, uniform_filter

from alignment import CannotAlign as NotComparable, align as locate, carry, open_outline
from surroundings import examine
from tone import STRICT, ColourLimits, colour_shift


# CHANGED is reserved until a check can tell a product change from lighting or export.
RESULTS = ("NO CHANGE FOUND", "REVIEW", "CHANGED", "INCONCLUSIVE", "ERROR")
SOFTEN = .8
LARGEST = 50_000_000  # Pixels per file.
WORK_SIDE = 2000       # Larger images are compared at this size.
NOT_CHECKED = ["colour changes that fall within the colour limits",
               "faint marks beside the product, or anything added to a busy background",
               "small marks and details below the change limits",
               "the outermost pixels of the product outline"]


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


def load(path, limit=LARGEST):
    """Read a single still as sRGB, upright, with its colour profile applied."""
    with Image.open(path) as im:
        if im.width * im.height > limit or getattr(im, 'n_frames', 1) != 1:
            raise ValueError(f"Use a single still up to {limit//1_000_000} MP")
        profile = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)
        if profile:
            try:
                alpha = im.convert("RGBA").getchannel("A") if im.has_transparency_data else None
                im = ImageCms.profileToProfile(im if im.mode in ("RGB", "CMYK", "L") else im.convert("RGB"),
                                               ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                               ImageCms.createProfile("sRGB"), outputMode="RGB")
            except (ImageCms.PyCMSError, OSError, TypeError) as error:
                raise ValueError("The colour profile in a file could not be read") from error
            im = im.convert("RGBA")
            if alpha:
                im.putalpha(alpha)
        elif im.mode == "CMYK":
            raise ValueError("A CMYK file needs an embedded colour profile")
        return im.convert("RGBA")


def export_settings(path):
    """JPEG settings of the delivered file, or None for other formats."""
    with Image.open(path) as im:
        tables, sampling = getattr(im, "quantization", None), None
        if im.format == "JPEG" and im.mode == "RGB":
            sampling = JpegImagePlugin.get_sampling(im)
        return dict(qtables=tables, subsampling=sampling) if tables and sampling in (0, 1, 2) else None


def same_export(image, settings):
    """Save and reopen an image as the edit was saved, so compression affects both alike."""
    data = io.BytesIO()
    image.save(data, "JPEG", **settings)
    return Image.open(data).convert("RGB")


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


def look_beside(rgb, placed, original, m, opaque):
    """Find things beside the product. What the original already shows at the same place is not an addition."""
    boxes, busy = examine(rgb, placed, lab)
    if opaque and boxes:
        size = rgb.shape[1::-1]
        before = np.clip(carry(original, m, size, 1), 0, 255)
        same = np.linalg.norm(lab(gaussian_filter(before, (1.5, 1.5, 0))/255.)
                              - lab(gaussian_filter(np.float32(rgb), (1.5, 1.5, 0))/255.), axis=2) < 10
        boxes = [b for b in boxes if same[b[1]:b[3], b[0]:b[2]].mean() < .8]
    return boxes, busy


def prepare(ref, edit, region, settings):
    """Find the product in the edit and redraw the original there, exported in the same way."""
    a, e = np.asarray(ref), np.asarray(edit)
    alpha = np.asarray(region, dtype=np.float32)/255
    solid = np.uint8(a[..., :3]*np.float32(a[..., 3:]/255)+128*(1-np.float32(a[..., 3:]/255))+.5)
    found = locate(solid, alpha >= .5, e[..., :3].copy())
    position, m, full = found.summary(), found.matrix, edit.size
    scale = position["scale"]
    y, x = np.nonzero(alpha >= .5)
    x, y, w = m @ np.stack([x, y, np.ones_like(x)]).astype(float)
    if np.mean((x/w > -1) & (x/w < full[0]) & (y/w > -1) & (y/w < full[1])) < .98:
        raise NotComparable("cut_off", "Part of the product is outside the edited image")
    moved = not np.array_equal(m, np.eye(3))
    drawn = np.uint8(np.clip(carry(solid, m, full, scale), 0, 255)+.5) if moved else solid
    placed = np.clip(carry(alpha, m, full, scale), 0, 1) if moved else alpha
    if settings:  # Set the original into the edit's own scene first, because JPEG blends neighbours.
        scene = np.uint8(drawn*placed[..., None]+e[..., :3]*(1-placed[..., None])+.5)
        drawn = np.asarray(same_export(Image.fromarray(scene), settings))
    # Compare at the smaller of the two sizes, and never above WORK_SIDE. Enlarging would invent detail.
    factor = min(1/scale if scale > 1.03 else 1, WORK_SIDE/max(full), 1)
    size = tuple(max(1, round(v*factor)) for v in full)
    drawn = Image.fromarray(drawn)
    if size != full:
        edit, drawn = (im.resize(size, Image.Resampling.LANCZOS) for im in (edit, drawn))
        placed = np.asarray(Image.fromarray(placed).resize(size, Image.Resampling.BILINEAR))
    # Edge pixels mix product and background, so the outermost pixels cannot be judged.
    mask = binary_erosion(placed > .98, np.ones((3, 3)))
    if not mask.any():
        raise NotComparable("too_thin", "The product is too thin or small to check in this image")
    e, drawn = np.asarray(edit), np.asarray(drawn)
    burnt = (e[..., :3].min(axis=2) >= 250) & (drawn.min(axis=2) < 235) & mask
    if burnt.sum() > .1*mask.sum():
        raise NotComparable("overexposed", "Part of the product is too bright to see")
    opaque = bool(a[..., 3].min() >= 250)
    beside, busy = look_beside(e[..., :3].copy(), placed, solid,
                               np.diag([size[0]/full[0], size[1]/full[1], 1]) @ m, opaque)
    # Keep the product and a margin. The rest of a large photograph only costs memory.
    y, x = np.nonzero(placed > .02)
    corner = max(0, x.min()-12), max(0, y.min()-12)
    crop = (*corner, min(size[0], x.max()+13), min(size[1], y.max()+13))
    cut = np.s_[crop[1]:crop[3], crop[0]:crop[2]]
    return dict(drawn=np.float32(drawn[cut])/255, edit=edit.crop(crop), mask=mask[cut], placed=placed[cut],
                moved=moved, exported=bool(settings), position=position, zoom=np.divide(full, size), corner=corner,
                opaque=opaque, beside=beside, busy=busy)


def compare(reference, candidate, mask_path=None, align=True, limits=ColourLimits()):
    """Compare one pair. With align=False, sizes and positions must already match, as in the browser."""
    limit = LARGEST if align else 2_000_000
    ref, edit = load(reference, limit), load(candidate, limit)
    region = load(mask_path, limit).convert("L") if mask_path else ref.getchannel("A")
    if region.size != ref.size:
        raise ValueError("The mask and original have different dimensions")
    if ref.size != edit.size and not align:
        raise NotComparable("different_size", "The original and edit have different dimensions")
    mask = np.asarray(region) >= 128
    if not mask.any() or (mask.all() and not mask_path):
        raise ValueError("Provide a white-on-black mask or transparent reference cutout")
    if np.any(np.asarray(ref)[..., 3][mask] < 128):
        raise ValueError("Mask covers transparent reference pixels")
    p, moved = {}, False
    if align:
        p = prepare(ref, edit, region, export_settings(candidate))
        a, edit, mask, moved = p["drawn"], p["edit"], p["mask"], p["moved"]
    else:
        a = np.asarray(ref.convert("RGB"), dtype=float)/255
    b = np.asarray(edit.convert("RGB"), dtype=float)/255
    missing = (np.asarray(edit)[..., 3] < 128) & mask
    if moved or p.get("exported"):  # Soften both, so redrawing and compression noise are not read as change.
        a, b = (gaussian_filter(v, (SOFTEN, SOFTEN, 0)) for v in (a, b))
    shift = colour_shift(a, b, mask & ~missing, lab, limits) if align else None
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
    smallest = max(6, 1.5e-4*area) if align else 16
    if fraction >= .15 or score < .75:
        verdict = "FAIL"
    elif fraction >= .005 or score < .97 or missing.any() or (count and sizes.max() >= smallest):
        verdict = "REVIEW"
    else:
        verdict = "PASS"
    gap, measured = None, verdict != "PASS"
    if align:
        gap, _, gap_box = open_outline(lab(np.asarray(edit.convert("RGB"), dtype=float)/255), p["placed"], lab(a) if p["opaque"] else None)
        if gap < max(6, .025*np.sqrt(area)):
            gap_box = None
        elif verdict == "PASS":
            verdict, box = "REVIEW", gap_box
        shifted = shift is not None and shift["difference"] >= limits.borderline
        colour_reason = "colour_shift" if shifted and shift["difference"] >= limits.noticeable else "colour_borderline"
        if shifted and verdict == "PASS":
            verdict = "REVIEW"
        if p["beside"] and verdict == "PASS":
            verdict = "REVIEW"
    raw_verdict = verdict
    offset = alignment(ref, edit) if verdict != "PASS" and not align else None
    if offset:
        verdict = "REVIEW"
    result, reasons = interpret(raw_verdict, offset, missing.any())
    if align and raw_verdict != "PASS":
        reasons = (reasons if measured else [])+["outline_unclear"]*bool(gap_box)+[colour_reason]*shifted+["object_beside"]*bool(p["beside"])
    shown = box
    if box and align:  # Report the place in the delivered file, even if it was compared at a smaller size.
        box = [round(float(v)) for v in np.multiply(np.add(box, [*p["corner"]]*2), [*p["zoom"]]*2)]
    metrics = dict(result=result, reasons=reasons, raw_verdict=raw_verdict, shift_xy=offset, verdict=verdict, mean_delta_e=round(float(delta[mask].mean()), 4),
                   masked_ssim=round(score, 6), changed_pct=round(float(fraction)*100, 4),
                   lost_alpha_pixels=int(missing.sum()), largest_change_xyxy=box, position=p.get("position"),
                   outline_gap_px=gap, colour_shift=shift,
                   beside=[[round(float(v)) for v in np.multiply(b, [*p["zoom"]]*2)] for b in p["beside"]] if align else None,
                   busy_background=p.get("busy"))
    heat = np.zeros_like(a)
    heat[mask] = [.15, .24, .3]
    strength = np.clip(delta/40, 0, 1)
    heat[mask] += strength[mask, None] * [.85, .25, -.18]
    heat[missing] = [1, 0, .55]
    overlay = Image.fromarray(np.uint8(heat*255))
    if shown:
        ImageDraw.Draw(overlay).rectangle([*shown[:2], shown[2]-1, shown[3]-1], outline="white")
    if align:  # Put the change map back in its place in the delivered image.
        edit = load(candidate)
        width, height = (max(1, round(v/z)) for v, z in zip(edit.size, p["zoom"]))
        whole = Image.new("RGB", (width, height))
        whole.paste(overlay, p["corner"])
        for found in p["beside"]:
            ImageDraw.Draw(whole).rectangle(found, outline="#ff9a3c", width=max(1, width//240))
        overlay = whole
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
i{display:inline-block;width:22px;height:22px;border-radius:5px;border:1px solid #ccd5d3;vertical-align:middle;margin-right:4px}
h2{overflow-wrap:anywhere;font-size:21px}footer{font-size:14px}
@media print{body{background:white}header{background:white;color:black}small{color:black}}
"""


def preview(im, title):
    im.thumbnail((640, 640))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode()
    return f'<figure><img alt="{title}" src="data:image/png;base64,{encoded}">{title}</figure>'


def pictures(root, case):
    """Show the pair for a manual decision when there is no measurement to draw."""
    return "<section>"+"".join(preview(load(root/case[key]), title) for key, title in
                               (("reference", "Original"), ("candidate", "Edit")))+"</section>"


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


def audit(cases, root, out, synthetic=False, limits=ColourLimits()):
    check_batch(cases)
    if out.exists():
        raise BatchError("Choose a new output folder")
    rows, cards = [], []
    for case in cases:
        name = case["id"]
        try:
            result, images = compare(root/case["reference"], root/case["candidate"],
                                     root/case["mask"] if "mask" in case else None, limits=limits)
        except Exception as error:  # One unreadable pair must never hide the others.
            message = reason(error, case)
            outcome = "INCONCLUSIVE" if isinstance(error, NotComparable) else "ERROR"
            rows.append({"id": name, "result": outcome,
                         "reasons": [error.reason if outcome == "INCONCLUSIVE" else "unreadable"],
                         "verdict": "ERROR", "error": message})
            cards.append(f"""<article><b class="{outcome}">{outcome}</b><h2>{escape(name)}</h2>
        {pictures(root, case) if outcome == "INCONCLUSIVE" else ""}
        <p><strong>{"No answer" if outcome == "INCONCLUSIVE" else "Not checked"}.</strong> {escape(message)}.
        {"Compare this pair by hand." if outcome == "INCONCLUSIVE" else "Fix the pair and run it again."}</p></article>""")
            continue
        rows.append({"id": name, **result})
        figures = "".join(preview(im, title) for im, title in
                          zip(images, ["Original", "Edit", "Change map"]))
        outcome, reasons = result["result"], result["reasons"]
        action = {"NO CHANGE FOUND": "These checks found no product change. Include it in spot checks.",
                  "REVIEW": "Inspect the highlighted area against the original.",
                  "INCONCLUSIVE": "Review by hand."}[outcome]
        if "colour_shift" in reasons:
            c = result["colour_shift"]
            swatches = "".join(f'<i style="background:{c[k]}"></i>' for k in ("before", "after"))
            action = (f"{swatches} The typical colour of one area ({c['share_of_product']:.0%} of the product) shifted from "
                      f"{c['before']} to {c['after']}. The colour limits do not explain it. Check the metal and stones.")
        elif "colour_borderline" in reasons:
            c = result["colour_shift"]
            action = (f"Borderline colour: one area went from {c['before']} to {c['after']}, close to what the colour "
                      "limits allow. A person should decide.")
        elif "outline_unclear" in reasons:
            action = ("Part of the product outline has no visible edge. Something may have been added or reshaped, "
                      "or the background may match the product.")
        elif "large_difference" in reasons:
            action = "Large difference. The product, its lighting or its colour may have changed. Hold and compare by hand."
        if "object_beside" in reasons:
            n = len(result["beside"])
            extra = f"{n} area{'s' if n > 1 else ''} beside the product may have been added. See the orange box{'es' if n > 1 else ''} in the change map."
            action = extra if reasons == ["object_beside"] else f"{action}<br>{extra}"
        elif result["busy_background"]:
            action += " The background is busy, so look beside the product by eye."
        cards.append(f"""<article><b class="{outcome.replace(' ', '-')}">{outcome}</b><h2>{escape(name)}</h2>
        <section>{figures}</section><strong>{result['changed_pct']:.2f}% changed</strong>
        &nbsp; · &nbsp; Mean ΔE76 {result['mean_delta_e']:.2f}
        &nbsp; · &nbsp; SSIM {result['masked_ssim']:.4f}<p>{action}</p></article>""")
    source = "Synthetic jewellery controls" if synthetic else "Local product comparisons"
    summary = count(rows)
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Product fidelity audit</title><style>{STYLE}</style>
    <header><small>GENMEDIABENCH / 0.14</small><h1>Product fidelity audit</h1>
    <p>{source} · {len(rows)} pairs</p><strong>{summary}</strong>
    <p>{limits.words()}</p><p>Not checked: {"; ".join(NOT_CHECKED)}.</p></header>
    {''.join(cards)}<footer>Orange indicates colour change. Pink marks lost opacity.
    Black excludes background. The white box marks the largest connected change.
    Changed pixels have ΔE76 ≥ 10 or lost opacity. SSIM near 1 indicates similar structure.
    The original is lined up with each edit first. These provisional rules assume sRGB images. They cannot certify product accuracy.
    This report contains image previews.</footer></html>"""
    out.mkdir(parents=True, exist_ok=False)
    (out/"audit.html").write_text(html, encoding="utf8")
    (out/"audit.json").write_text(json.dumps({"schema": "fidelity/1", "synthetic": synthetic,
                                             "colour_limits": asdict(limits), "not_checked": NOT_CHECKED, "rows": rows}, indent=2)+"\n", encoding="utf8")
    print(summary)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--manifest", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path, help="New output folder")
    colour = parser.add_argument_group("colour limits", "Only tighter limits than the defaults are accepted")
    colour.add_argument("--strict-colour", action="store_true", help="Permit no exposure, white-balance or lighting change")
    colour.add_argument("--allow-exposure", type=float, metavar="PERCENT", help="0 to 8. Default 8")
    colour.add_argument("--allow-white-balance", type=float, metavar="PERCENT", help="0 to 3. Default 3")
    args = parser.parse_args()
    chosen = {name: value/100 for name, value in (("exposure", args.allow_exposure), ("white_balance", args.allow_white_balance))
              if value is not None}
    if args.strict_colour and chosen:
        parser.error("Use --strict-colour or separate limits, not both")
    try:
        limits = STRICT if args.strict_colour else ColourLimits(**chosen)
        if args.demo:
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                audit(controls(root), root, args.output, synthetic=True, limits=limits)
            return 0  # The demo contains deliberate defects, so flags are expected.
        cases = json.loads(args.manifest.read_text(encoding="utf8"))
        return exit_code(audit(cases, args.manifest.resolve().parent, args.output, limits=limits))
    except (OSError, ValueError) as error:
        print(f"Batch not run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
