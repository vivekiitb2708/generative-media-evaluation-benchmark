# Changelog

## 0.11.0 · Unreleased

The command line now finds the product in the edit before comparing. On rendered validation images, false alarms fell from 84% to 8%. Changes caught fell from 97% to 90%, because 0.10 caught many by flagging almost everything. See `benchmark/README.md`.

### Breaking changes

- OpenCV is a new dependency, about 64 MB on Linux.
- Results differ from 0.10 for the same pair. Moved, resized, cropped and slightly turned products are now checked instead of flagged or refused.
- `gmb-fidelity` no longer returns the reasons `possible_shift` or `different_size`. New reasons are `outline_unclear`, `not_found`, `too_different`, `camera_angle`, `cut_off`, `too_thin` and `overexposed`.
- `shift_xy` is always null from the command line. Use the new `position` field.

### Added

- `position` and `outline_gap_px` on each compared row.
- A check for parts that extend past the original outline.
- INCONCLUSIVE pairs show both images in the HTML report for a manual decision.

### Not changed

- The browser page still compares positions as given.

## 0.10.0

Batches are safer to automate. Results are clearer about what they do not know. The image checks and limits are unchanged.

### Breaking changes

- `gmb-fidelity --manifest` now returns an exit code. Scripts that expected 0 after every finished run need updating.

| Result | Meaning | Exit code |
|---|---|---|
| NO CHANGE FOUND | Every check ran and stayed below its limit. The report lists what was not checked | 0 |
| REVIEW | Something crossed a limit. "Large difference" means the product may have changed, or only moved | 1 |
| CHANGED | Reserved. No current check can prove that a difference is a product change | 1 |
| INCONCLUSIVE | The pair has different dimensions, or appears to have moved by one pixel | 2 |
| ERROR | A file or mask could not be used | 2 |

For a batch, 1 takes priority over 2. A batch that cannot start returns 2.

- `audit.json` can now contain rows with the verdict `ERROR`. They hold no measurements.
- Reports, summaries and the browser show the new results instead of PASS, REVIEW and FAIL. The JSON `verdict` field keeps the old names.
- `gmb-validate` treats INCONCLUSIVE as unscored, not as a flag.

### Fixed

- One missing or damaged file no longer stops a batch. Its row says why, and the other pairs are still checked.
- `validate_batch.py` reads command-line reports as well as browser batches. Unchecked pairs lower coverage.
- An existing output folder is refused before any image is read.

### Added

- A benchmark of 1,047 rendered pairs with known truth, a locked test split and published results. See `benchmark/README.md`.
- `result` and `reasons` on every row, in the command line and the browser.
- `not_checked` in JSON, and the same list in HTML and PDF reports.
- `inconclusive_rate` in validation results.
- `gmb-validate`, the installed command for `validate_batch.py`.

`gmb-fidelity --demo` still exits with 0, because its defects are deliberate.
