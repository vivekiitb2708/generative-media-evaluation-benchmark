"""List and build the test pairs. The list is fixed by a hash, so a changed test set cannot pass unnoticed."""
import hashlib
import json

from benchmark.edits import CHANGES, HARMLESS, UNJUDGEABLE, harmless, place, unjudgeable, visible
from benchmark.render import FAMILIES, clone, product, render, rng

PRODUCTS = range(1, 41)
MANIFEST_SHA256 = "7b33ca96bc1da98d835c9fc5a31e5f017e28d840db45f3f85a66074f940607f8"


def split_of(number):
    """Split by product. Each family gives 2 products to development and 1 or 2 to validation."""
    family, turn = (number-1) % len(FAMILIES), (number-1)//len(FAMILIES)
    if turn < 2:
        return "development"
    if turn == 2 or (turn == 3 and family < 2):
        return "validation"
    return "test"


def changed(number, category):
    p = clone(product(number))
    return CHANGES[category](p, rng(number, category))


def pairs(split=None):
    """Every pair as plain data, without drawing anything."""
    rows = []
    for number in PRODUCTS:
        if split and split_of(number) != split:
            continue
        p = product(number)
        common = dict(product=p["id"], number=number, family=p["family"], split=split_of(number))
        rows += [dict(common, category=c, truth="acceptable", setting="alone") for c in HARMLESS]
        for i, c in enumerate(CHANGES):
            if changed(number, c):
                # Half the changes arrive with a new scene, small move and JPEG, as in real edits.
                rows.append(dict(common, category=c, truth="changed",
                                 setting="combined" if (i+number) % 2 else "background"))
        rows += [dict(common, category=c, truth="unjudgeable", setting="alone") for c in UNJUDGEABLE]
    for row in rows:
        row["id"] = f"{row['product']}-{row['category']}"
    return rows


def manifest_hash():
    described = [dict(row, before=product(row["number"]),
                      after=changed(row["number"], row["category"]) if row["truth"] == "changed" else None)
                 for row in pairs()]

    def tidy(value):
        if isinstance(value, float):
            return round(value, 6)
        if isinstance(value, dict):
            return {k: tidy(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [tidy(v) for v in value]
        return value.item() if hasattr(value, "item") else value

    return hashlib.sha256(json.dumps(tidy(described), sort_keys=True).encode()).hexdigest()


def build(row, folder, cache=None):
    """Draw one pair. Returns the original cutout, the edit and the true position of the product."""
    cache = {} if cache is None else cache
    number, category = row["number"], row["category"]
    if number not in cache:
        cache.clear()
        cache[number] = render(product(number))
    before = cache[number]
    pick = rng("edit", number, category)
    if row["truth"] == "acceptable":
        image, save, m, allowed = harmless(category, before, pick)
    elif row["truth"] == "unjudgeable":
        image, save, m, allowed = unjudgeable(category, before, pick)
    else:
        after = render(changed(number, category))
        seen = visible(before, after)
        if seen["strong_pixels"] < 12 and seen["typical"] < 2:
            raise AssertionError(f"{row['id']} is too faint to call a change: {seen}")
        image, save, m, allowed = harmless(row["setting"], after, pick)
    original, edit = folder/f"{row['product']}.png", folder/(row["id"]+(".jpg" if save else ".png"))
    if not original.exists():
        before.save(original)
    image.save(edit, **save)
    return dict(original=original, edit=edit, matrix=m.tolist(), allowed=allowed)
