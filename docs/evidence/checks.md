# Check record

What was run, when, where, and what it showed. Machine for every entry unless noted: Windows 11 x64, AMD Ryzen 7
7840HS, Python 3.13.15, Node 22.13.1, Microsoft Edge. Nothing in this file has run on GitHub yet; the CI workflow
will run on the first push.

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
| Matching evaluation | `python -m tools.evaluate_matching tune` then `report` | see [evaluation](../evaluation.md#possibly-misplaced-products-commons-crops) |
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

Not run: the CI workflow on GitHub (it runs on the first push), a check by a person with a screen reader, phone
browsers, and a timed human review pass.
