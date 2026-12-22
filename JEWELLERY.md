# Fidelity 0.7 | Jewellery controls

Four public-domain photographs from The Metropolitan Museum of Art were each tested with four controlled variants. The automated region came from U²-NetP on the original. The publicly downloadable workflow artifact contains the source JPEGs, masks and outputs for seven days. The script can also rerun from a local cache. The museum does not endorse this project.

| Object | Unchanged | JPEG 90 | Colour scaling | Shift right 1 px |
|---|---:|---:|---:|---:|
| [Brooch 104865](https://www.metmuseum.org/art/collection/search/104865) | 0% | 4.93% | 98.01% | 53.04% |
| [Gold earrings 250672](https://www.metmuseum.org/art/collection/search/250672) | 0% | 0.57% | 99.89% | 28.38% |
| [Brooch 465119](https://www.metmuseum.org/art/collection/search/465119) | 0% | 1.49% | 93.56% | 28.75% |
| [Ring brooch 479780](https://www.metmuseum.org/art/collection/search/479780) | 0% | 0.78% | 95.36% | 16.37% |

Each cell is the percentage of included pixels crossing the change threshold. Figures are rounded from the [baseline workflow](https://github.com/vivekiitb2708/generative-media-evaluation-benchmark/actions/runs/50986349951). The test uses RGB images up to 720 pixels per side, a JPEG quality setting of 90 without chroma subsampling, a controlled red and blue channel change, and a one-pixel horizontal translation with replicated edges.

All identity checks passed. Every JPEG re-encode went to review. Every colour variant failed. Every shift initially failed too. In 0.7, an exact horizontal or vertical one-pixel match across the overlap routes a flagged pair to REVIEW with a realignment warning. JSON preserves raw_verdict and shift_xy in candidate coordinates. No pixels are corrected and no result is automatically approved. Recompression plus motion, rotations and subpixel shifts can still cause false alarms.

Check the masks visually. The ring brooch illustrates a limitation: part of the central opening is included. A background change in that area may be misread as a change to the object. These four photos cannot establish customer accuracy. Run an independently labelled batch before making performance claims.

## Reproduce

Use Python 3.12 with the optional CPU dependencies. Choose a new output directory.

```bash
python -m pip install ".[segment]"
python jewellery_check.py -o runs/met01
python -m unittest -v
node test_catalogue.cjs
```

Inspect results.json and each mask. Source hashes are recorded there. Upstream images, encoder versions and model runtimes may change, so compare hashes and inspect differing results. To reuse prior originals, pass --cache with the folder containing the four numbered JPEGs.
