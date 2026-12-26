# GenMediaBench

[![Tests](https://github.com/vivekiitb2708/generative-media-evaluation-benchmark/actions/workflows/tests.yml/badge.svg)](https://github.com/vivekiitb2708/generative-media-evaluation-benchmark/actions/workflows/tests.yml)

## Fidelity 0.14 · Five-pair pilot

Open **Batch audit → Sample batch** to review five synthetic jewellery comparisons. Look for a missing stone, a colour change, a background edit, an unchanged control and two missing stones. Inspect each mask before recording a decision.

For a studio trial, select five aligned pairs with matching filename stems. Include an unchanged control and examples of routine edits and known defects. Ask a second reviewer to document expected outcomes independently before comparing results. Use **Download counts only** for the initial discussion. The text file omits names, titles, photos, notes and identifiers. Review the counts before sharing. PDF and JSON exports remain private working files.

An error needs a rerun. An escalation records a decision but still needs follow-up. A completed review does not mean every photo is approved. Disagreements are investigation prompts. Five selected pairs cannot establish accuracy.

### How well does it work?

It helps your team catch product changes before publishing. It does not replace a person's review.

On rendered test images, the command line caught 99% of product changes and flagged 3% of harmless edits. It missed 18% of things added beside the product, mostly faint watermarks. These are drawings that we made ourselves, not client photos, so expect worse results on real work. The browser page still uses the version 0.10 checks and flags most harmless edits. [See the benchmark and its limits](benchmark/README.md).

### Jewellery audit

[Read the 16 controlled comparisons](JEWELLERY.md) · [Illustrated PDF](Jewellery-Study.pdf) · [Run the checks](.github/workflows/jewellery.yml)

A one-pixel offset triggered a raw failure on all four museum photographs. The browser and Python evaluator now identify exact horizontal or vertical one-pixel shifts on flagged images and request realignment. The score and original flag remain available in JSON. The pilot form prepares an email locally. Nothing is submitted automatically.

## Browser AI
 
Choose **Try AI on a cup photo** for a real-photo control. For the browser model, [build the assets and serve locally](SEGMENTATION.md#browser-inference-in-v06). The source checkout alone does not contain model weights.

Prepare product masks locally with **gmb-mask**, inspect them, then load the PNGs into the browser batch reviewer. The optional Python model runs on CPU. Browser users can now select AI in both single and batch mode. Use the guided mask and regular comparison offline.

[Setup and photo check](SEGMENTATION.md) · [Automated tests](https://github.com/vivekiitb2708/generative-media-evaluation-benchmark/actions/workflows/tests.yml)

## Catalogue review

Download the repository, extract it, then open **index.html** with **catalogue.js** beside it. Choose **Batch audit → Sample batch**. Compare originals, edits, change maps and masks. Record decisions and short notes, then export a PDF or machine-readable JSON. No account or server is required.

- **Batch** — choose up to 100 PNG or JPEG pairs in separate groups. Use case-sensitive matching names before the extension. Optional masks match the same way. Duplicate or unmatched names stop the run. Invalid image pairs appear as unscored errors. Limit each file to 12 MB and 2 megapixels. Use smaller batches on memory-constrained devices.
- **Guided masks** — choose **Check my images**, add the original, then **Train a mask**. Mark different foreground and background colours and preview. The local nearest-neighbour classifier uses quantized RGB and can confuse shared colours. Save the mask with the original stem for batch use. No pretrained network is used.
- **Reports** — export before changing inputs, restarting or closing the tab. PDF pages contain previews and rasterized text. JSON preserves metrics and review notes without embedding photos. Neither format is anonymized.
- **Validation** — before viewing flags, have an independent reviewer record a JSON object mapping each SKU stem to "ok" or "defect". Run `python validate_batch.py batch.json labels.json` with the saved batch and those labels. REVIEW and CHANGED count as flags. INCONCLUSIVE and ERROR reduce coverage and are excluded from recall and false alarm rates. Undefined rates are null. The bundled demo-labels.json is only for the synthetic web sample. No commercial accuracy is established.

Run every regression suite with one command. It needs Node 20+ and FFmpeg, and stops if either is missing. One test is expected to fail because it records a [known limitation](KNOWN_LIMITATIONS.md).

```bash
python -m pip install . -c constraints-test.txt
python run_tests.py
```

## Single-image review

Open **index.html** locally from a downloaded copy of this repository. Try three synthetic jewellery edits or choose **Check my images**. Drop an aligned pair of PNGs or JPEGs, verify the product mask, inspect the change map and export an HTML or JSON audit. No uploads or API keys. The pilot enquiry opens an email draft without attaching images.

Auto mode uses original alpha or estimates the backdrop using the median border colour. It removes edge-connected pixels within 30 RGB units of that colour and rejects borders with less than 75% agreement. Supply a mask for complex backgrounds. Browser canvas decoding and edge antialiasing can slightly change readings. The synthetic web examples use different artwork from the CLI fixtures.

## CLI · Product fidelity audits

Did a background edit change the jewellery itself? Run `python -m pip install .` followed by `gmb-fidelity --demo -o runs/sample`. Open `runs/sample/audit.html` to compare originals, edits and change maps. The demo includes three synthetic controls. The thresholds need validation on real photos.

[Run a catalogue audit and interpret the flags](FIDELITY.md) · [Sample JSON](fidelity-example.json)

## Signal explorer

**How much did a generated or processed output change from a known target?** Compare aligned images, short video clips and PCM audio. Inspect individual errors in an offline dashboard or consume JSON in a regression test.

[Signal explorer source](signals.html) · [Example report](example.json) · [Metrics](#metrics) · [Limitations](#limitations)

## Try it in two minutes

Download the repository and open **signals.html** in your browser. Switch between Image, Video and Audio to explore nine synthetic comparisons. Use **Open JSON** to inspect a local report. Files stay in your browser.

For the CLI, use Python 3.10+ with FFmpeg and ffprobe on PATH. Run from the repository root.

```bash
python -m pip install .
genmediabench --demo runs/first -o report.json
python -m unittest -v
```

Use a fresh demo directory each time. The command synthesizes a checker pattern, a moving lossless clip and a 440 Hz tone, then produces mild and severe perturbations. Open report.json in the viewer.

| Control | Diagnostic | Identical | Mild | Severe |
|---|---|---:|---:|---:|
| Checker noise | Pixel MAE | 0 | 0.03137 | 0.12549 |
| Exposure flicker | Temporal error | 0 | 0.06275 | 0.25098 |
| Tone gain | Sample RMSE | 0 | 0.17263 | 0.49405 |

The severe clip alternates between +32 and −32 RGB levels. The expected temporal error is 64/255. The tests check this calculation independently of the saved report.

## Evaluate your own outputs

Save a JSON array as pairs.json. Use the same case ID for variants of one target. Paths resolve relative to the manifest. Each combination of ID, variant and kind must be unique.

```json
[
  {"id":"scene-01","kind":"image","variant":"baseline","reference":"target.png","candidate":"before.png"},
  {"id":"scene-01","kind":"image","variant":"new","reference":"target.png","candidate":"after.png"}
]
```

Run `genmediabench --manifest pairs.json -o results.json`. Choose a new output filename to avoid overwriting earlier reports. The viewer accepts gmb/1 JSON up to 5 MB and 10,000 rows. Record the model version, seed, prompt, preprocessing and decoder version alongside each experiment.

## Metrics

| Kind | Field | Calculation |
|---|---|---|
| image, video | pixel_mae | Mean absolute RGB error after dividing 8-bit channels by 255 |
| image | edge_error | Average of mean absolute first differences of RGB error across each available spatial axis |
| video | temporal_error | Mean absolute first difference of RGB error across frames |
| audio | sample_rmse | Root mean squared sample error after dividing PCM16 by 32768 |
| audio | rail_fraction | Fraction of candidate samples equal to −32768 or 32767 |

A lower difference indicates closer alignment. A rail hit can occur without clipping. Compare like cases within each metric. Chart scales are independent.

## Limitations

- **Scope.** Synthetic controls validate the calculations. No model leaderboard, prompt adherence scores, perceptual validation or human preference study is included.
- **Alignment.** Match dimensions, frame counts, channel counts and rates before evaluation. Use constant frame rates and at least two frames. Start times and timestamps are unchecked. A one-frame shift can dominate the error.
- **Formats.** Use opaque RGB stills, short clips with a single video stream and PCM16 WAV. Images use stored orientation and RGB conversion. Video ignores audio and rotation metadata. Audio runs separately.
- **Resources.** Use trusted local manifests and small files. Clips decode fully into memory as floating-point arrays. A 10-second 1080p clip at 30 fps takes about 15 GB per RGB array before intermediates.
- **Reproducibility.** CI checks the included lossless fixtures. Decoder and color conversion differences may affect other formats.

## Licence

The code is available under the [Apache License 2.0](LICENSE). Third-party models, runtimes and photographs keep their own terms. See [NOTICE](NOTICE).

## Project

Independent AI-assisted portfolio project by [Vivek Kumar Verma](https://github.com/vivekiitb2708). Version 0.14.0 focuses on reproducible reference checks. Planned extensions include blinded pairwise reviews and a separately validated prompt-alignment protocol.

## Pilot setup

The default build prepares enquiries only. After agreeing scope and terms, the operator can enable a hosted checkout by setting the first argument of `configurePilot` in pilot.js to a verified live Stripe Payment Link or PayPal hosted payment URL. Check the merchant, US$99 one-time amount, currency and refund terms before enabling. Never include keys or private customer data. URL checks only restrict the destination. The checkbox is a reminder, not access control. Confirm payment directly in the provider dashboard before starting work.

The browser workflow captures 45 demo frames from controlled examples in the short-lived `demo-frames` artifact. For a hosted copy, place the captioned Fidelity-Demo.mp4 alongside index.html and set the second argument to true. The video loads on demand. Keep prospect records outside the site and repository.
