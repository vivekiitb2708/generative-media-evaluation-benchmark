"""Methods under test. Each takes the original cutout and the edit and returns (answer, score)."""
import numpy as np
from PIL import Image

from fidelity import NotComparable, compare, lab, similarity
from tone import STRICT, ColourLimits


def current(original, edit, align=True, limits=ColourLimits()):
    """The released checker, with its own limits."""
    try:
        result = compare(original, edit, align=align, limits=limits)[0]
    except NotComparable:
        return "none", None
    return {"NO CHANGE FOUND": "clear", "INCONCLUSIVE": "none"}.get(result["result"], "flag"), None


def strict(original, edit):
    """Strict colour mode. Here the lighting, exposure and colour correction pairs should be flagged."""
    return current(original, edit, limits=STRICT)


def unaligned(original, edit):
    """The same limits on positions as delivered. This is what the browser still does."""
    return current(original, edit, align=False)


def _pixels(original, edit):
    """The simplest possible preparation: stretch the edit to the original's size."""
    with Image.open(original) as a, Image.open(edit) as b:
        mask = np.asarray(a.getchannel("A")) >= 128
        a, b = (np.asarray(im.convert("RGB").resize(a.size), dtype=float)/255 for im in (a, b))
    return a, b, mask


def ssim(original, edit):
    a, b, mask = _pixels(original, edit)
    return None, 1-similarity(a, b, mask)


def colour(original, edit):
    a, b, mask = _pixels(original, edit)
    return None, float(np.linalg.norm(lab(a)-lab(b), axis=2)[mask].mean())


def always_flag(original, edit):
    """What a studio does without a tool: look at everything."""
    return "flag", None


METHODS = dict(current=current, strict=strict, unaligned=unaligned, ssim=ssim, colour=colour, always_flag=always_flag)
TUNED = ("ssim", "colour")


def best_limit(rows):
    """Limit that best separates development pairs: most caught minus most false alarms."""
    judged = [r for r in rows if r["truth"] != "unjudgeable"]
    changed = np.array([r["score"] for r in judged if r["truth"] == "changed"])
    fine = np.array([r["score"] for r in judged if r["truth"] == "acceptable"])
    values = np.unique(np.concatenate([changed, fine]))
    return float(max(values, key=lambda v: (changed >= v).mean()-(fine >= v).mean()))
