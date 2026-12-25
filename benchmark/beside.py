"""Test scenes for things added beside the product, and for normal scenery that must not be flagged.

The product itself is never changed here. Products keep the splits set in dataset.py.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from benchmark.dataset import PRODUCTS, split_of
from benchmark.edits import warp, matrix
from benchmark.render import FAMILIES, SIZE, STONES, product, render, rng, stone

ADDED = ("loose_stone", "extra_jewellery", "prop", "text", "watermark")
SCENERY = ("soft_shadow", "hard_shadow", "reflection", "gradient", "table_edge", "marble", "wood", "fabric", "blurred_lights")
SCENES = ("plain", "gradient", "marble", "wood")    # Backgrounds behind an added object.


def noise(pick, cells, size=SIZE):
    """Smooth random field from -1 to 1."""
    small = Image.fromarray(np.float32(pick.uniform(-1, 1, (cells[1], cells[0]))))
    return np.asarray(small.resize((size, size), Image.Resampling.BICUBIC))


def background(kind, pick):
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]/SIZE
    tone = pick.uniform(150, 235)
    base = np.full((SIZE, SIZE, 3), tone)+pick.uniform(-10, 10, 3)
    if kind == "gradient":
        base = base+(pick.uniform(-55, 55)*yy+pick.uniform(-30, 30)*xx)[..., None]
    elif kind == "table_edge":
        line = pick.uniform(.55, .85)
        base = base-np.where(yy > line+pick.uniform(-.04, .04)*(xx-.5), pick.uniform(18, 60), 0)[..., None]
    elif kind == "marble":
        field = xx*pick.uniform(2, 4)+yy*pick.uniform(2, 4)+1.1*noise(pick, (5, 5))+.35*noise(pick, (14, 14))
        veins = np.abs(np.sin(field*math.pi))
        base = np.full_like(base, pick.uniform(222, 242))-(pick.uniform(25, 60)*np.exp(-veins/.09))[..., None]
    elif kind == "wood":
        rings = np.sin((yy*pick.uniform(14, 26)+.5*noise(pick, (3, 7)))*2*math.pi)
        grain = noise(pick, (6, 160))
        base = np.array([168, 122, 82])*pick.uniform(.85, 1.2)+(9*rings+8*grain)[..., None]*np.array([1, .85, .7])
    elif kind == "fabric":
        n = pick.uniform(60, 95)
        weave = np.sin(xx*n*2*math.pi)*np.sin(yy*n*2*math.pi)
        base = base+(9*weave+10*noise(pick, (4, 4)))[..., None]
    elif kind == "blurred_lights":
        im = Image.fromarray(np.uint8(np.clip(base*.5, 0, 255)))
        d = ImageDraw.Draw(im)
        for _ in range(int(pick.integers(8, 16))):
            x, y, r = pick.uniform(0, SIZE), pick.uniform(0, SIZE), pick.uniform(18, 45)
            d.ellipse((x-r, y-r, x+r, y+r), fill=tuple(int(v) for v in pick.uniform(130, 235, 3)))
        base = np.asarray(im.filter(ImageFilter.GaussianBlur(float(pick.uniform(9, 14)))), dtype=float)
    return Image.fromarray(np.uint8(np.clip(base+pick.normal(0, 1.5, (SIZE, SIZE, 1)), 0, 255)))


def shade(base, alpha, strength):
    """Darken evenly in all channels, as less light does."""
    return Image.fromarray(np.uint8(np.asarray(base)*(1-strength*np.asarray(alpha, dtype=float)[..., None]/255)))


def shifted(alpha, dx, dy):
    out = Image.new("L", alpha.size)
    out.paste(alpha, (int(dx), int(dy)))
    return out


def free_spot(alpha, w, h, pick):
    """A place for an object that does not touch the product."""
    solid = np.asarray(alpha.filter(ImageFilter.MaxFilter(13))) > 10
    total = np.pad(np.cumsum(np.cumsum(solid, 0), 1), ((1, 0), (1, 0)))
    ys, xs = np.mgrid[6:SIZE-h-6, 6:SIZE-w-6]
    inside = total[ys+h, xs+w]-total[ys, xs+w]-total[ys+h, xs]+total[ys, xs]
    y, x = np.nonzero(inside == 0)
    if not len(x):
        return None
    i = int(pick.integers(len(x)))
    return int(x[i])+6, int(y[i])+6


def thing(kind, number, pick):
    """Draw one added object as a tight RGBA image."""
    if kind == "loose_stone":
        r = float(pick.uniform(.05, .09))
        p = dict(product(1), stones=[stone(0, 0, r, str(pick.choice(list(STONES))))], plates=[], prongs=[], text=None, blobs=[])
        im = render(p)
    elif kind == "extra_jewellery":
        other = (number+int(pick.integers(1, 6))-1) % 6+1  # Another product, at a fraction of the size.
        im = render(product(other))
        im = im.resize((int(SIZE*pick.uniform(.18, .26)),)*2, Image.Resampling.LANCZOS)
    elif kind == "prop":
        im = Image.new("RGBA", (160, 160))
        d = ImageDraw.Draw(im)
        colour = tuple(int(v) for v in pick.uniform(60, 220, 3))
        shape = int(pick.integers(3))
        if shape == 0:      # A small box.
            d.rounded_rectangle((20, 40, 110, 110), 6, fill=colour)
            d.polygon([(20, 46), (40, 26), (126, 26), (110, 46)], fill=tuple(int(v*.8) for v in colour))
        elif shape == 1:    # A leaf.
            t = np.linspace(0, math.pi, 40)
            d.polygon([(80+60*math.cos(a), 80-24*math.sin(a)) for a in t]+[(80-60*math.cos(a), 80+24*math.sin(a)) for a in t], fill=(74, 118, 66))
            d.line((22, 80, 138, 80), fill=(48, 84, 44), width=3)
        else:               # A pebble.
            d.ellipse((30, 50, 120, 112), fill=colour)
            d.ellipse((48, 58, 84, 76), fill=tuple(int(min(255, v*1.2)) for v in colour))
        im = im.rotate(float(pick.uniform(-30, 30)), Image.Resampling.BICUBIC)
    else:
        words = ("NEW IN", "SALE 20%", "Studio Nine", "@goldhouse", "Limited", "SAMPLE")
        im = Image.new("RGBA", (400, 90))
        light = pick.random() < .5 and kind == "text"
        fill = (250, 250, 250, 255) if light else (45, 45, 50, 255)
        if kind == "watermark":
            fill = ((255, 255, 255) if pick.random() < .5 else (60, 60, 60))+(int(255*pick.uniform(.25, .45)),)
        ImageDraw.Draw(im).text((10, 10), str(pick.choice(words)), font=ImageFont.load_default(size=float(pick.uniform(22, 38))), fill=fill)
    return im.crop(im.getchannel("A").getbbox())


def pairs(split=None):
    rows = []
    for number in PRODUCTS:
        if split and split_of(number) != split:
            continue
        common = dict(product=f"R{number:02d}", number=number, family=FAMILIES[(number-1) % 6], split=split_of(number))
        for i, c in enumerate(ADDED):
            rows.append(dict(common, category=c, truth="changed", setting=SCENES[(i+number) % 4]))
        rows += [dict(common, category=c, truth="acceptable", setting="alone") for c in SCENERY]
    for row in rows:
        row["id"] = f"{row['product']}-{row['category']}"
    return rows


def build(row, folder):
    """Draw the original cutout and one delivered scene."""
    number, kind = row["number"], row["category"]
    pick = rng("beside", number, kind)
    before = render(product(number))
    m = matrix(*pick.uniform(-4, 4, 2), scale=.78)     # Leave room around the product.
    cut = warp(before, m)
    alpha = cut.getchannel("A")
    scene = row["setting"] if row["truth"] == "changed" else kind if kind in SCENERY[3:] else "gradient"
    base = background(scene, pick)
    if row["truth"] == "changed" or kind in ("soft_shadow", "marble", "wood", "fabric", "table_edge"):
        base = shade(base, shifted(alpha, 7, 11).filter(ImageFilter.GaussianBlur(8)), .4)
    if kind == "hard_shadow":
        reach = pick.uniform(14, 34)*pick.choice([-1, 1])
        base = shade(base, shifted(alpha, reach, pick.uniform(8, 20)).filter(ImageFilter.GaussianBlur(1.2)), pick.uniform(.25, .5))
    if kind == "reflection":
        box = cut.getbbox()
        flipped = cut.crop(box).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        fade = np.linspace(pick.uniform(.3, .5), 0, flipped.height)[:, None]
        a = np.asarray(flipped.getchannel("A"))*fade
        flipped.putalpha(Image.fromarray(np.uint8(a)))
        base.paste(flipped, (box[0], box[3]+2), flipped)
    where = None
    if row["truth"] == "changed":
        for _ in range(6):
            extra = thing(kind, number, pick)
            spot = free_spot(alpha, *extra.size, pick)
            if spot:
                break
            extra = extra.resize((max(8, int(extra.width*.8)), max(8, int(extra.height*.8))), Image.Resampling.LANCZOS)
        if not spot:
            raise AssertionError(f"No room for {row['id']}")
        if kind in ("loose_stone", "extra_jewellery", "prop"):
            base = shade(base, shifted_into(extra, spot).filter(ImageFilter.GaussianBlur(4)), .35)
        base.paste(extra, spot, extra)
        where = [*spot, spot[0]+extra.width, spot[1]+extra.height]
    base.paste(cut, mask=alpha)
    jpeg = pick.random() < .5
    original, edit = folder/f"{row['product']}.png", folder/(row["id"]+(".jpg" if jpeg else ".png"))
    before.save(original)
    base.save(edit, **(dict(quality=int(pick.integers(82, 96)), subsampling=2) if jpeg else {}))
    return dict(original=original, edit=edit, added_box=where)


def shifted_into(extra, spot):
    out = Image.new("L", (SIZE, SIZE))
    out.paste(extra.getchannel("A"), (spot[0]+3, spot[1]+5))
    return out
