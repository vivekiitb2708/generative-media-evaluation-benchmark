# Changelog

## 0.10.0 · Unreleased

Batches are safer to automate. The image checks, limits and PASS, REVIEW and FAIL decisions are unchanged.

### Breaking changes

- `gmb-fidelity --manifest` now returns an exit code. Scripts that expected 0 after every finished run need updating.

| Code | Meaning |
|---|---|
| 0 | Every pair was checked and passed |
| 1 | At least one pair is REVIEW or FAIL. Other pairs may be unchecked, so read the summary |
| 2 | Nothing was flagged, but at least one pair was not checked, or the batch could not run |

- `audit.json` can now contain rows with the verdict `ERROR`. They hold `id`, `verdict` and `error`, without measurements.

### Fixed

- One missing or damaged file no longer stops a batch. Its row says why, and the other pairs are still checked.
- `validate_batch.py` reads command-line reports as well as browser batches. Unchecked pairs lower coverage.
- An existing output folder is refused before any image is read.

### Added

- `gmb-validate`, the installed command for `validate_batch.py`.

`gmb-fidelity --demo` still exits with 0, because its defects are deliberate.
