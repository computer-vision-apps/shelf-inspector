# Evaluation

Shelf Inspector answers three questions: where products are visible, where there might be a gap and which
detected products look out of place. Each question uses its own labels.

## Products (SKU-110K)

The frozen split has 40 validation photos with 6,319 product boxes and 120 test photos with 17,567 boxes.
The dataset authors supplied the labels. A predicted box matches an unused labeled box at IoU ≥ 0.5.
The evaluator calculates 101-point average precision and reports precision and recall at the saved thresholds.

| Detector | AP@0.5 | Precision | Recall | Average false positives per photo |
| --- | --- | --- | --- | --- |
| OWLv2, 2 × 2 tiles | 0.5555 | 0.607 | 0.585 | 55.5 |
| OWLv2, one pass | 0.4976 | 0.472 | 0.657 | 107.6 |

Replayed with `tools.evaluate_products report` from saved detections on December 3, 2026 (Windows 11, Ryzen 7
7840HS, Python 3.13.15). The [saved report](../data/results/products-sku110k-test.json) records the raw counts,
model and dataset hashes. SKU-110K images stay private and are used for academic, noncommercial evaluation.

## Gaps (Commons photos)

These are **exploratory** results. After the first run, inspecting `nj-jars.jpg` showed that box-centre grouping
split its six shelves into 15 rows. The bottom-edge method came from that observation and was then selected on
the two tuning photos. Replaying the same six photos measures the revised method on data seen during development.
Both runs and the untuned brightness baseline remain available.

The six photos have 35 draft gap boxes drawn from gridded views. A predicted box counts for precision when its
centre is inside a gap. Recall counts each labeled gap once. Boxes centred in an ignore region are removed.
The [archived report](../data/results/gaps-commons-test.json) also includes one-to-one IoU ≥ 0.3 results.

| Method | Precision | Recall | F1 |
| --- | --- | --- | --- |
| Brightness grid | 6/16 (0.375) | 6/35 (0.171) | 0.235 |
| OWLv2, tiles, bottom edges | 35/97 (0.361) | 22/35 (0.629) | 0.459 |
| OWLv2, one pass, bottom edges | 34/78 (0.436) | 23/35 (0.657) | 0.524 |
| OWLv2, one pass, original box centres | 31/67 (0.463) | 22/35 (0.629) | 0.533 |

The first three rows were replayed December 3 with `tools.evaluate_gaps report` on Windows 11, Ryzen 7 7840HS.
The original centre-based row comes from the December 1 run preserved under `earlier_run`. The fixed-facing
appearance classifier cannot score free-form shelves. Independent gap accuracy is unmeasured. The
[photo protocol](photo-protocol.md) describes a store-distinct holdout for new photos.

A separate **private SKU-110K gap holdout** now reserves 24 previously unscored publisher-test photos from 2,816
eligible IDs. The selection used seed 20261203 and excluded the frozen product subset and local cached
detections. The photos were hashed without viewing them or running the detector. Gap labels are pending.
Store and bay identifiers are unavailable, and the set favours dense shelves. Use it for academic gap analysis
alongside a separately sourced holdout with known bays. The [freeze record](evidence/checks.md#evaluation-replays)
records the command and manifest hash.

## Constructed placement mismatches

The program assigned crop categories using location rules. It compared each of 130 crops with its assigned
category and one deliberately different category, for 260 comparisons from two Commons photos. The Tesco photo
also supplied household reference crops. The gallery contains 40 reference crops per category.

| Setting | True flags | False flags | Missed constructed mismatches | Quiet matching slots | Precision / recall |
| --- | --- | --- | --- | --- | --- |
| Best tuning F1, margin 0.00 | 104 | 82 | 26 | 48 | 104/186 (0.559) / 104/130 (0.800) |
| App default, margin 0.14 | 28 | 7 | 102 | 123 | 28/35 (0.800) / 28/130 (0.215) |

Replayed December 3 with `tools.evaluate_matching report` on Windows 11, Ryzen 7 7840HS. All pairs use a
gallery category, so the replay reports zero abstentions. Top category matched the program label in 48/130 crops
(21/82 pantry, 16/34 snacks, 11/14 household). The default margin was selected using tuning crops after the
best-F1 test run. Independent accuracy on naturally misplaced products is unmeasured. See the
[annotation guide](annotation-guide.md#independent-placement-labels) to record real violations and compliant facings.

## Latency

The [archived benchmark](../data/results/latency.json) timed model inference and candidate filtering on 20
SKU-110K test photos averaging 8.2 MP. Windows 11, Ryzen 7 7840HS, December 1, 2026.
The command was `python -m tools.evaluate_products latency --threads 8` (and `--threads 2`).
Those timings are historical. The December 3 replay used cached candidate boxes.

| Detector | 8 threads, p50 / p95 | 2 threads, p50 / p95 |
| --- | --- | --- |
| One pass | 4.02 / 4.45 s | 9.64 / 9.86 s |
| 2 × 2 tiles | 15.99 / 16.15 s | Unmeasured |

See [the container measurement](deploy.md#measured-needs) for decode, model loading, gap and placement checks,
and storage together. Review time with a person and trained RT-DETR accuracy are unmeasured.

## Failure gallery

Red boxes show draft gaps, yellow boxes show proposed gaps, green boxes show products and blue boxes show areas
excluded from scoring.

| Photo | What to look for |
| --- | --- |
| ![Tilt](evidence/failures/tilt.jpg) | The shelf recedes sharply. Missed pasta bags make the rows and gap outlines run together. |
| ![Shelf edge](evidence/failures/shelf-edge.jpg) | Price tags form false rows with narrow gap flags along the shelf edge. |
| ![Occlusion](evidence/failures/occlusion.jpg) | A hanging display blocks the shelf and splits its gaps. |
| ![Bare bay](evidence/failures/bare-bay.jpg) | The detector misses the lowest bare shelf. |
| ![Similar packaging](evidence/failures/similar-packaging.jpg) | The invented layout exposes sensible flags on paper towels and false flags on colourful Easter eggs. |

Photos and derivatives retain their [Commons attribution and licences](dataset-register.md#wikimedia-commons-photos).

## Synthetic fixtures

On nine drawn test scenes (27 facings), the untouched brightness baseline found 11/13 gaps with three false
alarms. The appearance classifier found 12/13 with three false alarms. The
[saved fixture report](../data/evaluation-v1.json) comes from `python -m tools.evaluate`. The Python suite checks
the synthetic glare failure. These fixtures measure behaviour under controlled conditions.

## Reproduce the saved-candidate scores

From the project root after setup. The first two commands need the existing local candidate cache. The first
also needs the hashed SKU-110K release. Keep future reports outside the archived files.

```powershell
.\.venv\Scripts\python.exe -m tools.evaluate_products report --output .local/products-replay.json
.\.venv\Scripts\python.exe -m tools.evaluate_gaps report --output .local/gaps-replay.json
.\.venv\Scripts\python.exe -m tools.evaluate_matching report --output .local/matching-replay.json
```

The private cache can be created with the fetch and collection commands described by the product and gap
tools. A new full collection and training run were not tested on December 3.
