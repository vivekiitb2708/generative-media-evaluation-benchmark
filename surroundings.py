"""Look for separate things beside the product, such as an extra stone, a prop, text or a watermark.

The background may change freely, so nothing is compared with the original scene. Instead,
the check looks for compact, sharp-edged areas that stand out from their own surroundings,
then sets aside even darkening (shadows) and mirror images of the product (reflections).
"""
import cv2
import numpy as np

SIDE = 640          # The scene is examined at this size.
STAND_OUT = 3.0     # How far an area must exceed the scene's usual variation.
FLOOR = np.array([3.0, 2.2, 2.2])   # Variation always expected in L, a and b.
SHARP = .12         # Edge steepness as a share of contrast. Blurred lights and soft shadows fall below.
EVEN = .055         # Largest difference between colour channels for darkening to count as shadow.
BUSY = 6.0          # Brightness variation above which faint additions could hide in the pattern.
SMALLEST = 26       # Pixels at the examined size.


def usual(image, outside):
    """The local background: a wide median, with the product filled in from around it."""
    weight = np.float32(outside)
    wide = (0, 0), SIDE/14
    total = np.maximum(cv2.GaussianBlur(weight, *wide), 1e-3)
    fill = np.dstack([cv2.GaussianBlur(image[..., i]*weight, *wide)/total for i in range(3)])
    filled = np.where(outside[..., None], image, fill)
    size = int(max(image.shape[:2])*.3)//2*2+1
    levels = np.uint8(np.clip(filled*[2.55, 1, 1]+[0, 128, 128], 0, 255))
    middle = np.dstack([cv2.medianBlur(levels[..., i].copy(), min(size, 255)) for i in range(3)])
    return cv2.GaussianBlur((np.float32(middle)-[0, 128, 128])/[2.55, 1, 1], (0, 0), 3)


def variation(rest, outside, block=32):
    """Usual spread of the scene, taken from its livelier blocks.

    A pattern such as marble fills many blocks and raises the result. One object fills few and does not.
    """
    found = []
    for y in range(0, rest.shape[0], block):
        for x in range(0, rest.shape[1], block):
            inside = outside[y:y+block, x:x+block]
            if inside.mean() > .6:
                found.append(np.percentile(np.abs(rest[y:y+block, x:x+block][inside]), 96, axis=0))
    return np.percentile(found, 80, axis=0) if len(found) > 5 else np.zeros(3)


def is_reflection(grey, box, bottom):
    """Does this area repeat the product upside down, just below it?"""
    x0, y0, x1, y1 = box
    if (y0+y1)/2 < bottom-4 or y1-y0 < 6 or x1-x0 < 6:
        return False
    part = grey[y0:y1, x0:x1]
    part = part-cv2.GaussianBlur(part, (0, 0), 6)
    best = 0
    for slip in range(-6, 13, 1):
        top, end = 2*bottom+slip-y1, 2*bottom+slip-y0
        if top < 0 or end > grey.shape[0] or end-top != y1-y0:
            continue
        mirror = grey[top:end, x0:x1][::-1]
        mirror = mirror-cv2.GaussianBlur(mirror, (0, 0), 6)
        size = np.sqrt((part**2).sum()*(mirror**2).sum())
        best = max(best, float((part*mirror).sum()/size) if size > 1 else 0)
    return best > .5


def examine(rgb, alpha, lab):
    """Return boxes of added things in full-size pixels, and whether the scene is too busy to be sure."""
    factor = min(1.0, SIDE/max(rgb.shape[:2]))
    if factor < 1:
        size = max(1, round(rgb.shape[1]*factor)), max(1, round(rgb.shape[0]*factor))
        rgb, alpha = (cv2.resize(im, size, interpolation=cv2.INTER_AREA) for im in (rgb, alpha))
    light = cv2.GaussianBlur(np.float32(rgb)/255, (0, 0), .8)
    image = np.float32(lab(light))
    product = np.uint8(alpha > .04)
    if not product.any():
        return [], False
    outside = cv2.dilate(product, np.ones((9, 9), np.uint8)) == 0
    if outside.mean() < .05:
        return [], False
    middle = usual(image, outside)
    rest = image-middle
    spread = variation(rest, cv2.dilate(product, np.ones((61, 61), np.uint8)) == 0)
    score = (np.abs(rest)/(np.maximum(spread, FLOOR/STAND_OUT)*STAND_OUT)).max(axis=2)
    score = np.where(np.abs(rest).max(axis=2) > 4, score, 0)
    hot = np.uint8((score > 1) & outside)
    joined = cv2.morphologyEx(hot, cv2.MORPH_CLOSE, np.ones((7, 11), np.uint8))
    count, areas = cv2.connectedComponents(joined)
    steep = np.sqrt(sum(cv2.Sobel(image[..., i], cv2.CV_32F, 1, 0)**2+cv2.Sobel(image[..., i], cv2.CV_32F, 0, 1)**2 for i in range(3)))/8
    steepest = cv2.dilate(steep, np.ones((7, 7), np.uint8))
    near = cv2.dilate(product, np.ones((19, 19), np.uint8)) > 0
    bottom = int(np.nonzero(product.any(axis=1))[0].max())
    kept, mirrored = [], False
    for i in range(1, count):
        area = (areas == i) & (hot > 0)
        if area.sum() < SMALLEST:
            continue
        y, x = np.nonzero(area)
        box = [int(x.min()), int(y.min()), int(x.max())+1, int(y.max())+1]
        contrast = np.percentile(np.linalg.norm(rest[area], axis=1), 80)
        shell = cv2.morphologyEx(np.uint8(area), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
        sharp = float(np.percentile(steepest[shell & outside], 75))/contrast if (shell & outside).any() else 0
        # Shadow: every colour channel falls by the same share, and the area starts at the product.
        there = light[area].mean(axis=0)
        around = cv2.dilate(np.uint8(area), np.ones((15, 15), np.uint8)).astype(bool) & ~cv2.dilate(np.uint8(area), np.ones((5, 5), np.uint8)).astype(bool) & outside
        base = np.median(light[around], axis=0) if around.sum() > 20 else None
        shadow = False
        if base is not None:
            share = there/np.maximum(base, .02)
            thin = cv2.erode(np.uint8(area), np.ones((5, 5), np.uint8)).sum() < .1*area.sum()
            shadow = bool(share.max() < 1 and np.ptp(share) < EVEN and (area & near).any() and not (thin and contrast > 35))
        # A slice of wall or table: its own colour carries on into the scene beside it.
        ring = cv2.dilate(np.uint8(area), np.ones((9, 9), np.uint8)).astype(bool) & ~area & outside
        own = np.median(image[area], axis=0)
        scenery = bool(ring.any() and (np.linalg.norm(image[ring]-own, axis=1) < 3).mean() > .25)
        mirror = is_reflection(image[..., 0], box, bottom)
        crumb = area.sum() < 150 and near[area].all()   # Leftover edge pixels of the product itself.
        line = min(box[2]-box[0], box[3]-box[1]) <= 6 and max(box[2]-box[0], box[3]-box[1]) > .25*max(image.shape[:2])
        if mirror:
            mirrored = True
        if sharp < SHARP or shadow or mirror or line or crumb or scenery:
            continue
        kept.append((box, area))
    if mirrored:  # Pieces of the same reflection that are too small to recognise alone.
        flipped = np.zeros_like(product)
        rows = np.arange(bottom, min(product.shape[0], 2*bottom+1))
        flipped[rows] = product[2*bottom-rows]
        flipped = cv2.dilate(flipped, np.ones((15, 15), np.uint8)) > 0
        kept = [(box, area) for box, area in kept if flipped[area].mean() < .8]
    boxes = [[round(v/factor) for v in box] for box, _ in kept]
    return boxes, bool(spread[0] > BUSY)
