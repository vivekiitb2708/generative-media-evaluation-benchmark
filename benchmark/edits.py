"""Edits with known truth: harmless, a real product change, or impossible to judge."""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from benchmark.render import METALS, SIZE, STONES, WORDS, stone

BACKGROUND = "#e3ddd2"
IDENTITY = np.eye(3)


# --- Product changes: edit the description. Return None when a product lacks the part. ---

def _main(p):
    return max(range(len(p["stones"])), key=lambda i: p["stones"][i]["r"])


def _side(p, pick):
    """A small stone, or any stone when all are the same size."""
    biggest = max(s["r"] for s in p["stones"])
    small = [i for i, s in enumerate(p["stones"]) if s["r"] < .7*biggest]
    return int(pick.choice(small or list(range(len(p["stones"])))))


def missing_stone(p, pick):
    del p["stones"][_side(p, pick)]
    return p


def extra_stone(p, pick):
    if p["family"] in ("eternity", "bracelet"):
        return None  # No free metal: a new stone would sit on an existing one.
    s = p["stones"][_side(p, pick)]
    x, y = dict(halo=(0, -.455), solitaire=(0, -.33), pendant=(0, .3), flower=(0, -.27)).get(p["family"])
    p["stones"].append(stone(x, y, max(.04, s["r"]*.75), s["colour"]))
    return p


def stone_shape(p, pick):
    s = p["stones"][_main(p)]
    s["shape"] = "square" if s["shape"] != "square" else "round"
    return p


def stone_size(p, pick):
    p["stones"][_main(p)]["r"] *= .78
    return p


def stone_colour(p, pick):
    s = p["stones"][_side(p, pick)]
    s["colour"] = str(pick.choice([c for c in STONES if c != s["colour"]]))
    return p


def metal_changed(p, pick):
    warm = p["metal"] in ("yellow gold", "rose gold")
    p["metal"] = str(pick.choice([m for m in METALS if (m in ("yellow gold", "rose gold")) != warm]))
    return p


def metal_tint(p, pick):
    p["tint"] = (1.0, .95, .90)
    return p


def engraving(p, pick):
    if not p["text"]:
        return None
    p["text"]["word"] = str(pick.choice([w for w in WORDS if w != p["text"]["word"]]))
    return p


def missing_prong(p, pick):
    if not p["prongs"]:
        return None
    del p["prongs"][int(pick.integers(len(p["prongs"])))]
    return p


def geometry(p, pick):
    q = p["plates"][0]
    if q["kind"] == "ring" and q["r"] > .3:
        q["hole"] *= .88
    elif p["family"] == "pendant":
        p["plates"][1]["w"] *= 1.18
    elif q["kind"] == "petal":
        for petal in p["plates"][:-1]:
            petal["w"] *= 1.22
    elif p["family"] == "bracelet":
        p["plates"][-2]["h"] *= 1.45
    else:
        q["r"] *= 1.07
    return p


def missing_component(p, pick):
    if p["family"] == "pendant":
        del p["plates"][0]
    elif p["family"] == "flower":
        i = int(pick.integers(len(p["plates"])-1))
        del p["plates"][i], p["stones"][i+1]
    elif p["family"] == "bracelet":
        i = int(pick.integers(len(p["stones"])))
        del p["plates"][i], p["stones"][i]
    else:
        return None
    return p


def duplicated_component(p, pick):
    if p["family"] == "pendant":
        p["plates"].append(dict(kind="ring", x=0, y=-.82, r=.11, hole=.055))
    elif p["family"] == "bracelet":
        p["plates"].append(dict(kind="box", x=0, y=.52, w=.5, h=.13))
    elif p["family"] == "solitaire":
        p["plates"].append(dict(kind="ring", x=0, y=.18, r=.40, hole=.33))
    else:
        return None
    return p


def invented_structure(p, pick):
    a = float(pick.uniform(0, 2*math.pi))
    edge = {"bracelet": (.3, -.2), "pendant": (.42, .2), "solitaire": (.52, .3)}.get(
        p["family"], (.72*math.cos(a), .72*math.sin(a)))
    p["blobs"] += [(edge[0], edge[1], .085), (edge[0]*1.12, edge[1]*1.12, .05)]
    return p


def near_identical_variant(p, pick):
    """The sister product with one stone fewer, evenly spaced again."""
    if p["family"] not in ("halo", "eternity"):
        return None
    ring = p["stones"][1:] if p["family"] == "halo" else p["stones"]
    radius = math.hypot(ring[0]["x"], ring[0]["y"])
    n = len(ring)-1
    p["stones"] = p["stones"][:1]*(p["family"] == "halo") + [
        dict(ring[0], x=radius*math.cos(2*math.pi*i/n), y=radius*math.sin(2*math.pi*i/n)) for i in range(n)]
    return p


CHANGES = {f.__name__: f for f in (
    missing_stone, extra_stone, stone_shape, stone_size, stone_colour, metal_changed, metal_tint,
    engraving, missing_prong, geometry, missing_component, duplicated_component, invented_structure,
    near_identical_variant)}


# --- Presentation: how a product, changed or not, is placed in the delivered image. ---

def matrix(dx=0, dy=0, angle=0, scale=1, squash=1, tilt=(0, 0)):
    """Original pixel to edited pixel, about the image centre."""
    a, c = math.radians(angle), SIZE/2
    move = np.array([[1, 0, c+dx], [0, 1, c+dy], [0, 0, 1.0]])
    turn = np.array([[math.cos(a)*scale*squash, -math.sin(a)*scale, 0],
                     [math.sin(a)*scale*squash, math.cos(a)*scale, 0], [tilt[0], tilt[1], 1.0]])
    return move @ turn @ np.array([[1, 0, -c], [0, 1, -c], [0, 0, 1.0]])


def warp(image, m):
    if np.allclose(m, IDENTITY):
        return image
    back = np.linalg.inv(m)
    back /= back[2, 2]
    # Premultiply so a transparent edge does not darken the product outline.
    rgba = np.asarray(image, dtype=np.float32)
    alpha = rgba[..., 3:]/255
    bands = [Image.fromarray(band).transform(image.size, Image.Transform.PERSPECTIVE, back.ravel()[:8].tolist(),
                                             Image.Resampling.BICUBIC)
             for band in np.moveaxis(np.concatenate([rgba[..., :3]*alpha, rgba[..., 3:]], axis=2), 2, 0)]
    out = np.stack([np.asarray(b) for b in bands], axis=2)
    out[..., :3] /= np.maximum(out[..., 3:]/255, 1e-3)
    return Image.fromarray(np.uint8(np.clip(out+.5, 0, 255)))


def backdrop(kind, pick):
    if kind == "plain":
        return Image.new("RGB", (SIZE, SIZE), BACKGROUND)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]/SIZE
    # Muted studio tones, with enough texture to differ from the original.
    a, b = pick.uniform(70, 230, (2, 1))+pick.uniform(-18, 18, (2, 3))
    t = (.5+.5*np.sin(xx*pick.uniform(2, 14)+yy*pick.uniform(2, 14)))[..., None]
    noise = pick.normal(0, 5, (SIZE, SIZE, 1))
    return Image.fromarray(np.uint8(np.clip(a*t+b*(1-t)+noise, 0, 255)))


def place(cutout, m=IDENTITY, scene="plain", shadow=False, pick=None):
    """Composite the cutout and return it with its true mask."""
    cutout = warp(cutout, m)
    base = backdrop(scene, pick)
    if shadow:
        soft = Image.new("L", base.size)
        soft.paste(cutout.getchannel("A"), (10, 14))
        base.paste("#3b362f", mask=soft.filter(ImageFilter.GaussianBlur(9)).point(lambda v: v*.45))
    base.paste(cutout, mask=cutout.getchannel("A"))
    return base


def gain(image, factor):
    return Image.fromarray(np.uint8(np.clip(np.asarray(image)*np.asarray(factor)+.5, 0, 255)))


def light(strength, pick):
    a = pick.uniform(0, 2*math.pi)
    yy, xx = np.mgrid[-1:1:SIZE*1j, -1:1:SIZE*1j]
    return (1+strength*(xx*math.cos(a)+yy*math.sin(a))/1.41)[..., None]


def harmless(category, cutout, pick):
    """Return image, save options, true matrix and the written permission for the pair."""
    m, save, allowed = IDENTITY, {}, "Background may change. The product must not."
    if category == "background":
        image = place(cutout, scene="new", pick=pick)
    elif category == "shadow":
        image = place(cutout, shadow=True, pick=pick)
    elif category == "lighting":
        image, allowed = gain(place(cutout), light(.12, pick)), "Gentle lighting changes across the image are allowed."
    elif category == "exposure":
        image, allowed = gain(place(cutout), pick.choice([.93, 1.07])), "Exposure may change by up to 8%."
    elif category == "colour_correction":
        c = pick.uniform(.97, 1.03, 3)
        image, allowed = gain(place(cutout), c), "White balance of the whole image may change by up to 3% per channel."
    elif category == "compression":
        image, save = place(cutout), dict(quality=int(pick.integers(80, 96)), subsampling=2)
    elif category == "resize":
        m = np.diag([.8, .8, 1.0])
        image = place(cutout).resize((int(SIZE*.8),)*2, Image.Resampling.LANCZOS)
    elif category == "crop":
        cut = int(pick.integers(12, 25))
        m = np.array([[1, 0, -cut], [0, 1, -cut], [0, 0, 1.0]])
        image = place(cutout).crop((cut, cut, SIZE-cut, SIZE-cut))
    elif category == "movement":
        m = matrix(*pick.uniform(-5, 5, 2))
        image = place(cutout, m, "new", pick=pick)
    elif category == "rotation":
        m = matrix(angle=float(pick.uniform(1, 4)*pick.choice([-1, 1])))
        image = place(cutout, m)
    elif category == "perspective":
        m = matrix(tilt=pick.uniform(4e-5, 9e-5, 2)*pick.choice([-1, 1], 2))
        image = place(cutout, m)
    elif category == "combined":
        m = matrix(*pick.uniform(-3, 3, 2), scale=float(pick.uniform(.98, 1.02)))
        image = place(cutout, m, "new", True, pick)
        save = dict(quality=int(pick.integers(85, 96)), subsampling=2)
    else:
        raise ValueError(category)
    return image, save, m, allowed


HARMLESS = ("background", "shadow", "lighting", "exposure", "colour_correction", "compression",
            "resize", "crop", "movement", "rotation", "perspective", "combined")


def unjudgeable(category, cutout, pick):
    """The product is intact, but the image does not show enough to say so."""
    m, allowed = IDENTITY, "Not enough of the product is visible or comparable. The right answer is no answer."
    if category == "occlusion":
        image = place(cutout)
        left = int(pick.choice([90, 240]))
        ImageDraw.Draw(image).rounded_rectangle((left, 40, left+150, 440), radius=30, fill="#6d7f67")
    elif category == "extreme_lighting":
        image = gain(place(cutout), 1.4+2.2*np.clip(light(1, pick)-1, 0, 1))
    elif category == "camera_angle":
        m = matrix(angle=float(pick.uniform(-6, 6)), squash=float(pick.uniform(.45, .6)))
        image = place(cutout, m)
    else:
        raise ValueError(category)
    return image, {}, m, allowed


UNJUDGEABLE = ("occlusion", "extreme_lighting", "camera_angle")


def visible(before, after):
    """How strongly a product change shows, measured on clean renders before any other edit."""
    from fidelity import lab
    a, b = (np.asarray(place(im), dtype=float)/255 for im in (before, after))
    delta = np.linalg.norm(lab(a)-lab(b), axis=2)
    moved = delta[delta > 1]
    return dict(strong_pixels=int((delta >= 10).sum()), typical=float(np.median(moved)) if moved.size else 0.0)
