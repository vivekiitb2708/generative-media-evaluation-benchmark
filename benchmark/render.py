"""Draw parametric jewellery so every product change is known exactly.

These are illustrations, not photographs. A product is a plain dict, so a defect
is an edit to the description followed by a new render.
"""
import copy
import math
import zlib

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

SIZE, SCALE = 480, 2
FAMILIES = ("halo", "eternity", "solitaire", "pendant", "flower", "bracelet")
METALS = {"yellow gold": (222, 176, 92), "rose gold": (214, 152, 128),
          "white gold": (204, 206, 206), "silver": (188, 193, 200)}
STONES = {"emerald": (16, 122, 92), "sapphire": (28, 62, 150), "ruby": (168, 20, 52),
          "amethyst": (118, 62, 158), "citrine": (226, 158, 34), "diamond": (226, 234, 240)}
WORDS = ("AMOR", "GRACE", "NOVA", "ETERNA", "LUMEN", "ASTER")


def rng(*key):
    """A generator that depends only on its key, not on the order of calls."""
    return np.random.default_rng([zlib.crc32(str(part).encode()) for part in key])


def stone(x, y, r, colour, shape="round", turn=0.0):
    return dict(x=x, y=y, r=r, colour=colour, shape=shape, turn=turn)


def around(count, radius, start=0.0):
    return [(radius*math.cos(start+2*math.pi*i/count), radius*math.sin(start+2*math.pi*i/count),
             start+2*math.pi*i/count) for i in range(count)]


def product(number):
    """Build product 1 to 40. Coordinates run from -1 to 1 across the frame."""
    pick = rng("product", number)
    family = FAMILIES[(number-1) % len(FAMILIES)]
    names = list(STONES)
    main = names[pick.integers(len(names))]
    small = "diamond" if pick.random() < .6 else names[pick.integers(len(names))]
    p = dict(id=f"R{number:02d}", family=family, metal=list(METALS)[pick.integers(len(METALS))],
             tint=(1.0, 1.0, 1.0), bands=float(pick.uniform(5, 11)), phase=float(pick.uniform(0, 6)),
             plates=[], stones=[], prongs=[], text=None, blobs=[])
    word = WORDS[pick.integers(len(WORDS))]
    if family == "halo":
        n = int(pick.integers(12, 23))
        p["plates"] = [dict(kind="disc", x=0, y=0, r=.70)]
        p["stones"] = [stone(0, 0, .37, main, ("round", "square", "oval")[pick.integers(3)])]
        p["stones"] += [stone(x, y, min(.085, 1.55/n), small) for x, y, _ in around(n, .57)]
        p["prongs"] = [(x, y, .035) for x, y, _ in around(4, .37, math.pi/4)]
    elif family == "eternity":
        n = int(pick.integers(14, 25))
        p["plates"] = [dict(kind="ring", x=0, y=0, r=.72, hole=.46)]
        p["stones"] = [stone(x, y, min(.1, 1.7/n), main) for x, y, _ in around(n, .59)]
    elif family == "solitaire":
        p["plates"] = [dict(kind="ring", x=0, y=.18, r=.54, hole=.43),
                       dict(kind="box", x=0, y=-.38, w=.24, h=.16)]
        p["stones"] = [stone(0, -.52, .21, main, ("round", "square")[pick.integers(2)])]
        p["stones"] += [stone(s*x, y, .042, small) for x, y in ((.21, -.25), (.31, -.18), (.39, -.09)) for s in (-1, 1)]
        p["prongs"] = [(x, y-.52, .035) for x, y, _ in around(int(pick.choice([4, 6])), .21, math.pi/4)]
        p["text"] = dict(x=0, y=.665, size=.062, word=word)
    elif family == "pendant":
        p["plates"] = [dict(kind="ring", x=0, y=-.64, r=.11, hole=.055),
                       dict(kind="drop", x=0, y=.08, w=.44, h=.62)]
        p["stones"] = [stone(0, -.2, .15, main, ("oval", "round", "marquise")[pick.integers(3)])]
        p["stones"] += [stone(x, .42+.05*math.cos(x*9), .05, small) for x in (-.2, -.07, .07, .2)]
        p["prongs"] = [(x, y-.2, .028) for x, y, _ in around(4, .15, math.pi/4)]
        p["text"] = dict(x=0, y=.14, size=.12, word=word)
    elif family == "flower":
        k = int(pick.integers(5, 9))
        p["plates"] = [dict(kind="petal", x=0, y=0, r=.70, w=min(.2, 1.1/k), a=a) for _, _, a in around(k, 1, -math.pi/2)]
        p["plates"] += [dict(kind="disc", x=0, y=0, r=.26)]
        p["stones"] = [stone(0, 0, .18, main)]
        p["stones"] += [stone(x, y, .06, small) for x, y, _ in around(k, .47, -math.pi/2)]
        p["prongs"] = [(x, y, .026) for x, y, _ in around(5, .18, .3)]
    else:
        n = int(pick.integers(5, 8))
        step = 1.42/(n-1)
        for i in range(n):
            x = -.71+i*step
            p["plates"] += [dict(kind="disc", x=x, y=0, r=step*.47)]
            p["stones"] += [stone(x, 0, step*.28, main if i % 2 == 0 else small)]
        p["plates"] += [dict(kind="box", x=0, y=.33, w=.5, h=.13)]
        p["plates"] += [dict(kind="box", x=0, y=.2, w=.05, h=.2)]
        p["text"] = dict(x=0, y=.33, size=.13, word=word)
    return p


def _outline(shape, x, y, r, turn):
    if shape == "square":
        points = [(-.86, -.86), (.86, -.86), (.86, .86), (-.86, .86)]
        turn = 0
    elif shape == "marquise":
        points = [(math.cos(t)*1.12, math.sin(t)*.55*(1-.25*abs(math.cos(t)))) for t in np.linspace(0, 2*math.pi, 20, endpoint=False)]
    elif shape == "oval":
        points = [(math.cos(t)*.78, math.sin(t)*1.05) for t in np.linspace(0, 2*math.pi, 20, endpoint=False)]
        turn = 0
    else:
        points = [(math.cos(t), math.sin(t)) for t in np.linspace(0, 2*math.pi, 16, endpoint=False)]
    c, s = math.cos(turn), math.sin(turn)
    return [(x+r*(a*c-b*s), y+r*(a*s+b*c)) for a, b in points]


def render(p):
    """Return the product as a transparent RGBA cutout."""
    full = SIZE*SCALE

    def px(v):
        return (v+1)*full/2

    def box(x, y, rx, ry):
        return [px(x-rx), px(y-ry), px(x+rx), px(y+ry)]

    plate = Image.new("L", (full, full))
    for q in p["plates"]:
        layer = Image.new("L", plate.size)
        d = ImageDraw.Draw(layer)
        if q["kind"] in ("disc", "ring"):
            d.ellipse(box(q["x"], q["y"], q["r"], q["r"]), fill=255)
            if q["kind"] == "ring":
                d.ellipse(box(q["x"], q["y"], q["hole"], q["hole"]), fill=0)
        elif q["kind"] == "box":
            d.rounded_rectangle(box(q["x"], q["y"], q["w"], q["h"]/2), radius=full*.02, fill=255)
        elif q["kind"] == "drop":
            t = np.linspace(0, 2*math.pi, 90)
            d.polygon([(px(q["x"]+q["w"]*math.sin(a)*(.55+.45*(1-math.cos(a))/2)), px(q["y"]-q["h"]*math.cos(a))) for a in t], fill=255)
        else:
            c, s = math.cos(q["a"]), math.sin(q["a"])
            t = np.linspace(0, 2*math.pi, 60)
            along, across = q["r"]*(.5+.5*np.cos(t)), q["w"]*np.sin(t)
            d.polygon([(px(q["x"]+a*c-b*s), px(q["y"]+a*s+b*c)) for a, b in zip(along, across)], fill=255)
        # A ring keeps its opening even when another plate sits beside it.
        plate = ImageChops.lighter(plate, layer)
    for x, y, r in p["blobs"]:
        ImageDraw.Draw(plate).ellipse(box(x, y, r, r*.8), fill=255)
    base = np.array(METALS[p["metal"]], dtype=np.float32)*np.array(p["tint"], dtype=np.float32)
    yy, xx = np.mgrid[0:full, 0:full].astype(np.float32)/full
    shine = .84+.13*np.sin(p["bands"]*(xx+.6*yy)*2+p["phase"])+.09*np.sin(p["bands"]*(yy-xx)*5)**8
    metal = Image.fromarray(np.uint8(np.clip(base*shine[..., None], 0, 255)))
    dark = tuple(int(v*.45) for v in base)
    image = Image.new("RGB", (full, full), dark)
    image.paste(metal, mask=plate.filter(ImageFilter.MinFilter(5)))
    d = ImageDraw.Draw(image)
    alpha = plate
    solid = ImageDraw.Draw(alpha)
    for s in p["stones"]:
        colour = np.array(STONES[s["colour"]], dtype=float)
        clear = s["colour"] == "diamond"
        if clear:  # Clear stones pick up some of the metal behind them.
            colour = .82*colour+.18*base
        edge = [(px(a), px(b)) for a, b in _outline(s["shape"], s["x"], s["y"], s["r"], s["turn"])]
        solid.polygon(edge, fill=255)
        d.polygon(edge, fill=tuple(int(v*.5) for v in colour))
        inner = [(px(a), px(b)) for a, b in _outline(s["shape"], s["x"], s["y"], s["r"]*.93, s["turn"])]
        centre = (px(s["x"]), px(s["y"]))
        for i, point in enumerate(inner):
            shade = (.66, 1.0, .82, 1.16)[i % 4] if not clear else (.74, 1.0, .88, 1.06)[i % 4]
            d.polygon([centre, point, inner[(i+1) % len(inner)]], fill=tuple(int(min(255, v*shade)) for v in colour))
        table = [(px(a), px(b)) for a, b in _outline(s["shape"], s["x"], s["y"], s["r"]*.45, s["turn"])]
        d.polygon(table, fill=tuple(int(min(255, v*1.08+14)) for v in colour))
    for x, y, r in p["prongs"]:
        solid.ellipse(box(x, y, r, r), fill=255)
        d.ellipse(box(x, y, r, r), fill=dark)
        d.ellipse(box(x-r*.1, y-r*.1, r*.75, r*.75), fill=tuple(int(min(255, v*1.08)) for v in base))
    if p["text"]:
        t = p["text"]
        d.text((px(t["x"]), px(t["y"])), t["word"], anchor="mm", fill=dark,
               font=ImageFont.load_default(size=t["size"]*full/2*1.25))
    image.putalpha(alpha)
    return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def clone(p):
    return copy.deepcopy(p)
