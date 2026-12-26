# Test the checker on real studio pairs

Use this for before-and-after images that a studio has given written permission to test. Everything runs on your computer. The tool refuses to read or write inside a Git repository, so client images are not committed by accident.

## 1. Collect

Put all image files in one private folder. Fill in the record sheet, leave **Use (tester fills in)** empty, and download its Pairs tab as a CSV file. The tool needs these columns: Pair, What changed, Would the client accept it?, Product, Original file, Edited file, Use (tester fills in). Other columns are ignored.

## 2. Lock the final test

```bash
gmb-studio plan pairs.csv images -o private
```

The tool reports any problem in the sheet or files. It then sets aside whole products at random until the final test holds at least half the pairs. Do this once, before any pair is compared. It refuses to run again in the same folder.

## 3. Make masks

Originals with a background each need a mask, named after the original: `ring-01.jpg` needs `ring-01.png`. White is the product.

```bash
python -m pip install ".[segment]"
gmb-mask images/ring-01.jpg images/ring-02.jpg -o private/masks
```

Look at every mask before continuing. It must cover the whole product, including stones, prongs and clasps. If part of the product is left out, changes there are not checked, and added objects can be missed.

## 4. Work on the development half

```bash
gmb-studio check private --masks private/masks
```

This prints how many pairs the client would reject were missed, and how many the client would accept were flagged. Each run also saves a visual report and `summary.json`. Add `--strict-colour` if the client allows no colour change. Repeat as often as needed.

## 5. Open the final test once

```bash
gmb-studio check private --masks private/masks --open-final-test "Version 0.14, before the first pilot"
```

Every opening is recorded in `plan.json`. Only the first result is unseen evidence. The tool refuses to run if an image has changed since the plan was made.

## What the result can show

10 to 20 pairs show where the checker fails. They are too few for a percentage, so the tool gives counts only. Pairs marked Not sure are counted separately. A pair the client would accept but the checker flags is a false alarm for that client, even if the product did change.

Delete the images, masks and reports by the date agreed on the permission form. Reports contain copies of the images.
