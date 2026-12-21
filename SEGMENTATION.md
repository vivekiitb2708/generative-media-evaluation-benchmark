# Fidelity 0.5 · Pretrained product masks

Use a local Python step to prepare masks for the browser or CLI. This is useful for opaque catalogue originals with a textured backdrop. Images stay on the machine running the command. The optional dependency and initial model fetch need network access. Use Python 3.12 in a clean environment.

```bash
python -m pip install ".[segment]"
gmb-mask originals/A01.jpg originals/B02.png -o runs/masks
```

1. Use a fresh output folder. Supply only originals, with unique filename stems. Existing transparent cutouts use their alpha channels. Opaque images use [rembg U²-NetP](https://github.com/danielgatis/rembg) on CPU. One model session is shared per invocation.
2. Inspect the generated PNGs at full size. White denotes product. Confirm that fine edges, stones, clasps, logos and holes are correctly represented. Check masks.json for method and coverage. Failed predictions stop generation without publishing partial output. No fallback silently changes the evaluation region.
3. Open index.html with catalogue.js next to it. Select **Batch audit**, then supply original images, edited images and the generated PNG masks. Exclude masks.json. For a single comparison, use the optional mask field. The browser remains local and requires no model runtime.
4. If an outline is poor, replace the mask with a checked version. A missed feature inside a black area will be invisible to the comparator. The model selects salient objects and can include props or exclude part of a product. It cannot identify or count missing gemstones.

## Reproduce the photo check

```bash
python photo_check.py -o runs/model-check
python photo_check.py --manual -o runs/region-check
```

Both commands fetch the same [CC0 photograph by Rachel Michetti, courtesy of Pikolo Espresso Bar](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.coffee). A pinned SHA-256 checks the fixture. Pass --photo followed by a local copy of the original scikit-image v0.24.0 coffee.png to avoid fetching it. Inspect report/audit.html inside the selected output directory.

The model run checks mask coverage in two rectangles chosen inside the cup and on the table. At least 80% of the first and at most 20% of the second should be selected. These are sanity checks, not a full outline annotation. The manual run uses a fixed ellipse around the cup as a comparator control. The two regions differ.

| Manual region control | Changed pixels in mask | Decision |
|---|---:|---|
| Identical source | 0% | Pass |
| JPEG quality 95, 4:4:4 | 0.0032% | Pass |
| Coloured patch on table | 0% | Pass |
| Coloured patch inside cup | 2.5407% | Review |

JPEG readings may vary by encoder. These are four controlled variants of one real photograph. They cannot establish performance on real catalogue edits or jewellery. On pushes to main the photo job tests the model path and archives only this public fixture and its outputs for seven days. Keep private data out of the repository.

## Next validation batch

Collect permitted before/after pairs from different products. Include unchanged images, acceptable background edits and confirmed defects. Label independently before looking at flags. Keep all variants of a product in one split. Record missed products and incorrectly selected background areas separately from colour and structure errors. Use validate_batch.py on exported batch JSON and labels. Report coverage alongside false alarms and missed defects.

## Browser inference in v0.6

With Node 22, npm and Python 3.12 installed, run the following from the repository root in a clean checkout.

```bash
python prepare_web_model.py
python -m http.server 8000 --bind 127.0.0.1
```

Open http://127.0.0.1:8000/ and select **Try AI on a cup photo**. The source is a real CC0 photograph. The test applies a synthetic coloured patch. Inspect the mask and switch to the change map. The model estimates foreground only. The comparison rules make the decision.

For your own photos use **Check my images → AI · U²-NetP**, or enable AI in the batch controls. Explicit masks take priority, followed by alpha cutouts. Only opaque originals without masks go to the model. Failures are reported rather than silently changing the comparison region. The first inference fetches approximately 16 MB of same-origin assets. No customer files are sent to the server. The session is reused within the tab. Reload to release it. Use a recent browser with WebAssembly SIMD support.

The optional model bundle is excluded from Git. The asset builder stages ONNX Runtime Web 1.20.1, U²-NetP, the coffee sample, checksums and notices. Serve the entire web-assets directory alongside index.html, model.js and catalogue.js. Opening HTML through file:// supports the non-model tools only. Browser resizing differs from Pillow, so Python and browser boundaries and metrics may differ slightly. The browser integration test exercises an internal patch, a table patch, batch results, request methods and session reuse.
