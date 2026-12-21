# Shelf Inspector

[![CI on the published v3 fixes branch](https://github.com/computer-vision-apps/shelf-inspector/actions/workflows/ci.yml/badge.svg?branch=v3%2Ffixes)](https://github.com/computer-vision-apps/shelf-inspector/actions/workflows/ci.yml?query=branch%3Av3%2Ffixes)

Review product detections, possible gaps and placement flags in photos of a store shelf.

![Shelf Inspector highlighting products and possible gaps in a real photo](docs/media/demo.gif)

*Vitamin shelves photographed by Jedimentat44, CC BY 2.0. The animation adds product boxes, gap outlines and a review.*
[Original photo and licence](docs/dataset-register.md#wikimedia-commons-photos).

Version 0.2.0 runs in a browser. Use the source checkout or build the [Linux demo container](docs/deploy.md).

## What you can do

- **Check a shelf photo** for products and empty spots that deserve a closer look.
- **Straighten a shelf** by marking its four corners and see the outlines on the original photo.
- **Review a finding** by accepting, rejecting or correcting it. Your decisions survive a reload.
- **Compare with a planogram** to see products that resemble a different category.
- **Compare two photos** taken before and after restocking.
- **Export findings as JSON** or delete an inspection from the browser.

## Quick start

The published 0.2.0 source is on [`v3/fixes`](https://github.com/computer-vision-apps/shelf-inspector/tree/v3/fixes).
You need Python 3.13 x64 and Node.js 22.12 or later in the 22 series. For a fresh checkout in PowerShell:

```powershell
git clone --branch v3/fixes https://github.com/computer-vision-apps/shelf-inspector.git
Set-Location shelf-inspector
```

From the project folder:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r backend/requirements-dev.lock.txt
npm ci --no-audit --no-fund
npm run build
npm run serve
```

Open <http://127.0.0.1:8030/> and select **Run inspection** to try the synthetic glare sample. To check real
photos, use the opt-in [model export and checksum verification](docs/deploy.md#export-the-models), then restart the
server. Use **Check model availability again** to retry with the selected photo. The fixed three-facing layout is
available for synthetic examples and uploads explicitly aligned to that layout.

Your permission and alignment ticks belong to the photos you chose. Replacing, adding or removing a photo clears the
permission tick, a successful run empties the form, and changing the image source discards the chosen photos. A
refused run keeps them. If the shelf options or the saved list cannot be loaded, each has its own retry button.
You can open a saved inspection while the shelf options load or recover.

The source build is reachable only from your computer. Local previews expire after 24 hours and records and reviews
after 30 days. The public-demo configuration uses 30 minutes for both. Delete an inspection to remove it sooner.

## How it works

```mermaid
flowchart LR
    Photo[Shelf photo] --> Region[Straighten marked region]
    Region --> Detector[OWLv2 detects products]
    Detector --> Rows[Group products into rows]
    Rows --> Gaps[Mark wide gaps]
    Detector --> Match[DINOv2 compares crop categories]
    Gaps --> Review[Review and export]
    Match --> Review
```

OWLv2 looks for product shapes using text prompts. Shelf Inspector groups the boxes by their bottom edge and
checks wide spaces for glare or texture. With a planogram, DINOv2 compares each crop with examples of the expected
category. The app saves your decisions and draws each finding back onto the photo you supplied.

## Results

Windows 11, Ryzen 7 7840HS CPU. Existing candidate boxes and embeddings were rescored on December 3, 2026.
The [evaluation](docs/evaluation.md) lists commands, counts and label sources.
Product-box AP measures alignment with product boxes. Gap findings have their own draft labels and scoring protocol.

| What was measured | Data | Result |
| --- | --- | --- |
| Product-box detection, AP@0.5 | 120 frozen SKU-110K test photos, 17,567 labeled boxes | 0.556 tiled, 0.498 single pass |
| Gap detection, exploratory | 6 Commons photos, 35 draft gaps | F1 0.524 single pass, 0.235 brightness baseline |
| Constructed placement mismatch | 130 crops from 2 Commons photos, 130 matching and 130 wrong-category comparisons | Precision 28/35 (0.80), recall 28/130 (0.215) |
| Independent gap and placement accuracy | Fresh photos and blind labels pending | Unmeasured |

## Limitations

- The gap algorithm changed after a test photo was inspected. The exploratory gap scores describe those six pictures.
- The placement comparison deliberately swapped the expected category and reused one reference photo. The gallery
  covers four broad categories. Use flags to decide what to review on the shelf.
- Glare, steep angles, missing product detections and obstructions can create false gaps. The app checks photos,
  so it cannot tell you how much stock is behind a facing.
- The interface was checked on Windows Edge and at 320 CSS pixels. Physical phones and screen readers remain untested.

## Project layout

| Where | What you will find |
| --- | --- |
| `src/`, `public/` | React review screen and its text |
| `backend/` | FastAPI, CPU inference and SQLite storage |
| `data/`, `models/` | Photos, settings, archived scores and model checksums |
| `tests/`, `tools/`, `exercises/` | Verification, evaluation tools and unsolved exercises |

## Development and tests

```powershell
npm run check
npm run test:browser
```

The default browser suite runs without ONNX files. For the real-photo browser suite, set `SHELF_TEST_MODELS=1`
and point `SHELF_MODEL_DIR` at the [verified model bundle](docs/deploy.md#export-the-models) for that run.
The [architecture check record](docs/architecture.md#appendix-b-check-record) lists both profiles and links to earlier
GitHub job results.

## Documentation

[User guide](docs/user-guide.md) · [Architecture and API](docs/architecture.md) · [Evaluation](docs/evaluation.md) ·
[Container](docs/deploy.md) · [Learning exercises](exercises/README.md)

## License and credits

The app is [MIT licensed](LICENSE). The [dataset register](docs/dataset-register.md) lists Commons photo authors
and per-file Creative Commons terms. The SKU-110K evaluation uses local academic, noncommercial data.
OWLv2 (Google), DINOv2 (Meta) and the RT-DETR checkpoint prepared for optional fine-tuning use Apache-2.0.
