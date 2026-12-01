# Shelf Inspector

[![CI](https://github.com/computer-vision-apps/shelf-inspector/actions/workflows/ci.yml/badge.svg)](https://github.com/computer-vision-apps/shelf-inspector/actions/workflows/ci.yml)

Finds possible empty spots and misplaced products in a photo of a store shelf, then lets a person confirm or correct
each finding.

![A real shelf photo going through product detection, gap finding and review](docs/media/demo.gif)

*A vitamin shelf from Wikimedia Commons: detected products (blue), possible gaps (yellow) and a saved review.*

Runs in a desktop browser on Windows, macOS or Linux (tested in Microsoft Edge on Windows 11 and in Chromium in CI).
Version 0.2.0. There are no releases or downloads; you run it from source or as a container.

## What you can do

- **Check a shelf photo** for gaps: the app finds the products, groups them into shelf rows and marks wide empty
  spaces, each with a score and the reason it might be wrong.
- **Straighten a tilted shelf** by marking its four corners; findings are drawn back on the original photo.
- **Review every finding**: accept, reject or correct it with a reason. Each decision is a new version that
  survives reloads.
- **Compare a planogram** with the shelf and see products that look like they belong somewhere else.
- **Compare before and after** photos of the same shelf.
- **Export** the findings and your reviews as JSON, and delete an inspection at any time.

## Quick start

You need Python 3.13 and Node.js 22. From a clone, in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend/requirements-dev.lock.txt
npm ci
npm run build
npm run serve
```

Open <http://127.0.0.1:8030/>. The synthetic test shelves work straight away. For real photos, export the two
pretrained models once (downloads about 700 MB of weights from Hugging Face; Windows lock file):

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend/requirements-models.lock.txt
.\.venv\Scripts\python.exe -m tools.export_models
```

Restart `npm run serve`, choose **Real photo · vitamin shelves with gaps** and select **Run inspection**. On Linux
or macOS use `.venv/bin/python`, and install PyTorch's CPU build before the model lock. The public demo runs as a
container: see [deploy.md](docs/deploy.md). Demo link: not deployed yet.

## How it works

```mermaid
flowchart LR
    A[Shelf photo] --> B[Straighten marked region]
    B --> C[OWLv2 product detector on CPU]
    C --> D[Rows by bottom edge]
    D --> E[Wide spaces become gap candidates]
    C --> F[DINOv2 crop embeddings]
    F --> G[Compare with planogram category]
    E --> H[Findings you review]
    G --> H
```

OWLv2, an open-vocabulary detector, looks for "a product on a store shelf" without being trained on shelves; it
runs as an ONNX model on the CPU, on the whole photo or on 2 × 2 overlapping tiles. Products are grouped into shelf
rows by their bottom edge, and a space wider than twice the row's typical product width becomes a gap candidate.
Each candidate is checked for glare, unboxed clutter and weak neighbouring detections, which become its reason for
doubt. With a planogram, each product crop is embedded with DINOv2 and compared with reference crops of each
category. Every finding waits for your review; nothing is counted as stock. Details:
[architecture](docs/architecture.md).

## Results

Measured 2026-11-30/12-01 on an AMD Ryzen 7 7840HS (8 threads), zero-shot models, frozen test sets
([full evaluation](docs/evaluation.md)):

| What | Data | Result |
| --- | --- | --- |
| Products found (AP@0.5) | 120 held-out SKU-110K store photos, 17,567 products | 0.556 with tiles, 0.498 one pass |
| Gaps found (F1, precision / recall) | 6 Commons photos, 35 labelled gaps | 0.52 (0.44 / 0.66), one pass |
| Gaps, classical brightness baseline | same | 0.24 (0.38 / 0.17) |
| Misplaced products (flags right / items caught) | 130 product crops from 2 Commons photos | 0.80 / 0.22 |
| Time per photo, one pass | 20 test photos, 8.2 MP | 4.0 s median |

## Limitations

- **Missed products look like gaps.** Rows of identical dark bottles, steep angles and hanging displays cause false
  gaps; price tags sometimes form thin rows of their own. See the [failure gallery](docs/evaluation.md#failure-gallery).
- **Category matching is weak.** With four broad categories and 40 reference crops each, the best category was right
  37 % of the time. It needs reference photos of your own products to be useful.
- **Small, partly agent-labelled test sets.** The gap and misplaced results use a handful of photos whose labels were
  drafted by the coding agent and still need a human check.
- **No trained detector yet.** Fine-tuning on SKU-110K is prepared but needs a GPU run; a model trained on SKU-110K
  is for non-commercial use only.
- **Slow on small machines.** About 40 s per photo with 2 threads in the demo container, which needs 3 GB of RAM.
- **Not a stock count.** A photo cannot show what is behind the front row or in the stockroom.

## Project layout

```
backend/      FastAPI service: api/, inspection/, vision/, store/, evaluation/ (offline only)
src/          React + TypeScript review UI
public/       In-app text (shelf-inspector.model.json)
data/         Sample photos, planograms, frozen splits, labels, settings and results
models/       manifest.json and prompt embeddings (the ONNX files are exported, not committed)
tools/        Downloads, model export, training, evaluation, failure gallery, lock files
notebooks/    Fine-tuning notebook for a free Kaggle or Colab GPU
tests/        pytest suites and Playwright browser journeys
exercises/    Exercises to solve yourself (no solutions included)
docs/         User guide, architecture, evaluation, deployment, learning pages
```

## Development and tests

```powershell
npm run check            # lint, types, unit tests with coverage, build, browser journeys
npm run test:py          # Python tests only (90 % branch coverage gate)
npm run test:browser     # Edge journeys; real-photo journeys run when the models are exported
.\.venv\Scripts\python.exe -m pytest -m exercise exercises   # your exercises
```

CI runs on every push and pull request: lint, types, tests with coverage, the build and the browser journeys
(Chromium, without models). Nothing is published from CI.

## Documentation

[User guide](docs/user-guide.md) · [Architecture](docs/architecture.md) · [Evaluation](docs/evaluation.md) ·
[Deploying the demo](docs/deploy.md) · [Dataset and model register](docs/dataset-register.md) ·
[Annotation guide](docs/annotation-guide.md) · [Taking your own photos](docs/photo-protocol.md) · Learning:
[IoU, NMS and mAP](docs/learning/iou-nms-map.md), [detectors](docs/learning/detectors.md),
[tiling](docs/learning/tiling.md), [dense shelves and gaps](docs/learning/dense-scenes.md),
[embeddings](docs/learning/embeddings.md), [dataset leakage](docs/learning/leakage.md) ·
[History of the first version](docs/history.md)

## License and credits

Code: [MIT](LICENSE). Models: OWLv2 (`google/owlv2-base-patch16-ensemble`) and DINOv2 (`facebook/dinov2-small`),
both Apache-2.0, exported locally and not redistributed in this repository. Evaluation data: SKU-110K (Goldman et
al., CVPR 2019), academic and non-commercial use, downloaded by a script and never redistributed. Sample photos:
12 Wikimedia Commons files under CC0, CC BY and CC BY-SA; authors and links are in the
[dataset register](docs/dataset-register.md). Product names and logos in the photos belong to their owners.
