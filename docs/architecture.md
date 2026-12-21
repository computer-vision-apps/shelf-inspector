# Architecture

For engineers working on Shelf Inspector. For how to use the app, see the [user guide](user-guide.md); for the
measured results, the [evaluation](evaluation.md).

[Overview](#overview) · [Components](#components) · [Data flow](#data-flow) · [API](#api) ·
[Data model](#data-model) · [Decisions](#decisions) · [Model card](#model-card) ·
[Security and privacy](#security-and-privacy) · [Testing](#testing) · [Deployment](#deployment) ·
[Appendix A: requirements](#appendix-a-requirements-traceability) · [Appendix B: checks](#appendix-b-check-record)

## Overview

One FastAPI process serves the built React app and a JSON API, keeps state in one SQLite file, and runs every
model on the CPU with onnxruntime. Nothing calls an outside service at run time.

```mermaid
flowchart LR
    Photo["Shelf photo or sample"] --> Decode["Bounded decode, EXIF upright"]
    Decode --> View["Whole photo or straightened shelf region"]
    View --> Tiles["Tiles (accurate) or one pass (fast)"]
    Tiles --> OWL["OWLv2 image path (ONNX)"]
    OWL --> Select["Scores, size filter, NMS"]
    Select --> Rows["Rows by bottom edge"]
    Rows --> Gaps["Gap candidates with reasons"]
    Select --> Crops["Product crops"]
    Crops --> DINO["DINOv2 embeddings (ONNX)"]
    DINO --> Match["Category match vs planogram"]
    Gaps --> Report["Findings report"]
    Match --> Report
    Report --> Store[("SQLite: report, previews, review events")]
    Store --> UI["React review UI"]
    UI -->|"accept / reject / correct"| Store
    Store --> Export["JSON export"]
```

The original three-facing synthetic shelf and its two pixel-statistics scorers still run as labelled baselines.

## Components

| Package | Responsibility | Main files |
| --- | --- | --- |
| `backend/api` | HTTP boundary (Host/Origin checks, cookie session, bounded JSON reads), routes, admission and per-visitor limits | [`app.py`](../backend/api/app.py), [`boundary.py`](../backend/api/boundary.py), [`limits.py`](../backend/api/limits.py) |
| `backend/inspection` | Commands, samples, planograms, the real-photo analysis and the facing analysis, totals and comparisons | [`service.py`](../backend/inspection/service.py), [`shelf.py`](../backend/inspection/shelf.py), [`planogram.py`](../backend/inspection/planogram.py), [`contracts.py`](../backend/inspection/contracts.py) |
| `backend/vision` | Pixel work: decoding and previews, geometry, tiling, OWLv2, product selection, rows, gaps, embeddings, matching, the legacy facing scorers | [`owlv2.py`](../backend/vision/owlv2.py), [`products.py`](../backend/vision/products.py), [`tiling.py`](../backend/vision/tiling.py), [`rows.py`](../backend/vision/rows.py), [`gaps.py`](../backend/vision/gaps.py), [`matching.py`](../backend/vision/matching.py) |
| `backend/store` | SQLite schema, migrations, session-scoped reads, append-only review events, retention | [`store.py`](../backend/store/store.py), [`migrations/`](../backend/store/migrations) |
| `backend/evaluation` | Offline only: datasets, frozen subsets, metrics, gap scoring, crop labels | [`metrics.py`](../backend/evaluation/metrics.py), [`gaps.py`](../backend/evaluation/gaps.py) |
| `src/` | React + TypeScript review UI; text from [`public/shelf-inspector.model.json`](../public/shelf-inspector.model.json) | [`App.tsx`](../src/App.tsx), [`useInspection.ts`](../src/useInspection.ts), [`Setup.tsx`](../src/Setup.tsx), [`Upload.tsx`](../src/Upload.tsx), [`Workspace.tsx`](../src/Workspace.tsx) |
| `tools/` | Downloads, model export, training, evaluation, failure gallery, locks, checks | see the [README](../README.md#project-layout) |

Imports flow `api → inspection → vision` and `api → store → inspection`; `evaluation` and `tools` sit outside the
service and are never imported by it. `backend/settings.py` holds paths and the service configuration.

## Data flow

1. **Start.** `POST /api/v1/shelf-inspections` passes the per-visitor limit (demo only) and the global admission
   (one inspection at a time, 20 starts a minute) *before* the body is read. The body is read as a stream with a
   byte cap and a 12-second deadline, validated with Pydantic, and each photo is decoded with size checks before
   pixels are allocated. A pending row is committed and `202` returns its id.
2. **Analyse** (background thread, time limit). For the product detector:
   [`analyze_photo`](../backend/inspection/shelf.py) straightens the marked region if the corners are not the
   photo's own corners, runs OWLv2 per tile, keeps candidates, filters and merges them, groups rows, finds gaps and,
   with a planogram, embeds product crops and flags possibly misplaced ones. Boxes are mapped back to source
   pixels with the inverse homography.
3. **Store.** The report JSON and two metadata-free JPEG previews (the photo masked outside the marked region, and
   the working view) are written in one transaction. The original photo is dropped from memory.
4. **Review.** `PATCH …/findings/{id}` appends one review event if the caller's `version` matches the latest one
   (optimistic concurrency); a stale version gets `409`.
5. **Read and export.** Reads merge the immutable report with the latest review per finding and compute totals.
   The export is the same JSON as a download, without previews.
6. **Expire.** A sweep deletes previews after 24 hours and records after 30 days (30 minutes for both in the
   demo). Deleting an inspection cascades to its previews and reviews.

Failures: invalid media `422`, oversized body `413`, wrong content type `415`, busy `429` with `Retry-After`,
missing models `503`, analysis error or time limit → the inspection becomes `failed` with a code the UI explains.
Unaligned uploads sent to a fixed-facing scorer receive `422 demo-layout-required` before decoding or creating a
record. This path requires `aligned_demo_layout: true` from the caller. The UI clears that confirmation when a
photo is replaced or removed, when its corners change and when the source changes. OWLv2 accepts ordinary shelf photos; the fixed planogram has example
categories, and its findings stay labeled as such even when an older record is opened. The setup guide explains
manual export, `tools/verify_models.py`, restart and the catalog retry that preserves the chosen upload.

## Browser state

**Catalog.** [`useInspection.ts`](../src/useInspection.ts) loads the catalog on its own, apart from any inspection.
Until a well-formed answer arrives ([`catalog.ts`](../src/catalog.ts) checks the fields the page relies on), there is
no form, so nothing can be submitted, and the page states no retention period or demo mode. A failed or malformed
answer shows **Retry loading shelf options**; after a successful retry, keyboard focus moves to **Image source**
unless the person has already moved elsewhere. The saved list fails and retries separately. Each request is numbered,
and an older answer that arrives after a newer one is ignored. Selecting another saved inspection cancels the report
request on its own controller. The initial catalog and saved-list requests can finish and show their retry controls
while the report changes.

**Upload form.** The chosen files, their dimensions and corners, and the two confirmations form one unit.
Permission is withdrawn whenever either file changes; alignment also whenever corners change (a capture time does not
affect it). A successful run, a source change and **Remove** also clear the native file input, so the same file can be
chosen again. A refused or failed run leaves the form as it was. The permission tick is a browser-side safeguard: the
server still requires `authorized: true` with every upload and cannot tell how the caller obtained it.

## API

All routes are same-origin; the session is an HttpOnly, SameSite=Strict cookie that only stores a random token
(the database keeps its SHA-256). Each inspection belongs to one browser session. A different session gets `404`.

| Method and path | Example outcome |
| --- | --- |
| `GET /health/live` | `200 {"project":"shelf-inspector","status":"ok","mode":"local"}` |
| `GET /api/v1/session` | `204` with `Set-Cookie: cv03_shelf_owner=…` |
| `GET /api/v1/catalog` | `200` with fields including `{"models_available":true,"mode":"local","preview_retention_minutes":1440,"retention_minutes":43200}` |
| `POST /api/v1/shelf-inspections` | `202` and `Location: /api/v1/shelf-inspections/{id}`, sample request below |
| `GET /api/v1/shelf-inspections` | `200 []` in a new browser. Saved entries include `id`, detector and status |
| `GET /api/v1/shelf-inspections/{id}` | `200 {"id":"…","status":"pending"}` while running, then a ready report |
| `PATCH /api/v1/shelf-inspections/{id}/findings/{findingId}` | `200` with the updated report. A stale version returns `409 {"code":"review-conflict"}` |
| `GET /api/v1/shelf-inspections/{id}/preview/before/source` | `200 image/jpeg`. The other valid parts are `after` and `rectified`. An expired preview returns `410` |
| `GET /api/v1/shelf-inspections/{id}/export` | `200` with the report JSON attached as `shelf-findings.json` |
| `DELETE /api/v1/shelf-inspections/{id}` | `204`. A later read returns `404 {"code":"not-found"}` |
| `GET /` and `GET /assets/{file}` | Built HTML and its hashed static assets |
| `GET /shelf-inspector.model.json` | `200` with the content model and its locale messages |

Start a sample with the product detector and the demo layout:

```json
POST /api/v1/shelf-inspections
{"detector": "owlv2-zero-shot", "planogram": "household-bay-demo", "sample": "shelf-household"}

202  {"id": "7f3c…", "status": "pending"}
```

Upload your own photo (base64 JPEG/PNG, corners clockwise from top left in source pixels; an optional `after`
photo has the same shape):

```json
{"detector": "owlv2-zero-shot", "planogram": "none", "authorized": true,
 "before": {"image": "<base64>", "corners": [[0, 0], [1919, 0], [1919, 1279], [0, 1279]],
            "captured_at": "2026-11-30T10:00:00+00:00"}}
```

A finding in a ready report:

```json
{"id": "before-G3", "facing_id": "G3", "kind": "gap", "row": 2, "score": 0.81, "prediction": "gap",
 "uncertain": false, "reason": "wide-space", "evidence": [], "width_ratio": 3.2,
 "source_polygon": [[420, 380], [710, 380], [710, 530], [420, 530]], "version": 0, "review": null,
 "history": [], "category_mismatch": false}
```

`kind` is `gap`, `misplaced` (with `category` = what the planogram expects, `matched_category`, `margin`) or
absent for the fixture facings. Review it:

```json
PATCH /api/v1/shelf-inspections/7f3c…/findings/before-G3
{"version": 0, "action": "correct", "label": "occupied", "reason": "occlusion", "elapsed_ms": 4100}
```

`action` is `accept` (keep the app's label), `reject` (mark unresolved) or `correct` (with a different `label`:
`gap`, `occupied`, `unknown`). `reason` is one of `confirmed`, `glare`, `occlusion`, `shadow`, `packaging`,
`geometry`, `other`. For a spot that has a product, `observed_category` records what you see (`pantry`, `drinks`,
`snacks`, `household`, `other`). Errors return `{"code": "…"}`.

## Data model

The catalog reports both retention windows from `ServiceConfig`, so the browser shows the effective mode's values.
Local defaults are 24 hours for previews and 30 days for records and reviews. The public demo expires both after
30 minutes. Reads enforce the cutoff independently of the background purge. Deletion removes all three together.

### December 13 development-photo investigation

Ran verified OWLv2 in the single-pass profile on the two licensed `val` photos. Scored each gap candidate's centre
against the draft rectangles in `data/annotations/commons-gaps-v1.json` using `backend/evaluation/gaps.py`.

| Photo | Products | Gap candidates | Candidates outside a draft gap | Draft gaps found |
| --- | ---: | ---: | --- | ---: |
| `bevorratung.jpg` (CC BY-SA 3.0) | 56 | 14 | 4, all shelf-edge candidates with occlusion evidence | 3/4 |
| `coke-shelves.jpg` (CC0) | 94 | 7 | 1, a broad candidate with both glare and occlusion evidence | 4/5 |

Several candidates can match one draft gap. Findings now show the evidence flags together so reviewers can see
conflicting visual cues. Detector settings stayed fixed. Tiled product-box AP@0.5 of 0.556 measures product
detections. Independent gap accuracy remains unmeasured. [Dataset and license register](dataset-register.md).

SQLite, schema version 3 ([`migrations/`](../backend/store/migrations)):

| Table | Columns | Notes |
| --- | --- | --- |
| `inspection` | `id`, `owner` (SHA-256 of the session token), `created`, `status` (`pending`/`ready`/`failed`), `report` (JSON), `error` | The report never changes after `ready` |
| `preview` | `inspection_id`, `role`, `kind`, `jpeg` | Cascade-deleted; expires before the record |
| `review_event` | `inspection_id`, `finding_id`, `version` (1–32), `created`, `action`, `label`, `reason`, `elapsed_ms`, `observed_category` | Append-only; primary key makes concurrent writes of the same version fail |

Migration v3 rebuilds `review_event` to widen the category check; a real-SQLite test upgrades a v1 database and
checks old reviews survive ([`tests/test_migration.py`](../tests/test_migration.py)).

Planograms are JSON files in [`data/planograms/`](../data/planograms): rows from top to bottom, each with segments
(`category`, `share` of the row width; shares add up to 1). Detected rows map to planogram rows by height.

## Decisions

**ADR 1 · Zero-shot OWLv2 on the CPU through ONNX.** *Context:* the app must work on real shelves on CPU with the supplied model weights. *Decision:* use OWLv2 base (Apache-2.0) and export only its image path to ONNX;
encode the text prompts once and store their embeddings. *Alternatives:* Grounding DINO (similar licence, harder
export, 900-query limit); YOLO-family detectors from Ultralytics (AGPL-3.0, not allowed without approval); running
PyTorch in the container (≈1 GB more). *Consequences:* the container has no PyTorch; prompts change only by
re-exporting; the export is checked against PyTorch on a fixed input (largest box difference 9e-5).

**ADR 2 · Single-pass and tiled detection.** *Context:* 2 × 2 tiles improve product AP but cost 4 passes. *Decision:*
`accurate` (tiles) for local use, `fast` (one pass) for the public demo; both chosen on the validation split and
both reported. *Consequence:* the one-pass setting scored higher on exploratory gaps.

**ADR 3 · Gaps from rows of detected products.** *Context:* there are no gap labels at SKU-110K scale and no
licensed segmentation data. *Decision:* derive gaps geometrically from detected products (rows by bottom edge,
spaces wider than `k` × median width), backed by the detector's "empty shelf" prompt for bare sections.
*Alternatives:* a trained empty-shelf detector (needs licensed data: the Roboflow sets need an account), shelf
segmentation (no data). *Consequence:* every missed product can become a false gap; the reasons and the review
step exist for that.

**ADR 4 · Category matching by embeddings and a small gallery.** *Decision:* DINOv2-small crop embeddings, mean
of the top-3 cosine similarities per category, flag when another category wins by a margin. *Alternatives:* CLIP
text prompts per category (no planogram-specific references), a trained classifier (no labelled data).
*Consequence:* accuracy depends on the gallery; with 40 crops per broad category it is low (see the evaluation).

**ADR 5 · One process, SQLite, JSON uploads.** Kept from the first version: one deployable unit, transactional
reviews, no queue. Photos travel as base64 JSON with byte caps; the browser shrinks photos above 2,400 px first.
Multipart uploads would save a third of the bytes but add a second parsing path.

**ADR 6 · Demo mode in the same image.** The public demo is the same code with stricter settings (origin, 30-minute
retention, per-visitor limit, single-pass detection, time limit and banner).

## Model card

| | |
| --- | --- |
| Task | Find product facings and possible empty spots in a photo of a shelf; flag products whose look does not match the planogram's expected category |
| Models | OWLv2 base patch16 ensemble (`google/owlv2-base-patch16-ensemble` @ `cfd3195b`, Apache-2.0), zero-shot, not fine-tuned. DINOv2 small (`facebook/dinov2-small` @ `ed25f3a3`, Apache-2.0) |
| Runtime | onnxruntime 1.32 on CPU; OWLv2 input 960 × 960, prompts in `models/owlv2-queries.json`; file hashes in `models/manifest.json` |
| Settings | Frozen on validation data: [`detector-settings.json`](../data/detector-settings.json), [`gap-settings.json`](../data/gap-settings.json), [`matching-settings.json`](../data/matching-settings.json) |
| Quality | Product AP@0.5 0.556 (accurate) / 0.498 (fast) on 120 SKU-110K test photos; exploratory gap F1 0.524 on six previously inspected Commons photos. Independent placement and gap scores are pending. See the [evaluation](evaluation.md) |
| Intended use | A person reviewing shelf photos they may use, to decide where to look |
| Out of scope | Stock counts, sales or reorder decisions, identifying people, photos of shops taken without permission |
| Known failures | Steep angles, price tags boxed as products, fully bare bays, hanging displays, broad categories with few references ([failure gallery](evaluation.md#failure-gallery)) |
| Trained detector | RT-DETR-R18 fine-tuning is prepared ([notebook](../notebooks/train_rtdetr_sku110k.ipynb)) with a historical CPU smoke check. Full training is pending. A model trained on SKU-110K is for non-commercial use and is never shipped |

Data sources and licences are in the [dataset register](dataset-register.md).

## Security and privacy

- **Who can call it.** Locally: a `Host` of `127.0.0.1` or `localhost`, a matching `Origin`, `Sec-Fetch-Site`
  same-origin or none, and a connection from this computer. In the demo: exactly the configured public origin. `/health/live` is the one exception and returns
  no data. Responses carry a strict CSP, `nosniff`, `no-referrer`, `no-store`, and HSTS in the demo.
- **Whose data.** Every inspection query includes the session's token hash; other sessions get `404`. Duplicate cookies are
  rejected.
- **Bounded work.** Streamed body cap (≈10.7 MiB) and read deadline; 4 MiB and 10 MP per photo, checked before
  decoding; at most 9 tiles; one analysis at a time with a time limit; 100 stored inspections; 32 reviews per
  finding. The demo adds 6 starts per visitor per 10 minutes (single-process limiter, bounded memory).
- **What is kept.** No original photo is written to disk. Previews have no metadata and are masked outside the
  marked region (pixels inside it can still show something sensitive). Records expire; delete removes them at once.
- **No egress.** Models load from local files; the app makes no outbound requests. Downloads happen only in the
  offline tools, each checked against a pinned SHA-256.
- **Model files** are ONNX graphs loaded with onnxruntime; no pickle is ever loaded (`allow_pickle=False` for NumPy
  files).

## Testing

| Layer | What it covers | Command |
| --- | --- | --- |
| Python unit and API | geometry, media limits, tiling and mapping, rows, gaps, metrics, matching, planograms, migrations, demo mode, the real-photo path with a stand-in detector | `npm run test:py` (pytest with a 90 % branch-coverage gate) |
| Models | exported files match the manifest; the detector finds products on a real photo; DINOv2 behaves | runs in `npm run test:py` when `models/` exists; skipped in CI |
| Web | components, API client, content model | `npm run test:coverage` (Vitest, gates 90/85/90/90) |
| Browser | Sixteen model-free journeys, several with axe scans, including photo admission, replacement and removal, catalog recovery during report navigation, and cancellation at both widths | `npm run test:browser` |
| Static | Ruff, mypy, ESLint with jsx-a11y, TypeScript | `npm run check`. To use `npm run types:models`, install both locks in `.venv` |

CI ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) runs the static checks, unit tests with coverage,
the build and the browser journeys on pushes and pull requests. The Chromium job runs separately from `verify`.
The required browser suite uses an empty model directory. An explicit model run enables three real-photo cases and fails if the models are unavailable.

## Deployment

See [deploy.md](deploy.md) for the locked Linux x64 image, its separately exported model bundle and the
2-CPU, 4-GiB cold sample measurement. The image copies an allowlist of pretrained model files, and the
runtime has no training packages. The public reverse proxy, TLS and rollback require host-side verification.

## Appendix A: requirements traceability

| Feature | Done when | Code | Status | How it was checked | Risk |
| --- | --- | --- | --- | --- | --- |
| Engineering baseline | TypeScript, ESLint, ruff, mypy, pytest, coverage, CI, `npm run check` | `tsconfig.json`, `pyproject.toml`, `.github/workflows/ci.yml` | Done | Local gate record (Appendix B) | Hosted run on the fixes revision is pending |
| Real data | SKU-110K fetched with SHA-256; licensed photos; annotation guide; frozen split | `tools/fetch_sku110k.py`, `tools/fetch_photos.py`, `data/datasets/` | Done | Hashes checked in tests; subsets drawn before tuning | Independent gap and placement labels pending |
| Zero-shot detection | Products found on real photos, ONNX on CPU, export checked | `backend/vision/owlv2.py`, `tools/export_models.py` | Done | Manifest differences; models test; AP on test | 450 MB of models; slow on 2 threads |
| Trained detector | Fine-tuning script, notebook, ONNX export with golden check | `tools/train_detector.py`, `notebooks/` | Prepared | Two-step CPU smoke run, export difference 1e-4 | Not trained: needs a GPU run by you |
| Tiling | Bounded tiles, mapping back, cross-tile NMS | `backend/vision/tiling.py` | Done | Mapping and same-result tests | — |
| Rows and gaps | Gap candidates with score, reason, uncertainty | `backend/vision/rows.py`, `gaps.py` | Done | Unit tests; gap F1 on Commons photos | False gaps where products are missed |
| Planogram and matching | Data-driven layouts; embedding match; misplaced candidates reviewed | `backend/inspection/planogram.py`, `backend/vision/matching.py` | Done | Unit and API tests; matching evaluation | Low category accuracy with the current gallery |
| Evaluation | Replay frozen product scores and show gap and placement scope | `tools/evaluate_*.py`, `tools/placement_holdout.py` | Product replay verified. Gap and placement accuracy pending | [Evaluation](evaluation.md) and synthetic holdout tests | Fresh photos and blind labels needed |
| Review workflow | Accept/reject/correct with reason; versions survive reload | `backend/store/`, `src/Review.tsx` | Done (kept) | API, migration and browser tests | — |
| Setup recovery | A catalog failure offers its own keyboard-operable retry, even while the visitor opens saved inspections | `src/useInspection.ts`, `src/App.tsx` | Verified locally | `tests/browser/recovery.spec.ts`, including a delayed 503 during report navigation | Hosted behavior pending |
| Demo mode and container | Origin, retention, limits, banner, non-root image, health check | `backend/settings.py`, `Dockerfile`, `compose.yaml` | Done | Demo tests; container smoke test | Not deployed |
| Documentation and exercises | README, user guide, architecture, learning pages, exercises | `docs/`, `exercises/` | Done | Banned-term search, link check | Human reading pending |

## Appendix B: check record

December 13, 2026, Windows, Python 3.13.15 and Node 22.23.5. Local changes on `v3/fixes` at `544bd51`, which
contains `origin/main` at `7dfc4e5`.

| Command or workflow | Result |
| --- | --- |
| `npm run check` with `SHELF_MODEL_DIR` pointing at an empty location | 34 web tests, 86 Python tests, eight Edge journeys. Three optional Python model tests skipped. Combined branch-enabled Python coverage 93.53%. Web coverage 90.42% statements, 88.59% branches, 90.45% functions and 92.97% lines. Lint, types, build and links passed |
| `python -m tools.verify_models models`, `python -m pytest -q tests/test_models.py` with verified weights | All three model files matched the manifest and all three model tests passed |
| `npm run test:browser` with `SHELF_TEST_MODELS=1` and `SHELF_MODEL_DIR` pointing at the verified models | Three Edge journeys on 8130. Product gap review, placement flags and the licensed Coke photo upload using OWLv2 and no planogram |
| Built app on 8030 | Fresh Chromium profile, actual 200% browser zoom, keyboard-run synthetic sample, rectified view and JSON export. 712 CSS-pixel viewport without page overflow, browser errors, failed responses or external requests |

### Same day: upload form and catalog recovery

Local changes on the same base, Windows, Python 3.13.15 and Node 22.13.1.

| Command or workflow | Result |
| --- | --- |
| `npm run check` with `SHELF_MODEL_DIR` pointing at an empty folder | 49 web tests, 86 Python tests (the three model tests skipped), 15 Edge journeys, all nine gates passed. Web coverage 93.83% statements, 90.62% branches, 94.42% functions, 95.1% lines. Python branch-enabled coverage 93.53% |
| `npm run test:browser` with `SHELF_TEST_MODELS=1` and `SHELF_MODEL_DIR` pointing at the verified models; `python -m pytest -q tests/test_models.py` | Three Edge journeys and three model tests passed |
| Built app on 8030 in demo mode with isolated storage | First catalog and saved-list requests failed on purpose, then retried by keyboard; glare pair and a licensed real photo inspected, reviewed, reloaded, exported and deleted; no page overflow at 320 CSS pixels or at 720 CSS pixels with a device scale of 2 |

Screen readers, physical phones and hosted CI for these changes were not run.

### December 14, 2026 local verification

Windows 11, Python 3.13.15, Node 22.13.1 and Edge. Local changes on `v3/fixes` at reviewed base `544bd51` include
fetched `origin/main` `7dfc4e5`.

| Command or journey | Result |
| --- | --- |
| Reviewed-build regression checks | Replacement left permission checked. A successful run left one file in the native picker. A first catalog 503 displayed a generic error without its own retry. The current browser suite passes all three cases |
| Saved inspection navigation during catalog recovery | In the previous local implementation, opening another saved record canceled the first catalog request and left no retry. With separate cancellation, the delayed 503 exposes a keyboard retry and the selected record remains open |
| `npm run check` with an empty `SHELF_MODEL_DIR` | All nine gates passed. 49 web tests, 86 Python tests, 3 model tests skipped, 25 exercises deselected, and 16 Edge browser journeys on 8130. Python combined branch-enabled coverage was 93.53%. Web statements 93.84%, branches 90.62%, functions 94.42%, lines 95.11% |
| Built UI at desktop width and 320 px | The glare fixture selection resets consent, alignment and corners on replacement or removal. Successful submissions clear the native input, allowing the same file to be run twice without duplicates. Busy response recovery preserves the selection. Reviews and saved reports survive reload and can be exported and deleted |
| `python -m tools.verify_models models` and `python -m pytest -q tests/test_models.py` | Three files matched the manifest and all three model tests passed with `SHELF_MODEL_DIR` set to the verified bundle |
| `SHELF_TEST_MODELS=1` with verified `SHELF_MODEL_DIR`, `npm run test:browser` | Three Edge journeys passed on 8130. Product gaps, a reviewed placement flag, and ordinary photo upload with OWLv2 and no demo layout |
| Built service on 8030 | Local demo startup, liveness, built HTML, and a live catalog reporting 30-minute retention for previews and records |

The published `v3/fixes` setup and CI links were verified at `544bd51`. Local patch CI, physical devices, screen
readers and independent gap and placement labels are pending. See [earlier verification](evidence/checks.md).
