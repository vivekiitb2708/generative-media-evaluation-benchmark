# Product change benchmark

This test set asks one question: can a checker tell a harmless edit from a real product change?

**These are rendered illustrations, not photographs, client images or real AI edits. The figures below say nothing about accuracy on commercial work.**

## The checker handles most of these drawings, which is not the same as working on photographs

There are two sets. The first changes the product. The second leaves the product alone and adds things beside it.

### Changes to the product

Validation split: 8 products, 207 pairs. Ranges are 95% intervals.

| Method | Changes caught | False alarms | Precision | F1 | No answer |
|---|---|---|---|---|---|
| Version 0.14 and 0.13, command line | 99% (96% to 100%) | 3% (1% to 6%) | 96% (93% to 99%) | 98% (96% to 99%) | 2% (1% to 4%) |
| Version 0.12, command line | 96% (93% to 99%) | 0% (0% to 32%) | 100% (68% to 100%) | 98% (96% to 99%) | 2% (1% to 4%) |
| Version 0.11, command line | 90% (86% to 95%) | 8% (5% to 11%) | 90% (87% to 94%) | 90% (88% to 93%) | 2% (1% to 4%) |
| Version 0.10, and the browser today | 97% (93% to 99%) | 84% (68% to 96%) | 56% (50% to 62%) | 71% (66% to 76%) | 9% (8% to 9%) |
| Plain SSIM | 70% (61% to 78%) | 50% (45% to 54%) | 56% (50% to 61%) | 62% (55% to 68%) | 0% (0% to 32%) |
| Mean colour difference | 55% (42% to 69%) | 35% (31% to 41%) | 59% (51% to 65%) | 57% (47% to 67%) | 0% (0% to 32%) |
| Flag everything | 100% (68% to 100%) | 100% (68% to 100%) | 48% (45% to 49%) | 64% (62% to 66%) | 0% (0% to 32%) |

**Why false alarms rose from 0% to 3%.** Version 0.13 sends borderline colour to a person. On validation that flagged 3 of 96 harmless pairs, all of them permitted lighting or white-balance changes. These are not errors in the usual sense, but they do cost review time.

**Read the rates with care.** The pairs come from only 8 products. The permitted limits, 8% exposure and 3% white balance, were chosen to cover the limits written into this test set. A studio with stricter or looser rules would see different results.

Version 0.14 missed 1 of 8 invented parts and gave no answer for all 4 near-identical variants, which sends them to a person.

### Strict colour mode

Version 0.14 adds `--strict-colour` for clients who allow no colour change. The right answer then changes for three kinds of edit, so strict mode is reported separately instead of in the table above.

| Validation pairs | Sent to a person, default | Sent to a person, strict |
|---|---|---|
| Lighting | 2 of 8 | 7 of 8 |
| Exposure | 0 of 8 | 8 of 8 |
| Colour correction | 1 of 8 | 8 of 8 |
| Nine other harmless kinds | 0 of 72 | 0 of 72 |
| Product changes answered | 82 of 83 caught | 82 of 83 caught |

On development, strict mode flagged 33 of 36 colour and lighting edits and 3 of 108 other harmless pairs. The same 3 are flagged by default. Its lower limit is 0.7. Harmless saving, resizing and moving reached 0.60 on development and 0.68 on validation, so the margin is thin.

As a rough check on five real photographs, none of them jewellery, strict mode cleared all 40 harmless edits and flagged all 20 product changes. We made those edits ourselves.

### Things added beside the product

Validation split: 8 products, 112 scenes. An addition counts as caught only when a reported box is on it.

| Added | Missed | | Normal scenery | Wrongly flagged |
|---|---|---|---|---|
| Loose stone | 1 of 8 | | Soft and hard shadows | 0 of 16 |
| Extra jewellery | 1 of 8 | | Reflection | 0 of 8 |
| Prop | 1 of 8 | | Gradient, marble, wood, fabric | 0 of 32 |
| Text | 0 of 8 | | Blurred lights | 0 of 8 |
| Watermark | **4 of 8** | | Table edge | **4 of 8** |
| **All** | **18% (10% to 25%)** | | **All** | **6% (1% to 10%)** |

Development results were better, with 8% missed and 1% wrongly flagged, so the method fits the scenes it was built on more closely than new ones. One attempt to fix table edges, on freshly drawn development scenes, did not help and was dropped.

The median time was 0.18 seconds per pair for 480-pixel images. A 16-megapixel pair took 4 to 6 seconds and about 1.3 GB of memory on one Linux machine.

**How independent is this?** Limits were set on development products. Validation has now been looked at while building several versions, so it is no longer fresh. The locked test split has not been scored in either set.

**Tuning on drawings stops here.** The next evidence has to come from real jewellery photographs.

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
python -m benchmark.run_beside --split validation -o runs/beside.json
```

CI repeats the validation run and fails if any answer from the current checker changes. Results for earlier versions are kept in `results/` for comparison. An intended improvement must update the published results in the same pull request.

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
