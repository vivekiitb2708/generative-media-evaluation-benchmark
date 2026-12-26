# Known limitations of version 0.14

Do not use NO CHANGE FOUND from this version as the only check before publishing or delivering an image. It has not been measured on real AI edits or client photos.

## Open problems with a test

One test in `test_known_problems.py` describes behaviour we want and is expected to fail today. The others record fixed problems. All use the synthetic demo ring. The [benchmark](benchmark/README.md) measures how often these problems appear.

| Problem | What happens today | Test |
|---|---|---|
| A faint watermark on a patterned background can be missed | A pale watermark on marble gives NO CHANGE FOUND | `test_faint_watermark_on_marble_is_reported` |

## Open problems without a test

- **Table and horizon edges** can be flagged as added objects. This happened in 4 of 8 drawn validation scenes.
- **Busy backgrounds** can hide even obvious additions. On one real photo, a bright rectangle was missed when the mask covered only part of the cup, because the saucer and spoon then counted as background. A mask over the whole product avoids this. The report says when to look beside the product by eye.
- **Additions that touch the product** are left to the outline check, and very small ones beside it can be ignored.
- **Slight tints on dull colours can pass.** The permitted correction explains part of any tint. In an informal check, the same tint was caught on four of five real photos and missed on a tan one.
- **Permitted colour changes pass by default.** Changes that 8% exposure and 3% white balance can explain are not reported, and borderline cases go to a person. For a client who allows no colour change, use `--strict-colour`.
- **Strict colour is not exact.** Shifts below CIEDE2000 0.7 still pass, because saving, resizing or moving alone reached 0.68 on the drawings. In validation, one of 24 drawn colour or lighting edits passed.
- **A JPEG saved twice** can be flagged in strict mode although nothing changed. This happened on the pale stone of the small drawn ring, and on none of five real photos.
- **Large files are compared at 2,000 pixels a side,** so marks a few pixels wide in a 16-megapixel photo can be lost.
- **A JPEG saved again as PNG** still contains compression damage that the checker cannot cancel.
- **New camera angles** cannot be compared. The command line gives INCONCLUSIVE for clear cases.
- **CHANGED is never returned.** The checks cannot yet separate a product change from lighting or export effects, so all give REVIEW.
- **Repeating stones.** Rings of identical stones are matched correctly when turned by 6 degrees. Turned by more than half the gap between stones, they may be matched one stone along. The position would then be wrong, although the picture looks the same.
- **Outline checks need a visible edge.** White metal on a white background may be flagged although nothing changed.
- **The outermost pixels are ignored,** because they mix product and background. Very thin chains may be refused.
- **Small, faint marks** can be lost when the product was also moved and saved as JPEG.
- **The browser does not line images up.** It still compares positions as given and behaves like version 0.10.
- **Coloured or uneven lighting** can look the same as a metal change. Both give REVIEW.
- **Two engines.** The rules exist in Python and JavaScript. These tests run the Python engine, except for the version-label test.
- **Reflective metal and transparent stones** have not been evaluated on photographs. The benchmark includes partly hidden products and near-identical variants as drawings only.

## What the evidence covers

All current results come from our own controlled edits: three synthetic jewellery images, one coffee-cup photo and four museum jewellery photos. The benchmark adds 1,047 rendered pairs. They check that the calculations work. They do not show accuracy on commercial images.
