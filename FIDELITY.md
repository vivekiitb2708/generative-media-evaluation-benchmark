# GenMediaBench Fidelity · 0.2

Use this local tool to triage **edited product photos**. The command line finds the product in the edit first, so it may be moved, resized, cropped or turned slightly. A cutout supplies the product outline. The program flags changes within that outline for an editor to check.

## Run a sample

With Python 3.10+ in the repository root, run:

```bash
python -m pip install .
gmb-fidelity --demo -o runs/sample
```

Open `runs/sample/audit.html` in a browser. Use `audit.json` for downstream checks. The report embeds previews of both inputs. Keep customer reports private. Each run requires a fresh output directory.

| Synthetic jewellery control | Changed area | Result |
|---|---:|---|
| Background replaced | 0% | No change found |
| One accent stone removed | 0.90% | Review |
| Centre stone recoloured | 45.91% | Review, large difference |

The demo draws geometric fixtures locally. These are test cases, not measured accuracy on commercial photos.

## Run your own batch

Use trusted, single-frame files up to 50 megapixels. Embedded colour profiles are applied. Images with a side above 2,000 pixels are compared at that size, so marks only a few pixels wide in a large file can be lost. Keep the camera angle the same. Export the original as a transparent PNG or supply a grayscale mask with white product pixels on black. The mask follows the original, so missing areas remain visible to the check. Use one entry per comparison and a unique SKU or edit ID.

```json
[
  {"id":"A01","reference":"cutout.png","candidate":"scene.jpg"},
  {"id":"B01","reference":"original.jpg","candidate":"edit.jpg","mask":"product-mask.png"}
]
```

Save as `pairs.json` beside the images. Run `gmb-fidelity --manifest pairs.json -o runs/batch01`. Start with 5–10 pairs to check alignment and report size. A pair that cannot be read is marked ERROR and the rest are still checked. A repeated or missing ID stops the batch. The HTML is standalone and separate from the original signal viewer.

## Set the colour limits

By default, changes that 8% exposure, 3% white balance per channel and gentle lighting can explain are treated as permitted. Agree the limits with the client before the first batch.

| Client's rule | Command |
|---|---|
| Normal colour correction is fine | no option needed |
| Only small corrections | `--allow-exposure 3 --allow-white-balance 1` |
| No colour change at all | `--strict-colour` |

Limits can be tightened but never loosened beyond the defaults. The two separate limits leave gentle lighting changes permitted. Strict mode does not. Every report states the limits used.

In strict mode, any shift of CIEDE2000 0.7 or more goes to a person, and 1.0 or more is reported as a colour shift. Smaller differences pass because saving, resizing or moving a product can alone shift its measured colours by almost that much. Strict mode therefore means "tell me about any visible shift", not proof that the colours are identical. Expect more pairs to review.

## Use it in a script

| Result | Meaning | Exit code |
|---|---|---|
| NO CHANGE FOUND | Every check ran and stayed below its limit. The report lists what was not checked | 0 |
| REVIEW | Something crossed a limit. The reason says what | 1 |
| CHANGED | Reserved. No current check can prove that a difference is a product change | 1 |
| INCONCLUSIVE | The product could not be found, is partly hidden, cut off or too bright, or is seen from another angle | 2 |
| ERROR | A file or mask could not be used | 2 |

For a batch, 1 takes priority over 2, so a flagged batch may also contain pairs without an answer. Read the summary. A batch that cannot start returns 2.

Read `result` and `reasons` in new scripts. The older `verdict` field keeps its PASS, REVIEW, FAIL and ERROR values.

To test before-and-after pairs from a studio, see [STUDIO_PAIRS.md](STUDIO_PAIRS.md). To compare any other report with independent labels, run `gmb-validate runs/batch01/audit.json labels.json`. Labels map each pair ID to "ok" or "defect".

## How to interpret a flag

- Reference alpha or mask intensity ≥128 selects the region. Opaque references require a supplied mask. The program does no automatic segmentation or ICC conversion.
- Before comparing, matching details locate the product and the original is redrawn at that position. `position` in the JSON gives the turn, scale, largest movement and share of detail recognised. A turn above 20 degrees, a stretched view, or less than 55% recognised detail gives INCONCLUSIVE.
- When the edit is a JPEG, the original is saved with the same settings before comparing, so normal compression cancels out. This works only on the delivered JPEG itself, not on a JPEG later saved as PNG.
- The product is split into up to five colour areas. A `colour_shift` flag means one area differs by CIEDE2000 1.3 or more after the most forgiving permitted correction: 8% exposure, 3% white balance per channel and a gentle slope in lighting. The command line can tighten these limits. `colour_shift` in the JSON gives the colours before and after.
- If the original has a colour profile and the edit has lost it, the colours really do display differently and may be flagged.
- With the default limits, a shift of 1.0 to 1.3 gives REVIEW with the reason `colour_borderline`, so a person decides.
- The scene beside the product is searched for compact, sharp-edged things that stand out, giving `object_beside` and boxes in `beside`. Even darkening is treated as shadow and mirror images of the product as reflection. Things the original already shows in the same place are ignored. `busy_background` is true when the pattern is strong enough to hide faint additions.
- The outline is checked for places with no visible edge, which suggests an added or reshaped part. A background close to the product colour can cause the same flag.
- ΔE76 is Euclidean distance in D65 Lab. A pixel counts as changed at ΔE76 ≥10 or if candidate alpha falls below 128. Lost pixels use black for the numerical colour and structure calculations.
- Masked SSIM averages luminance similarity within the product using 7×7 uniform windows, population moments, and constants 0.01² and 0.03². Mask normalization excludes background neighbours.
- These limits set the older `verdict`. **Fail** if at least 15% changed or SSIM falls below 0.75. **Review** otherwise if at least 0.5% changed, SSIM falls below 0.97, any opacity is lost, or an eight-connected change spans at least 0.015% of the product area and never fewer than 6 pixels. The browser uses a fixed 16 pixels. Remaining pairs **pass**. Decisions use unrounded numbers.
- The white rectangle encloses the largest changed cluster. JSON coordinates are left, top, right, bottom with exclusive right and bottom. Coordinates refer to the edited file. A cluster can indicate a missing component or a reflection. The algorithm does not identify or count stones.
- Check flags manually. Small defects, faint marks beside the product, colour changes within the permitted range and partial transparency may escape detection. Lighting can cause false alarms. These are provisional thresholds, unsuitable for automatic publication decisions.

## First pilot

Offer a manually reviewed audit of up to 100 aligned before/after pairs at a test price of US$99. Ask for five permitted sample pairs first. Confirm scope, turnaround, retention and delivery method before accepting a batch. Exclude retouching and reshoots. Keep private inputs and outputs outside version control.

1. Ask the editor to label defects independently before seeing scores. Include acceptable edits and known mistakes.
2. Run the checks. Manually inspect every pair during the pilot, including passes. Document the SKU, location, visible issue and recommended action.
3. Return a checked exception list and the preview report. Distinguish confirmed issues from possible ones.
4. Track missed defects, false alarms, review minutes per image and willingness to reorder. Test any revised thresholds on a separate batch before making performance claims.
