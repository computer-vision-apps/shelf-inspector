# Check record

What was run, when, where, and what it showed. Machine for every entry unless noted: Windows 11 x64, AMD Ryzen 7
7840HS, Python 3.13.15, Node 22.13.1, Microsoft Edge. The older checks below describe the revisions named in their headings.

## 2026-11-30 · engineering baseline (commit c07f93d)

| Check | Command | Result |
| --- | --- | --- |
| Python lint | `ruff check backend tools tests` | no findings |
| Python types | `mypy` (strict for `backend/`) | no issues, 24 files |
| Python tests | `pytest --cov` | 22 passed; branch coverage 97.36 % |
| Web lint and types | `eslint .`, `tsc --noEmit` | no findings |
| Web tests | `vitest run --coverage` | 27 passed; statements 91.55 %, branches 87.26 % |
| Build | `npm run build` | passed |
| Browser | `playwright test` (Edge) | 5 journeys passed, axe scans clean |
| Audits | `npm audit`; PyPI advisories for both locks | 0 vulnerabilities after moving typescript-eslint to 8.74.0 |

## 2026-11-30 · real data (commit 2f380f2)

On a clean checkout of the commit: 45 Python tests passed, branch coverage 96.75 %, ruff and mypy clean.
SKU-110K archive downloaded (12,196,152,718 bytes) and its SHA-256 pinned. 12 Commons photos hash-checked.

## 2026-11-30 and 2026-12-01 · models, evaluation and container

| Check | Command | Result |
| --- | --- | --- |
| Model export | `python -m tools.export_models` | OWLv2 image path 366 MB, DINOv2 small 90 MB. Largest difference from PyTorch on the fixed input: boxes 8.8e-5, class embeddings 4.9e-5, logit scale 4.4e-3; wrapper vs transformers logits 1.1e-5; DINOv2 3.5e-5 |
| Training path smoke run | `python -m tools.train_detector --smoke` | 2 CPU steps on 4 validation photos (loss 36.4 → 31.5), checkpoint saved, ONNX export within 1.1e-4 of PyTorch. Trains nothing |
| Product evaluation | `python -m tools.evaluate_products tune` then `report` | see [evaluation](../evaluation.md#products-sku-110k) |
| Gap evaluation | `python -m tools.evaluate_gaps tune` then `report` | two test runs, both kept; see [evaluation](../evaluation.md#gaps-commons-photos) |
| Matching evaluation | `python -m tools.evaluate_matching tune` then `report` | see [evaluation](../evaluation.md#constructed-placement-mismatches) |
| Container build | `docker build -t shelf-inspector .` (WSL 2, Docker 29.1.3) | 103 s; 1.56 GB; model hashes verified during the build |
| Container smoke test | `docker compose up -d`, then health, pages, a real inspection, the visitor limit | healthy in about 8 s; wrong `Host` 403; inspection ready in 41.6 s; 7th start 429 with `Retry-After`; runs as uid 10001 on a read-only root file system; peak memory 1.90 GiB |
| Latency benchmark | `python -m tools.evaluate_products latency --threads 8` (then `--threads 2`) | 8 threads: fast 4.02 / 4.45 s, accurate 15.99 / 16.15 s (median / 95th percentile, 20 photos). 2 threads: fast 9.64 / 9.86 s; the accurate run was stopped to free the CPU |

## 2026-12-01 · full run before pushing

`npm run check` on the working tree, with the ONNX models present:

| Gate | Result |
| --- | --- |
| Web lint (ESLint with React Hooks and jsx-a11y) | pass |
| Web types (`tsc --noEmit`) | pass |
| Web tests (Vitest) | 34 passed; statements 93.1 %, branches 87.9 % (gates 90 / 85) |
| Web build | pass |
| Python lint (ruff, including `exercises/`) | pass |
| Python types (mypy) | pass, 53 files |
| Python tests (pytest) | all passed, including the 3 model tests; branch coverage above the 90 % gate |
| Docs links and wording | 0 problems in 19 Markdown files and the in-app text |
| Browser (Edge) | 7 journeys passed, including the two that run the real detector; axe scans clean |

The browser suite was first run with a stale conflict-message expectation, which failed one journey; the
expectation was updated and all seven passed. Commit `d55f392` carries that stale expectation; it was checked on a
clean checkout for the Python and web gates only.

Screen readers, phone browsers and human review time remained untested.

## December 3, 2026

Git started from `9bdcf025fae6d510d6fccaefbbaff6c403964359`. Fetched `main` at
`7dfc4e5f3856efa186a5185b586e577677e027c1` was already an ancestor before edits.

The [observed GitHub run](https://github.com/computer-vision-apps/shelf-inspector/actions/runs/46569996190) on the
starting revision reported `verify` failed with nine mypy errors in optional model tools and `browser` skipped.
The Windows and Linux reproductions installed the development lock without PyTorch or Transformers and hit the
same errors. The fixes branch has no hosted run.

### Container and registered models

The new export started with an empty output directory and reused the upstream Safetensors cache. Both upstream
hashes and ONNX versus PyTorch parity passed. Re-exported ONNX files and prompts had the same sizes as the
registered bundle and different SHA-256 values. The new bundle has its own checked manifest.

The clean Compose build took 97.1 seconds in Docker 29.1.3 on WSL 2 (Linux x64). The cold inspection used the
new bundle and the Commons Tesco household photo (1,920 × 2,071) with the demo layout. A fresh container reached
liveness 1.8 seconds after Compose returned. The first request took 39.23 seconds end to end, including model
loads, report storage and polling. It returned 162 product boxes, 24 gap flags and 27 placement flags. A second
fresh-container measurement was 39.34 seconds. A later run from the separate locked export environment
took 48.96 seconds under host load, with the same counts and a 1.78 GiB peak. These are model outputs on one photo.

| Check | Command or input | Result |
| --- | --- | --- |
| Image build | `docker compose build --no-cache` | Linux x64, Python 3.13.18; Docker image size field 601,230,051 bytes; all three bundle hashes passed |
| Cold inspection | `docker compose up -d --no-build`, then session, POST sample and poll until ready, fetch preview and export | Completed on 2 CPUs and 4 GiB; cgroup memory peak 1,913,102,336 bytes (1.78 GiB) |
| Isolation | Docker inspect and API probe | Read-only root, uid 10001, wrong host 403, another browser 404 |
| Build contents | List `/app` and its model and data directories, run `python -m pip check` | Registered ONNX models, prompt vectors and Commons samples present. SKU-110K inputs and training weights absent. pip check passed |

### Evaluation replays

- `python -m tools.evaluate_products report --output .local/products-replay.json` reproduced both product AP
  values on the existing 120-image subset. The replay's stored single-pass median was 4.23 s, against 4.02 s in
  the separate 20-photo historical benchmark. No fresh 20-photo timing was taken.
- `python -m tools.evaluate_gaps report --output .local/gaps-replay.json` reproduced the exploratory release's
  three scored methods on six photos and 35 draft gaps. The archive preserves the original row grouping result.
- `python -m tools.evaluate_matching report --output .local/matching-replay.json` reproduced 28 true flags and
  seven false flags at the default margin, with 102 constructed mismatches missed across 130 crops from two photos.
- `python -m tools.freeze_gap_holdout` reserved 24 private SKU-110K publisher-test photos. It used no photo
  previews or predictions. The manifest SHA-256 is
  `08d1e8725a9268266a104ff97d1493ead7c23c79d3a4788e92aa84c07aba9ecf`. The file names and images stay local.
- `tools.placement_holdout freeze` and `score` passed with synthetic entries and ordinary export fields. Tests
  cover empty photos, duplicate IDs, refusals, category-level counts and abstentions. Independent scoring awaits
  blind human labels.

### Media and dependencies

The tracked-media scan found 50 readable raster files and zero GPS directories. One licensed source photo
contains artist, copyright and colour-position EXIF tags. Generated previews are metadata-free, as checked
by the media tests. The app and the local demo retain the project MIT license and the third-party register.

The demo animation, sample photos and failure panels were reviewed as a contact sheet. They show shelves,
labels and retail packaging. No identifiable faces, licence plates or financial records were visible.
The wording search returned no hits in README, docs or the content model. Both Mermaid diagrams parsed,
all 19 Markdown files passed local link and heading checks, and all external URL probes returned 2xx.
The project ships one content locale (English). The content parser and rendering tests passed.

npm reported zero dependency advisories in the full dependency set. The Python lock check returned zero
PyPI release advisories. A limited secret-pattern scan of working-tree text and available Git blobs found
zero matches and detected its synthetic positive controls.

### Windows checks

| Command | Result |
| --- | --- |
| Locked installs in a clean copy | Python 3.13.15, Node 22.13.1. Both dependency installs completed |
| `npm run check` | All nine gates passed; 34 web tests and 87 Python tests (including the three local model tests), 94.97% combined Python coverage |
| `npm run test:browser` | Seven Edge journeys passed, zero skipped |
| `SHELF_TEST_MODELS=1`, `SHELF_MODEL_DIR=.local/shelf-models`, then `npm run test:browser` | Two ONNX-backed Edge journeys passed, zero skipped |
| `npm run types:models` | Both optional model modules passed strict checking with the export dependencies installed |
| `npm run serve` | Built page and health endpoint returned 200. Model catalog reported available |

The old upload code left **Run inspection** available for a corrupt image. The clean-copy regression failed on
that assertion before the fix and passed at 1280 px and 320 px after it. Both widths exercised recovery with
a valid file and **Cancel** on the deletion confirmation, then verified the inspection survived reload.
The browser tests checked keyboard review, conflict recovery, comparison and export. Automated accessibility
scans passed on the tested views. Physical devices and screen readers were not tested.

`pytest tests/test_metrics.py` passed the inclusive 0.5 match test. The matching exercise still raises
`NotImplementedError` until you write it.

### Linux checks

A clean Linux x64 copy under WSL 2 used Python 3.13.18, Node 22.23.5 and the hash-locked development wheels.
The `verify` equivalent passed its web and Python checks, build and audit. It ran 34 web tests and 84 Python
tests with 93.60% combined Python coverage. Three ONNX-specific Python tests require an exported bundle and
were skipped in that environment. The Windows result above includes those tests.

Once mypy passed, Linux found a snapshot failure in the synthetic two-row test. The generated PNG and hash
were identical. Two projected corner coordinates differed in the last digits. The generator now stores corners
to six decimal places, as it already does for labeled polygons. The exact snapshot assertion and detector
assertions pass on both platforms. The rendered fixture bytes and split are unchanged.

In the same environment, `CI=1 npm run test:browser` passed all seven model-free journeys with no skips on
Chromium 159.0.8154.6. CI selects the [full Chromium headless channel](https://playwright.dev/docs/browsers#chromium-new-headless-mode)
and installs it with `--no-shell`. The `verify` and `browser` jobs run independently.
