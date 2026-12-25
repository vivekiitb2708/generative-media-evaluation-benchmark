# Product change benchmark

This test set asks one question: can a checker tell a harmless edit from a real product change?

**These are rendered illustrations, not photographs, client images or real AI edits. The figures below say nothing about accuracy on commercial work.**

## Version 0.11 clears most harmless edits, but misses some changes

Validation split: 8 products, 207 pairs. Ranges are 95% intervals.

| Method | Changes caught | False alarms | Precision | F1 | No answer |
|---|---|---|---|---|---|
| Version 0.11, command line | 90% (86% to 95%) | 8% (5% to 11%) | 90% (87% to 94%) | 90% (88% to 93%) | 2% (1% to 4%) |
| Version 0.10, and the browser today | 97% (93% to 99%) | 84% (68% to 96%) | 56% (50% to 62%) | 71% (66% to 76%) | 9% (8% to 9%) |
| Plain SSIM | 70% (61% to 78%) | 50% (45% to 54%) | 56% (50% to 61%) | 62% (55% to 68%) | 0% (0% to 32%) |
| Mean colour difference | 55% (42% to 69%) | 35% (31% to 41%) | 59% (51% to 65%) | 57% (47% to 67%) | 0% (0% to 32%) |
| Flag everything | 100% (68% to 100%) | 100% (68% to 100%) | 48% (45% to 49%) | 64% (62% to 66%) | 0% (0% to 32%) |

Version 0.11 finds the product in the edit before comparing. Of 96 harmless pairs it cleared 88 and wrongly flagged 8. Version 0.10 cleared 13.

**It catches fewer changes than 0.10.** Version 0.10 flagged almost everything, so many of its catches were accidents. The changes 0.11 misses on validation:

- 5 of 8 slight metal tints.
- 2 of 3 duplicated parts, where the copy stands apart from the product.
- 1 of 8 invented parts.

It gave no answer for all 4 near-identical variants, which sends them to a person.

**Remaining false alarms:** 7 of 8 JPEG exports and 1 of 8 combined edits, which also include JPEG.

**When the right answer is "cannot tell":** 20 of 24 pairs were left unanswered and 4 were flagged. None passed.

The median time was 0.17 seconds per pair and peak memory traced in Python 52 MB, for 480-pixel images on one Linux machine. OpenCV's own memory is not included.

**How independent is this?** The method was designed on development products. Validation was checked twice while building. The first check exposed a calculation error that refused slight perspective, and it was fixed. The locked test split has not been used.

## What is in it

40 products in six families give 1,047 pairs. Nothing is stored as an image: the pairs are drawn from code.

| Truth | Categories |
|---|---|
| Acceptable | background, shadow, lighting, exposure, colour correction, compression, resize, crop, movement, rotation, perspective, combined |
| Changed | missing, extra, reshaped, resized or recoloured stone; changed metal; slight metal tint; engraving; missing prong; geometry; missing, duplicated or invented part; near-identical variant |
| Unjudgeable | partly hidden, extreme lighting, different camera angle |

Every acceptable pair has a written permission, such as "White balance of the whole image may change by up to 3% per channel". Without that rule, a colour correction and an unwanted change can look the same.

| Split | Products | Pairs | Use |
|---|---|---|---|
| Development | 12 | 314 | Build methods and choose limits |
| Validation | 8 | 207 | Compare methods |
| Test | 20 | 526 | Locked. Open once per release |

All pairs from one product stay in one split. **The test split has never been scored.** It was drawn once to confirm that every pair can be built. The lock is a rule and a recorded reason, not a secret: anyone can read this code.

## Run it

```bash
python -m pip install . -c constraints-test.txt
python -m benchmark.run --split development -o runs/development.json
python -m benchmark.run --split validation --limits runs/development.json -o runs/validation.json
```

CI repeats the validation run and fails if any answer from the current checker changes. Results for 0.10 are kept in `results/` for comparison. An intended improvement must update the published results in the same pull request.

## How the figures are worked out

- Precision, recall and F1 use answered pairs. Reports also give the share caught and cleared out of all pairs, so refusing to answer cannot improve a score unseen.
- Ranges resample whole products, because pairs from one product are related. At exactly 0% or 100%, a cautious range based on the number of products is used.
- Limits for the two simple methods are learned on development only.
- Each report also breaks results down by category, product family and setting.

## Limits of this test set

- Drawings are cleaner than photographs. Reflections, transparent stones, noise and fine texture are only suggested.
- We wrote both the edits and the checker, so our blind spots may be in both.
- Every drawn product has a crisp dark outline. White metal on a white background will be harder.
- The masks are perfect. Real masks are not.
- Categories hold only 3 to 8 validation pairs each, too few to rank them.
- An image-embedding score, a vision model and a person checking by eye have not been compared yet.
- Museum photographs and real AI edits are planned as separate sets and will be reported separately.
