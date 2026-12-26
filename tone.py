"""Compare the typical colour of each area, allowing only the small corrections an editor may make."""
from dataclasses import dataclass
from itertools import product

import cv2
import numpy as np

AREAS = 5               # Colour areas to look for, such as metal, main stone and small stones.
SMALLEST = .04          # Ignore areas below this share of the product.


@dataclass(frozen=True)
class ColourLimits:
    """What an editor may change. The defaults are the loosest allowed; a client can only tighten them."""
    exposure: float = .08          # Brightness of the whole image.
    white_balance: float = .03     # Each colour channel, on top of exposure.
    light_slope: float = .16       # Brightness from the product centre to its edge.
    borderline: float = 1.0        # CIEDE2000 left after permitted corrections: a person should decide.
    noticeable: float = 1.3        # From here it is reported as a shift.

    def __post_init__(self):
        if not (0 <= self.exposure <= .08 and 0 <= self.white_balance <= .03):
            raise ValueError("Colour limits can only be tighter than 8% exposure and 3% white balance")

    def words(self):
        if self.exposure == self.white_balance == self.light_slope == 0:
            return "Strict colour: no exposure, white-balance or lighting change is permitted."
        light = "gentle lighting changes" if self.light_slope else "no lighting change"
        return f"Colour limits: {self.exposure:.1%} exposure and {self.white_balance:.1%} white balance per channel, with {light}.".replace(".0%", "%")


# Saving, resizing and moving alone shifted colours by up to 0.68 on the drawings, so strict mode starts above that.
STRICT = ColourLimits(0, 0, 0, borderline=.7, noticeable=1.0)


def ciede2000(a, b):
    """Standard colour difference (Sharma, Wu and Dalal, 2005) between arrays of Lab colours."""
    (l1, a1, b1), (l2, a2, b2) = np.moveaxis(np.asarray(a, float), -1, 0), np.moveaxis(np.asarray(b, float), -1, 0)
    c = (np.hypot(a1, b1)+np.hypot(a2, b2))/2
    g = .5*(1-np.sqrt(c**7/(c**7+25.0**7)))
    a1, a2 = a1*(1+g), a2*(1+g)
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    grey = c1*c2 == 0
    dh = np.where(grey, 0, (h2-h1+180) % 360-180)
    big = 2*np.sqrt(c1*c2)*np.sin(np.radians(dh/2))
    l, c = (l1+l2)/2, (c1+c2)/2
    h = np.where(grey, h1+h2, np.where(np.abs(h1-h2) <= 180, (h1+h2)/2, np.where(h1+h2 < 360, (h1+h2+360)/2, (h1+h2-360)/2)))
    t = (1-.17*np.cos(np.radians(h-30))+.24*np.cos(np.radians(2*h))+.32*np.cos(np.radians(3*h+6))
         - .2*np.cos(np.radians(4*h-63)))
    sl = 1+.015*(l-50)**2/np.sqrt(20+(l-50)**2)
    sc, sh = 1+.045*c, 1+.015*c*t
    turn = -2*np.sqrt(c**7/(c**7+25.0**7))*np.sin(np.radians(60*np.exp(-((h-275)/25)**2)))
    dl, dc = (l2-l1)/sl, (c2-c1)/sc
    return np.sqrt(np.maximum(dl**2+dc**2+(big/sh)**2+turn*dc*big/sh, 0))


def level(before, after, mask, most):
    """Remove a gentle slope in brightness across the product, as from a moved lamp."""
    y, x = np.nonzero(mask)
    if len(x) > 20000:
        keep = np.random.default_rng(1).choice(len(x), 20000, replace=False)
        y, x = y[keep], x[keep]
    weights = np.array([.299, .587, .114])
    a, b = before[y, x] @ weights, after[y, x] @ weights
    use = (a > .08) & (b > .08) & (after[y, x].max(axis=1) < .985)
    if use.sum() < 200:
        return after
    cx, cy = x.mean(), y.mean()
    reach = max(np.ptp(x), np.ptp(y))/2+1
    basis = np.stack([np.ones(len(x)), (x-cx)/reach, (y-cy)/reach], axis=1)
    target = np.log(np.maximum(b, .01)/np.maximum(a, .01))
    fit = np.zeros(3)
    for _ in range(4):  # Leave out pixels that disagree, so a changed stone does not look like light.
        fit = np.linalg.lstsq(basis[use], target[use], rcond=None)[0]
        off = np.abs(target-basis @ fit)
        use &= off <= max(.02, 2.5*np.median(off[use]))
        if use.sum() < 200:
            return after
    slope = np.hypot(fit[1], fit[2])
    if slope > most:
        fit *= most/slope
    yy, xx = np.indices(mask.shape)
    return after/np.exp(fit[1]*(xx-cx)/reach+fit[2]*(yy-cy)/reach)[..., None]


def colour_shift(before, after, mask, lab, limits=ColourLimits()):
    """Find the colour area that changed most once permitted corrections are allowed for.

    Every permitted correction is tried and the most forgiving one is kept, so a flag
    means that no allowed exposure and white balance explains the difference.
    """
    if limits.light_slope:
        after = level(before, after, mask, limits.light_slope)
    a, b = np.float32(before[mask]), np.float32(after[mask])
    if len(a) > 40000:
        keep = np.random.default_rng(1).choice(len(a), 40000, replace=False)
        a, b = a[keep], b[keep]
    if len(a) < 100:
        return None
    cv2.setRNGSeed(1)
    points = np.float32(lab(a[None].astype(float))[0])
    _, area, _ = cv2.kmeans(points, min(AREAS, len(a)), None, (3, 40, .5), 3, cv2.KMEANS_PP_CENTERS)
    area = area.ravel()
    pairs = [(np.median(a[area == i], axis=0), np.median(b[area == i], axis=0), (area == i).mean())
             for i in range(AREAS) if (area == i).mean() >= SMALLEST]
    if not pairs:
        return None
    start, end = np.float64([p[0] for p in pairs]), np.float64([p[1] for p in pairs])
    wb = np.linspace(1-limits.white_balance, 1+limits.white_balance, 5)
    gains = np.array([[e*r, e*g, e*b] for e in np.linspace(1-limits.exposure, 1+limits.exposure, 9) for r, g, b in product(wb, wb, wb)])
    tried = lab(np.clip(start[None]*gains[:, None], 0, 1))
    left = ciede2000(tried, np.broadcast_to(lab(np.clip(end, 0, 1)[None]), tried.shape))
    best = left[left.max(axis=1).argmin()]
    i = int(best.argmax())

    def code(c):
        return "#"+"".join(f"{int(round(255*min(1, max(0, v)))):02x}" for v in c)

    return dict(difference=round(float(best[i]), 2), share_of_product=round(float(pairs[i][2]), 3),
                before=code(start[i]), after=code(end[i]))
