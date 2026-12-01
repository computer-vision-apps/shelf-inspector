# Evaluation

How well Shelf Inspector finds products, gaps and possibly misplaced items on **real shelf photos**, how long it
takes, and where it fails. Synthetic results are kept apart at the end.

All numbers come from commands in this repository, run on 2026-11-30 and 2026-12-01 on Windows 11, AMD Ryzen 7
7840HS (8 cores), Python 3.13.15, onnxruntime 1.32.0. The models are zero-shot: nothing was trained on shelves.

## Summary

| Question | Data | Result |
| --- | --- | --- |
| Does it find products? | 120 held-out SKU-110K store photos, 17,567 labelled products | AP@0.5 **0.556** (accurate) / **0.498** (fast) |
| Does it find gaps? | 6 held-out Commons photos, 35 labelled gaps | precision 0.44, recall 0.66, F1 **0.52** (fast) |
| Does it spot misplaced products? | 130 held-out product crops from 2 Commons photos | 80 % of flags right, 22 % of misplaced items flagged; best category right 37 % of the time |
| How fast? | 20 SKU-110K test photos (8.2 MP on average), 8 threads | **4.0 s** median per photo (fast), **16.0 s** (accurate) |
| How long does a person take to review? | — | Not measured: needs a person (see the open tasks in the README) |

The gap and misplaced test sets are small and their labels were drafted by the coding agent; treat those two rows
as indicative until a person has checked the labels.

## How the numbers were produced

- **Frozen splits.** 40 SKU-110K validation photos and 120 test photos were drawn once with seed 20261130
  ([`sku110k-eval.json`](../data/datasets/sku110k-eval.json)). Of the 8 labelled Commons gap photos, 2 are for
  tuning and 6 for testing ([`commons-gaps-v1.json`](../data/annotations/commons-gaps-v1.json)). Category matching
  tunes on crops from 2 photos and tests on crops from 2 others.
- **Settings are chosen on tuning data only** and saved before the test run:
  [`detector-settings.json`](../data/detector-settings.json), [`gap-settings.json`](../data/gap-settings.json),
  [`matching-settings.json`](../data/matching-settings.json). Two exceptions are recorded below and kept visible.
- **Product boxes:** a detection counts if its IoU with an unmatched labelled product is at least 0.5. AP is the
  COCO 101-point average precision; precision, recall and false positives per image are at the frozen threshold.
- **Gaps:** the main rule is *centre-in-gap* (a predicted gap is right when its centre lies inside a labelled gap;
  each labelled gap counts once for recall). The stricter one-to-one IoU ≥ 0.3 rule is also reported. Predictions
  centred in an ignore region are dropped.
- **Misplaced products:** each held-out crop is tested once against its true category (a flag there is a false
  alarm) and once against one other category (a flag there is correct).

## Products (SKU-110K)

Test, 120 photos ([`products-sku110k-test.json`](../data/results/products-sku110k-test.json)):

| Profile | AP@0.5 | Threshold | Precision | Recall | False positives per photo |
| --- | --- | --- | --- | --- | --- |
| Accurate: 2 × 2 tiles | **0.556** | 0.21 | 0.607 | 0.585 | 55.5 |
| Fast: one pass | **0.498** | 0.16 | 0.472 | 0.657 | 107.6 |

Validation, 40 photos (choosing the settings). The score combines the "product" prompt with OWLv2's objectness:

| Tiles | Score | Drop boxes that contain others | AP@0.5 |
| --- | --- | --- | --- |
| 1 | prompt | no | 0.410 |
| 1 | objectness | no | 0.464 |
| 1 | mean of both | no | **0.473** → fast profile |
| 2 × 2 | mean of both | no | **0.513** → accurate profile |
| 2 × 2 | mean of both | yes | 0.098 |

Dropping boxes that contain the centres of other boxes was meant to remove whole-shelf boxes, but on dense shelves
a slightly large product box contains its neighbours' centres too, so it removed real products. It is off.

The brightness and logistic baselines cannot be scored here: they do not output product boxes.

## Gaps (Commons photos)

Test, 6 photos, 35 labelled gaps ([`gaps-commons-test.json`](../data/results/gaps-commons-test.json)):

| Method | Precision | Recall | F1 | IoU ≥ 0.3 precision / recall | False gaps per photo |
| --- | --- | --- | --- | --- | --- |
| Brightness grid (the fixture rule on a 16 × 12 grid) | 0.375 | 0.171 | 0.235 | 0.25 / 0.11 | 1.7 |
| Zero-shot, accurate profile | 0.361 | 0.629 | 0.459 | 0.22 / 0.60 | 10.3 |
| Zero-shot, fast profile | **0.436** | **0.657** | **0.524** | 0.26 / 0.57 | 7.3 |
| Appearance classifier (logistic) | not applicable: it only scores the fixed three-facing layout | | | | |

The detector-based pipeline finds almost four times as many real gaps as the brightness rule, at the cost of more
false candidates. The one-pass profile does better than tiling here: tiles find more small boxes, including price
tags and shelf-edge fragments, which create extra rows and therefore extra false gaps.

**A test run that came first.** The test photos were first scored with rows grouped by box centre (fast profile:
precision 0.463, recall 0.629, F1 0.533). A screenshot of the test photo `nj-jars.jpg` then showed its six shelves
split into 15 rows, which led to the bottom-edge grouping. That option was chosen on the tuning photos, and the test
set was scored once more (the table above). Both runs are in the results file; the change made no real difference on
test.

## Possibly misplaced products (Commons crops)

130 held-out crops (pantry 82, snacks 34, household 14); 40 reference crops per category
([`matching-commons-test.json`](../data/results/matching-commons-test.json)):

| Operating point | Margin | Flags that are right | Misplaced items flagged | False flags on correctly placed items |
| --- | --- | --- | --- | --- |
| Best F1 on tuning crops | 0.00 | 0.56 | 0.80 | 0.63 |
| **App default:** tuning false-flag rate ≤ 10 % | 0.14 | **0.80** | **0.22** | **0.05** |

The best-matching category was right for 37 % of crops (household 79 %, snacks 47 %, pantry 26 %). The pantry
references are spices and honey while the test pantry crops are pasta bags: one broad word covers very different
packages. The app uses the quieter operating point so a reviewer is not buried in flags. It was chosen on the tuning
crops after the best-F1 point had been scored on test; both are reported.

## Latency

Detection path only (tiling, preprocessing, ONNX passes, filtering; no JPEG decoding), 20 test photos, idle machine
([`latency.json`](../data/results/latency.json)):

| Profile | 8 threads: median / 95th percentile | 2 threads: median / 95th percentile |
| --- | --- | --- |
| Fast: one pass | 4.0 / 4.5 s | 9.6 / 9.9 s |
| Accurate: 2 × 2 tiles | 16.0 / 16.2 s | not measured |

Inside the demo container (2 CPUs, 2 threads, fast profile), a full inspection of the 1,920 × 2,071 Tesco sample with
the demo planogram, including embedding 162 product crops, took 41.6 s ([deploy.md](deploy.md#measured-needs)).

## Failure gallery

Real photos where the pipeline goes wrong. Red: labelled gaps. Yellow: predicted gaps with scores. Green: detected
products. Blue: ignore regions. Rendered by `python -m tools.failure_gallery`.

| | |
| --- | --- |
| ![Tilt](evidence/failures/tilt.jpg) | **Tilt.** The aisle recedes steeply, so few pasta bags are found, rows run together and the predicted gaps cut across the bare baskets instead of following each shelf. |
| ![Shelf edge](evidence/failures/shelf-edge.jpg) | **Shelf edges.** Price tags are boxed as products and form thin rows of their own, which adds narrow false gaps along the shelf edge. The bare stretch at the left is found. |
| ![Occlusion](evidence/failures/occlusion.jpg) | **Occlusion.** A hanging display in front of the bay splits the bare shelves behind it, and its own packs are boxed as products. |
| ![Bare bay](evidence/failures/bare-bay.jpg) | **Bare bay.** With no products on the shelves, rows come only from price tags and the empty-shelf prompt, so the lowest bare shelf is missed. |
| ![Similar packaging](evidence/failures/similar-packaging.jpg) | **Similar packaging.** With the demo layout, paper towels on the shelf marked for drinks are rightly flagged (green), but a few colourful Easter-egg boxes are flagged as drinks or household (red). |

Glare on a real photo is not in the labelled set yet; the [photo protocol](photo-protocol.md) asks for glare shots.

Photos: Wikimedia Commons (BlueBreezeWiki, CC BY-SA 3.0; Dan Keck, CC0; Philafrenzy, CC BY-SA 4.0; GoToVan, CC BY
2.0). The rendered panels keep each photo's licence; see the [dataset register](dataset-register.md).

## Trained detector

Not trained yet. The fine-tuning script and the Kaggle/Colab notebook are ready
([`notebooks/train_rtdetr_sku110k.ipynb`](../notebooks/train_rtdetr_sku110k.ipynb)); a two-step CPU smoke run
checked the data loading, the loss, the ONNX export and the export check (largest logit difference from PyTorch
1.1e-4). Results will appear here after a GPU run: `python -m tools.evaluate_products trained --model …` scores it
on the same frozen subsets.

## Synthetic fixtures (not real-world accuracy)

The first version of the app worked on procedurally drawn three-facing shelves. These results describe those
drawings only ([`evaluation-v1.json`](../data/evaluation-v1.json)):

| Detector | Gap precision | Gap recall | False alarms / missed gaps | Time (median / 95th percentile, 1 thread) |
| --- | --- | --- | --- | --- |
| Brightness baseline | 0.786 | 0.846 | 3 / 2 | 4.0 / 5.4 ms |
| Appearance classifier (logistic, 5 features) | 0.800 | 0.923 | 3 / 1 | 5.8 / 7.0 ms |

9 held-out scenes, 27 facings. On one extra two-row synthetic shelf both found its 2 gaps with no false alarms.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m tools.fetch_sku110k                      # 12.2 GB, resumable
.\.venv\Scripts\python.exe -m tools.export_models                      # needs the model-export lock
.\.venv\Scripts\python.exe -m tools.evaluate_products collect --split val --tiles 1
.\.venv\Scripts\python.exe -m tools.evaluate_products collect --split val --tiles 2
.\.venv\Scripts\python.exe -m tools.evaluate_products tune
.\.venv\Scripts\python.exe -m tools.evaluate_products collect --split test --tiles 1
.\.venv\Scripts\python.exe -m tools.evaluate_products collect --split test --tiles 2
.\.venv\Scripts\python.exe -m tools.evaluate_products report
.\.venv\Scripts\python.exe -m tools.evaluate_products latency --threads 8
.\.venv\Scripts\python.exe -m tools.evaluate_gaps collect
.\.venv\Scripts\python.exe -m tools.evaluate_gaps tune
.\.venv\Scripts\python.exe -m tools.evaluate_gaps report
.\.venv\Scripts\python.exe -m tools.build_gallery
.\.venv\Scripts\python.exe -m tools.evaluate_matching tune
.\.venv\Scripts\python.exe -m tools.evaluate_matching report
.\.venv\Scripts\python.exe -m tools.failure_gallery
```

Collecting the 120 test photos with 2 × 2 tiles takes about 35 minutes on the CPU above.
