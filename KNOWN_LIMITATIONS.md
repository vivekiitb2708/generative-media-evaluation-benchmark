# Known limitations of version 0.11

Do not use NO CHANGE FOUND from this version as the only check before publishing or delivering an image. It has not been measured on real AI edits or client photos.

## Open problems with a test

Each test in `test_known_problems.py` describes the behaviour we want and is expected to fail today. All use the synthetic demo ring. The [benchmark](benchmark/README.md) measures how often these problems appear.

| Problem | What happens today | Test |
|---|---|---|
| A metal-colour change can pass | Cutting green by 5% and blue by 10% gives NO CHANGE FOUND, with 0% changed | `test_metal_tint_is_not_a_pass` |
| Ordinary JPEG export is flagged | Quality 95 with 4:2:0 colour gives REVIEW | `test_ordinary_jpeg_export_passes` |
| Objects added beside the product are ignored | A new block outside the mask gives NO CHANGE FOUND | `test_object_added_beside_product_is_reported` |
| Images above 2 megapixels are refused | A 2000 × 2000 image stops with an error | `test_four_megapixel_images_are_accepted` |

## Open problems without a test

- **Image size changes sensitivity.** A changed cluster needs 16 pixels at any resolution, so a 3 × 3 mark on the 240-pixel demo ring passes.
- **New camera angles** cannot be compared. The command line gives INCONCLUSIVE for clear cases.
- **CHANGED is never returned.** The checks cannot yet separate a product change from lighting or export effects, so all give REVIEW.
- **Repeating stones.** Rings of identical stones are matched correctly when turned by 6 degrees. Turned by more than half the gap between stones, they may be matched one stone along. The position would then be wrong, although the picture looks the same.
- **Outline checks need a visible edge.** White metal on a white background may be flagged although nothing changed.
- **The outermost pixels are ignored,** because they mix product and background. Very thin chains may be refused.
- **Small, faint marks** can be lost when the product was also moved and saved as JPEG. One of five real photos in an informal check showed this.
- **The browser does not line images up.** It still compares positions as given and behaves like version 0.10.
- **Lighting and metal colour** can look the same in a photo. The tool cannot tell which one changed.
- **Two engines.** The rules exist in Python and JavaScript. These tests run the Python engine, except for the version-label test.
- **Reflective metal and transparent stones** have not been evaluated on photographs. The benchmark includes partly hidden products and near-identical variants as drawings only.

## What the evidence covers

All current results come from our own controlled edits: three synthetic jewellery images, one coffee-cup photo and four museum jewellery photos. The benchmark adds 1,047 rendered pairs. They check that the calculations work. They do not show accuracy on commercial images.
