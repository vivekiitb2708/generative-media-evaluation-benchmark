# Known limitations of version 0.10

Do not use NO CHANGE FOUND from this version as the only check before publishing or delivering an image. It has not been measured on real AI edits or client photos.

## Open problems with a test

Each test in `test_known_problems.py` describes the behaviour we want and is expected to fail today. All use the synthetic demo ring. The [benchmark](benchmark/README.md) measures how often these problems appear.

| Problem | What happens today | Test |
|---|---|---|
| A metal-colour change can pass | Cutting green by 5% and blue by 10% gives NO CHANGE FOUND, with 0% changed | `test_metal_tint_is_not_a_pass` |
| A new background can flag an unchanged product | The background shows through the soft edge of the cutout and gives REVIEW | `test_soft_cutout_edge_on_new_background_passes` |
| Ordinary JPEG export is flagged | Quality 95 with 4:2:0 colour gives REVIEW | `test_ordinary_jpeg_export_passes` |
| Small movement on a new background is not recognised | A one-pixel move gives REVIEW, large difference, with no shift warning | `test_one_pixel_move_on_new_background_is_recognised` |
| Objects added beside the product are ignored | A new block outside the mask gives NO CHANGE FOUND | `test_object_added_beside_product_is_reported` |
| Images above 2 megapixels are refused | A 2000 × 2000 image stops with an error | `test_four_megapixel_images_are_accepted` |

## Open problems without a test

- **Image size changes sensitivity.** A changed cluster needs 16 pixels at any resolution, so a 3 × 3 mark on the 240-pixel demo ring passes.
- **Half-pixel movement, small turns and resizing** can look like damage.
- **New camera angles** cannot be compared or detected. Reports list this as not checked.
- **CHANGED is never returned.** A moved product and a damaged one can look the same without alignment, so both give REVIEW.
- **Repeating stones and symmetrical products** will be a risk for any automatic alignment. Version 0.10 has none, so this must be tested when it is added.
- **Lighting and metal colour** can look the same in a photo. The tool cannot tell which one changed.
- **Two engines.** The rules exist in Python and JavaScript. These tests run the Python engine, except for the version-label test.
- **Reflective metal and transparent stones** have not been evaluated on photographs. The benchmark includes partly hidden products and near-identical variants as drawings only.

## What the evidence covers

All current results come from our own controlled edits: three synthetic jewellery images, one coffee-cup photo and four museum jewellery photos. The benchmark adds 1,047 rendered pairs. They check that the calculations work. They do not show accuracy on commercial images.
