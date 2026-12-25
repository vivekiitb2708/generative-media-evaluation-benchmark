"""Find where the original product sits in an edited image, or say that it cannot be found.

Coordinates follow OpenCV: the centre of the first pixel is (0, 0). A transform maps
original pixels to edited pixels.
"""
from dataclasses import dataclass

import cv2
import numpy as np

MAX_TURN = 20       # Degrees. A larger turn is refused because repeated stones can fool the match.
SCALES = (.4, 2.5)
MAX_STRETCH = 1.12  # Ratio of the longest to the shortest axis. More suggests another camera angle.
MIN_MATCH = .55     # Below this share of recognised detail, a comparison would be guesswork.
NO_EDGE = 5.0       # Largest colour step (Lab) that still counts as no edge at the outline.
WORK_SIDE = 900     # Matching runs on images no larger than this. The result applies at full size.


class CannotAlign(ValueError):
    """The product could not be located well enough to compare. `reason` is a stable code."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


@dataclass
class Alignment:
    matrix: np.ndarray
    matched: float      # Share of the product's detailed areas that agree after alignment.
    moved: float        # Largest movement of any product corner, in edited pixels.

    def summary(self):
        a, b, c, d = self.matrix[0, 0], self.matrix[0, 1], self.matrix[1, 0], self.matrix[1, 1]
        return dict(turn_degrees=round(float(np.degrees(np.arctan2(c-b, a+d))), 2),
                    scale=round(float(np.sqrt(abs(a*d-b*c))), 4),
                    largest_move_px=round(self.moved, 2), matched=round(self.matched, 3))


def grey(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def shrink(image, factor):
    if factor >= 1:
        return image
    return cv2.resize(image, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)


def candidates(ref, mask, edit):
    """Similarity transforms suggested by matching small details, best supported first."""
    up = max(1.0, 600/max(ref.shape[:2]))
    big = [cv2.resize(im, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC) if up > 1 else im for im in (ref, edit)]
    inside = cv2.resize(np.uint8(mask)*255, big[0].shape[1::-1], interpolation=cv2.INTER_NEAREST)
    sift = cv2.SIFT_create(4000, contrastThreshold=.015)
    k1, d1 = sift.detectAndCompute(big[0], cv2.erode(inside, np.ones((3, 3), np.uint8)))
    k2, d2 = sift.detectAndCompute(big[1], None)
    if d1 is None or d2 is None or len(k1) < 6 or len(k2) < 6:
        return []
    start, end = [], []
    # Repeated stones give several equally good matches, so keep more than the first.
    for group in cv2.BFMatcher().knnMatch(d1, d2, k=min(6, len(k2))):
        for m in group:
            a, b = k1[m.queryIdx], k2[m.trainIdx]
            turn = (b.angle-a.angle+180) % 360-180
            if abs(turn) <= MAX_TURN+5 and m.distance < 260:
                start.append(a.pt)
                end.append(b.pt)
    found = []
    start, end = np.float32(start).reshape(-1, 2)/up, np.float32(end).reshape(-1, 2)/up
    for _ in range(3):
        if len(start) < 8:
            break
        cv2.setRNGSeed(1)
        m, used = cv2.estimateAffinePartial2D(start, end, ransacReprojThreshold=2, maxIters=8000, confidence=.999)
        if m is None or used.sum() < 8:
            break
        found.append(np.vstack([m, [0, 0, 1]]))
        start, end = start[used.ravel() == 0], end[used.ravel() == 0]
    return found


def plausible(m):
    turn = abs(np.degrees(np.arctan2(m[1, 0]-m[0, 1], m[0, 0]+m[1, 1])))
    size = np.linalg.svd(m[:2, :2], compute_uv=False)
    return turn <= MAX_TURN and SCALES[0] < size[1] and size[0] < SCALES[1]


def agreement(ref, mask, edit, m, window=11):
    """Local correlation of structure, which ignores brightness and contrast.

    Returns the share of detailed product areas that agree, and the correlation map.
    """
    back = cv2.warpPerspective(edit, m, ref.shape[1::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    a, b = np.float32(ref), np.float32(back)
    w = np.float32(mask)
    n = np.maximum(cv2.blur(w, (window, window)), 1e-3)

    def mean(v):
        return cv2.blur(v*w, (window, window))/n

    ma, mb = mean(a), mean(b)
    va, vb = mean(a*a)-ma*ma, mean(b*b)-mb*mb
    corr = (mean(a*b)-ma*mb+4)/np.sqrt((np.maximum(va, 0)+4)*(np.maximum(vb, 0)+4))
    detailed = mask & (va > 36)
    if detailed.sum() < 40:
        return 0.0, corr, detailed
    return float((corr[detailed] > .7).mean()), corr, detailed


def even(image, window=31):
    """Remove local brightness and contrast, so lighting does not look like movement."""
    v = np.float32(image)
    mean = cv2.blur(v, (window, window))
    spread = np.sqrt(np.maximum(cv2.blur(v*v, (window, window))-mean*mean, 0))
    return np.uint8(np.clip(128+48*(v-mean)/(spread+6), 0, 255))


def refine(ref, mask, edit, m):
    """Track many small points and fit them robustly, so a local product change cannot pull the fit.

    Slight perspective is used only when clearly more points support it.
    """
    template = even(ref)
    points = cv2.goodFeaturesToTrack(template, 600, .01, 4, mask=np.uint8(mask)*255, blockSize=5)
    best = agreement(ref, mask, edit, m)[0]
    if points is None or len(points) < 8:
        return m, best
    options = dict(winSize=(15, 15), maxLevel=2, criteria=(3, 30, .01))
    for _ in range(3):
        back = even(cv2.warpPerspective(edit, m, ref.shape[1::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                        borderMode=cv2.BORDER_REPLICATE))
        there, ok, _ = cv2.calcOpticalFlowPyrLK(template, back, points, None, **options)
        home, ok2, _ = cv2.calcOpticalFlowPyrLK(back, template, there, None, **options)
        good = (ok.ravel() == 1) & (ok2.ravel() == 1) & (np.linalg.norm((home-points).reshape(-1, 2), axis=1) < .3)
        a, b = points.reshape(-1, 2)[good], there.reshape(-1, 2)[good]
        if len(a) < 8:
            break
        cv2.setRNGSeed(1)
        step, used = cv2.estimateAffine2D(a, b, ransacReprojThreshold=.5, maxIters=3000, confidence=.999)
        if step is None:
            break
        step, support = np.vstack([step, [0, 0, 1]]), used.sum()
        if len(a) >= 20:
            tilt, used = cv2.findHomography(a, b, cv2.RANSAC, .5, maxIters=3000, confidence=.999)
            if tilt is not None and used.sum() > 1.05*support+3:
                step = tilt
        better = m @ step
        better = better/better[2, 2]
        if not plausible(better):
            break
        score = agreement(ref, mask, edit, better)[0]
        if score < best-.005:
            break
        change = np.linalg.norm(put(better, corners(mask))-put(m, corners(mask)), axis=0).max()
        m, best = better, score
        if change < .03:
            break
    return m, best


def corners(mask):
    y, x = np.nonzero(mask)
    return np.float64([[x.min(), y.min(), 1], [x.max(), y.min(), 1], [x.max(), y.max(), 1], [x.min(), y.max(), 1]]).T


def put(m, points):
    q = m @ points
    return q[:2]/q[2]


def difference(ref, mask, edit, m):
    back = cv2.warpPerspective(edit, m, ref.shape[1::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    return float(cv2.absdiff(back, ref)[mask].mean())


def align(ref_rgb, mask, edit_rgb):
    """Locate the product. Raises CannotAlign when the evidence is too weak."""
    f = [min(1.0, WORK_SIDE/max(im.shape[:2])) for im in (ref_rgb, edit_rgb)]
    ref, edit = (grey(shrink(im, k)) for im, k in zip((ref_rgb, edit_rgb), f))
    inside = cv2.resize(np.uint8(mask), ref.shape[1::-1], interpolation=cv2.INTER_NEAREST) > 0
    still, options = np.eye(3), []
    if ref.shape == edit.shape:
        options.append(refine(ref, inside, edit, still))
    if not options or options[0][1] < .95:
        found = [m for m in candidates(ref, inside, edit) if plausible(m)]
        found.sort(key=lambda m: -agreement(ref, inside, edit, m)[0])
        options += [refine(ref, inside, edit, m) for m in found[:2]]
    if not options:
        raise CannotAlign("not_found", "The product could not be found in the edit")
    # Near ties go to the smaller turn, the safer reading for symmetrical products.
    top = max(score for _, score in options)
    m, matched = min((o for o in options if o[1] >= top-.03), key=lambda o: abs(o[0][1, 0]-o[0][0, 1]))
    if matched < MIN_MATCH:
        raise CannotAlign("too_different", "Too little of the product could be recognised in the edit. "
                          "It may be hidden, seen from another angle or replaced")
    size = np.linalg.svd(m[:2, :2], compute_uv=False)
    if size[0] > MAX_STRETCH*size[1]:
        raise CannotAlign("camera_angle", "The product appears stretched, which suggests another camera angle")
    # An untouched position needs no resampling, so keep it unless moving clearly helps.
    if ref.shape == edit.shape and np.linalg.norm(put(m, corners(inside))-corners(inside)[:2], axis=0).max() < 1 \
            and difference(ref, inside, edit, still) <= difference(ref, inside, edit, m)*1.05:
        m = still
    sizes = [np.diag([im.shape[1]/small.shape[1], im.shape[0]/small.shape[0], 1])
             for im, small in ((ref_rgb, ref), (edit_rgb, edit))]
    # Pixel centres sit at half positions, so shift before and after scaling.
    half = np.array([[1, 0, .5], [0, 1, .5], [0, 0, 1.0]])
    m = np.linalg.inv(half) @ sizes[1] @ half @ m @ np.linalg.inv(half) @ np.linalg.inv(sizes[0]) @ half
    m /= m[2, 2]
    box = corners(mask)
    return Alignment(m, matched, float(np.linalg.norm(put(m, box)-box[:2], axis=0).max()))


def carry(image, m, size, scale):
    """Draw an original-frame image in the edited frame, softened first if it will shrink."""
    v = np.float32(image)
    if scale < .97:
        v = cv2.GaussianBlur(v, (0, 0), .5*np.sqrt(1/scale**2-1))
    return cv2.warpPerspective(v, m, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT)


def open_outline(edit_lab, alpha, original_lab=None):
    """Find stretches of the product outline where the edit shows no edge.

    At the outline of an unchanged product, the colour changes from product to background.
    Where a part has been added or the shape has grown, the outline now runs through
    solid material and that change is missing. When the original has its own background,
    points where it shows no clear edge either are ignored. Returns (longest stretch in pixels,
    share of the outline without an edge, box around the longest stretch).
    """
    shape = np.uint8(alpha > .5)
    lines, _ = cv2.findContours(shape, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    smooth = cv2.GaussianBlur(np.float32(alpha), (0, 0), 1.5)
    gx, gy = cv2.Sobel(smooth, cv2.CV_32F, 1, 0), cv2.Sobel(smooth, cv2.CV_32F, 0, 1)
    longest, box, missing, total = 0, None, 0, 0
    steps = np.arange(-2.5, 4.6, 1)
    for line in lines:
        q = line.reshape(-1, 2)
        if len(q) < 12:
            continue
        nx, ny = gx[q[:, 1], q[:, 0]], gy[q[:, 1], q[:, 0]]
        length = np.maximum(np.hypot(nx, ny), 1e-6)
        x = np.float32(q[:, :1]-steps*(nx/length)[:, None])
        y = np.float32(q[:, 1:]-steps*(ny/length)[:, None])
        edge, before = (None if im is None else np.linalg.norm(np.diff(cv2.remap(
            np.float32(im), x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), axis=1), axis=2).max(axis=1)
            for im in (edit_lab, original_lab))
        flat = edge < NO_EDGE
        # Where the product meets the image border there is nothing outside to compare.
        flat &= (q.min(axis=1) > 5) & (q[:, 0] < alpha.shape[1]-6) & (q[:, 1] < alpha.shape[0]-6)
        if before is not None:
            flat &= before > 2*NO_EDGE
        missing, total = missing+int(flat.sum()), total+len(flat)
        # The line is closed, so a stretch may run past its start.
        run = best = end = 0
        for i, v in enumerate(np.concatenate([flat, flat])):
            run = run+1 if v else 0
            if run > best:
                best, end = run, i
        best = min(best, len(flat))
        if best > longest:
            part = q[np.arange(end-best+1, end+1) % len(q)]
            longest, box = best, [*part.min(axis=0).tolist(), *(part.max(axis=0)+1).tolist()]
    return longest, missing/max(total, 1), box
