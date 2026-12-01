# History (archived)

> Archived on 2026-12-01. This page describes the first, synthetic-only version of the app (fixed three-facing shelves scored by brightness and a small logistic model). It is kept for reference; the current design is in [architecture.md](architecture.md). Git history holds every earlier revision.

## Original architecture notes

**CV‑03 · Local implementation and verification · November 27, 2026**

[1. Scope and decisions](#1-scope-and-decisions) · [2. Data and geometry](#2-data-and-geometry) · [3. API and persistence](#3-api-and-persistence) · [4. Review workspace](#4-review-workspace) · [5. Model card and evaluation](#5-model-card-and-evaluation) · [6. Verification and handoff](#6-verification-and-handoff) · [7. Owner learning checkpoints](#7-owner-learning-checkpoints) · [8. Version 2 plan and progress](#8-version-2-plan-and-progress)

Implementation followed the project requirements, a computer-vision extension and the governing instructions that were current at the time (kept outside this repository). [README and local commands](../README.md).

## 1. Scope and decisions

A store or warehouse associate checks a selected shelf row for potential gaps, corrects false alarms or misses, compares two ordered captures and exports evidence. Success is a reproducible held-out comparison, source and rectified overlays that agree, and a durable correction visible after reload. Supported scope is a loopback desktop web app and a responsive web layout. Native builds, direct camera capture, multi-user operation and inventory integrations are outside this local workflow. The reviewer can record the observed category of an occupied facing and flag a possible mismatch against the planogram.

- **Local modular monolith.** Keep FastAPI on the starter port 8030, with a built React bundle under the same origin and one SQLite database. This supports local reload, transactions and an owner-scoped view without remote accounts, a second server or a provider. The interface is JSX with a Python-validated HTTP boundary. The browser never scores a facing.
- **One explicit shelf row.** Match the same versioned three-facing planogram across both inputs by stable position. Operators set the image corners. The user sees source and rectified views and can correct a finding if the shelf region or visual evidence is ambiguous. General shelf detection would require separate annotation and evaluation.
- **CPU-first comparison.** Retain the baseline and teachable glare error. Fit a regularized logistic model using an original synthetic training split. A general pretrained detector or segmenter would need independently evaluated shelf data and verified rights. The small JSON coefficient artifact carries no executable model code.
- **Single-worker admission.** Persist a pending record, then process the admitted in-memory raster in a background thread. A process failure sends interrupted work to a recoverable failed state during startup. Durable resumption would require retaining original photos and is outside the local intake policy.

```mermaid
flowchart LR
    A["Authorized photo or synthetic scene"] --> B["Bounded decode and shelf corners"]
    B --> C["Rectify and crop facings"]
    C --> D["Baseline or appearance classifier"]
    D --> E["SQLite report and masked preview"]
    E --> F["React overlay and findings"]
    F --> G["Versioned review event"]
    G --> E
    E --> H["Derived JSON export"]
```

| Module | Public contract and ownership | Dependencies |
| --- | --- | --- |
| [catalog and data](../backend/inspection/catalog.py) | Versioned synthetic manifest, stable planogram, expected category and facing IDs | Local JSON and PNG |
| [media and geometry](../backend/vision/media.py) | Decode, reorient, validate, mask and transform source pixels | Pillow, NumPy, OpenCV |
| [vision and inspection](../backend/inspection/service.py) | Prepare frames, infer gap/occupied, mark uncertainty and build projections | Geometry, features and coefficient artifact |
| [SQLite store](../backend/store/store.py) | Pending/ready/failed, owned reads, retention, export projection and correction events | SQLite, inspection comparison |
| [HTTP boundary](../backend/api/app.py) | Session capability, admission, body validation, sanitized status and media delivery | FastAPI, store and inspection |
| [React workspace](../src/App.tsx) | Intake, positioning, review, compare, reopen, preview and export | Same-origin API, bundled [content](../public/shelf-inspector.model.json) |
| [Offline tools](../tools/evaluate.py) | Generator, model fit, split audit and measured case evidence | Same vision and geometry modules, original labels |

## 2. Data and geometry

The [dataset manifest](../data/scenes-v1.json) names 18 original procedural images with checksums and scene groups. The artwork depicts packages and shelf surfaces without real brands, people, consent subjects or external material. The original local rendering code can regenerate pixels and truth. The labels encode what the renderer placed, before any detector runs. The files carry the known shelf quadrilaterals, the original source-image facing polygons and labels. Validation scenes include the glare pair. Both timestamps stay in the same group. Training uses six scenes and 18 facings. The test split has nine separate scenes and 27 facings and excludes model fitting. All splits share the synthetic renderer and layout.

**Annotation guide.** Record `occupied` when a package occupies the facing and `gap` when the position has no package. Annotate the entire expected facing in source pixels, with corners clockwise from top left. Glare leaves the semantic label intact. The occlusion example places an obstruction in front of an empty facing, so the fixture retains the hidden truth from construction. A reviewer looking at a real obstruction can use `unknown`. The IDs on the shelf identify positions. `pantry` and `drinks` express expected categories. The separate [challenge manifest](../data/challenge-v1.json) records two row regions in one additional held-out tilted image. The same package style is used for both pantry and drink products, and the top row places a rice package in the drinks facing. The annotation records the visible package category separately from occupancy.

The source coordinate system uses upright pixel centers after EXIF orientation. `backend/vision/geometry.py` maps the four source corner centers to corners of a 720 × 360 raster. The same matrix and its inverse map overlay points and are preserved in frame metadata. For images above 2 MP the canonical warp is rendered in three 120-row output strips. Decoding still loads the bounded source raster. Large-warp regression checks compare the strips with a full canonical warp. The fixture tolerance is 0.05 px for round-trip positions. Across 12 preserved facing vertices the measured maximum error was 1.27 × 10⁻¹³ px. The alignment test also checks a known source corner maps to its expected canonical corner.

## 3. API and persistence

Requests run on one loopback HTTP worker. A random HttpOnly SameSite=Strict cookie is a scoped browser capability. Only its SHA-256 is saved. Keep using the same loopback hostname and browser profile to reopen results. This local capability is for a trusted computer user and a browser profile. The service validates loopback peer, Host, Origin and Fetch Metadata and refuses duplicate capability cookies. It disables proxy header trust in the documented command. A session may perform actions only on its own records.

| Method and path | Result |
| --- | --- |
| `GET /health/live` | 200 with `project: CV-03` and `status: ok` |
| `GET /api/v1/session` | 204 and a session cookie |
| `GET /api/v1/catalog` | Synthetic planogram, held-out evaluation and supplemental two-row results |
| `POST /api/v1/shelf-inspections` | 202 with `id`, `pending` and `Location` after source validation and pending commit |
| `GET /api/v1/shelf-inspections` | Bounded saved inspection list for the current owner |
| `GET /api/v1/shelf-inspections/{id}` | Pending, ready or failed. Ready includes frame metadata, predictions, review versions and comparison |
| `PATCH /api/v1/shelf-inspections/{id}/findings/{findingId}` | Append accepted, rejected or corrected label with error reason, optional editor time and optional observed category |
| `GET /api/v1/shelf-inspections/{id}/preview/{role}/{view}` | Session-scoped JPEG for before or after and source or rectified, while available |
| `GET /api/v1/shelf-inspections/{id}/export` | Ready inspection JSON, with polygons, exposure, uncertainty, review history, per-frame totals and comparison |
| `DELETE /api/v1/shelf-inspections/{id}` | 204 after SQLite cascades to previews and reviews |

Submit JSON using `{"sample":"glare","detector":"brightness-v1","planogram":"demo-3-v1"}` or send `authorized: true` and a `before` object containing base64 `image`, four `corners` in source pixels and optional offset-aware `captured_at`. `after` has the same shape. Supply both timestamps in ascending order or leave both absent. A decision example is `{"version":0,"action":"correct","label":"occupied","reason":"glare"}` for `before-A1`. Acceptance uses the original model label. Rejection marks it unresolved. Corrections can use gap, occupied or unknown and must differ from the base prediction. An occupied reviewer decision can record `observed_category` as pantry, drinks or other. A different value from the expected category sets `category_mismatch`. Each event is a complete review decision. An omitted category clears the current category, while earlier observations remain in history. Per-frame totals count potential gaps and unresolved facings after applying the latest review, alongside reviewer-identified category mismatches. Stale concurrent edits receive 409 and the UI reloads the latest review without applying the rejected edit. Errors return a stable `code`. Invalid media and geometry receive 422, oversized streamed bodies 413, unsupported representations 415, saturation 429, inaccessible records 404 and expired previews 410 where the owned record still exists.

A streamed JSON envelope is limited to about 10.7 MiB and a 12-second read deadline. Each still JPEG or PNG is limited to 4 MiB encoded, 10 MP decoded, 120 px per minimum side, 5,000 px per maximum side and 8:1 aspect ratio. The service checks the dimensions before decoding pixels. Admission limits one inspection in flight and 20 starts per minute across the local worker. The record store limits 100 inspections and 32 review versions per facing. The SQL transaction matches owner and version, then appends one event. A ready report and all previews commit together. Rerun interrupted or failed analysis after the failure appears.

| Data | Destination | Retention and control |
| --- | --- | --- |
| Original JPEG/PNG | Local browser and analysis memory | Cleared by the app on success. No original files written by the server |
| Metadata-free JPEG previews | Owned local SQLite rows | 24 hours. Mask removes areas outside the chosen shelf; pixels inside the ROI can still be sensitive |
| Manifest, corners, model run, findings and reviews | Owned local SQLite records | 30 days. Startup and periodic purge. Explicit deletion cascades. Export downloads findings and excludes image bytes |

SQLite schema version 2 applies [migrations/v2.sql](../backend/store/migrations/v2.sql) over [migrations/v1.sql](../backend/store/migrations/v1.sql). The upgrade adds a nullable observed category to review events. A real SQLite migration test preserved the existing prediction, review version and preview, and confirmed repeated initialization. It keeps capture, geometry and immutable prediction metadata in the report and stores previews and version events separately. The service uses `.local/shelf.sqlite3`. Tests use temporary repository-local databases. No environment file, remote storage, network egress from the app, billing, native release, queue service or shared-database rollout applies. The owner is responsible for local filesystem access and any copies of downloaded reports.

## 4. Review workspace

On a wide screen, compare two image panels above a semantic findings table. At 320 CSS px, the images stack and the findings reflow into readable rows with their review buttons. The wider evaluation table uses a keyboard-focusable scrolling region. Keyboard controls include skip navigation, numeric corner coordinates, image view, zoom, category filter, explicit review buttons and review form controls. A focused review heading connects each action to its facing and the outline highlights the selection. Gap outlines are dashed. Text labels, scores and evidence reasons duplicate the image cues. The web content file supplies authored copy and the build bundles the same validated default. English is the sole supplied locale.

Two directions considered were a fixed visual editor with a persistent sidebar and a review page with images above a table. The review page preserves comparison width and allows the table to reflow and group with its controls. References reviewed November 27, 2026. CVAT supplied the image-and-linked-region pattern, Label Studio supplied the region/details workflow, and W3C supplied semantic table guidance. The app uses original styling, data and components. [CVAT editor](https://docs.cvat.ai/docs/annotation/annotation-editor/) · [Label Studio annotation interface](https://labelstud.io/videos/annotation-ui-update/) · [W3C tables tutorial](https://www.w3.org/WAI/tutorials/tables/)

Support target is current Chromium on Windows with keyboard and pointer. Desktop Edge and simulated 320 px reflow were exercised. Touch and other browser engines, OS assistive technology and physical phone workflows need separate observation. Loopback mode works without internet after installing dependencies and building. If the local service becomes unavailable, pending fetches and failed review attempts show recovery feedback. Direct camera and continuous-stream states are inapplicable.

## 5. Model card and evaluation

**Task and versions.** `brightness-v1` labels a facing as a potential gap when 73% or more of the inner crop reaches gray level 143. `appearance-v1` standardizes five cues and fits regularized logistic regression on the train split. Cues are Canny edge density, saturation fraction, deep-shadow fraction, clipped-highlight fraction and grayscale tonal spread. The inference threshold is 0.5. Each score describes evidence for a gap. Treat it as an uncalibrated score. Glare, shadows and scores near the decision threshold carry explicit uncertainty. The model receives rectified 720 × 360 pixels and a 12 px margin on each facing crop. OpenCV runs with one CPU thread. [Geometric transformations used by the project](https://docs.opencv.org/4.13.0/da/d54/group__imgproc__transform.html)

The fitted artifact [appearance-v1.json](../data/appearance-v1.json) records the complete scaling and coefficients, fitted scene IDs and threshold. The held-out [results](../data/evaluation-v1.json) record data and weight SHA-256, CPU, tool versions, timing settings and per-facing scores. There are no downloaded weights or external datasets. Runtime licenses from the tested releases include Apache 2.0 for the OpenCV wheel, BSD-family and bundled component licenses for NumPy, MIT-CMU for Pillow, MIT for FastAPI and React and BSD-3-Clause for Uvicorn. Wheel and npm metadata carry transitive notices. Repository licensing remains an owner decision.

**Hypothesis.** Appearance cues can recover a bright glare false alarm and a shadow miss, with a latency cost and possible new package errors. On nine held-out synthetic images, there were 13 gap and 14 occupied labels and zero excluded scenes.

| Detector | Gap precision / recall | Occupied precision / recall | False alarms / missed gaps | One-thread wall p50 / p95 |
| --- | --- | --- | --- | --- |
| Brightness baseline | 11/14 = 78.6% / 11/13 = 84.6% | 11/13 = 84.6% / 11/14 = 78.6% | 3 / 2 | 4.032 / 5.359 ms |
| Appearance classifier | 12/15 = 80.0% / 12/13 = 92.3% | 11/12 = 91.7% / 11/14 = 78.6% | 3 / 1 | 5.760 / 6.993 ms |

The supplemental [two-row challenge](../data/challenge-results-v1.json) uses a single 960 × 840 image with separately calibrated rows at different shelf heights. Both frozen detectors correctly labeled two gaps and four occupied facings, with zero false alarms and zero misses. This small result stays separate from the primary test split. The reviewer flagged the intentionally misplaced pantry product at upper A3 and the flag survived reload. Category recognition accuracy was outside this experiment. [Category review](evidence/category-review.png)

The classifier recovered the glare false alarm and the shadow miss, added a plain-package false alarm, and shared the low-detail false alarms and the occlusion miss. A foreground obstruction adds package-like edges and dark pixels over an empty facing. An overexposed package gives the classical baseline more bright pixels than its gap threshold. [Glare review](evidence/glare-review.png) · [Occlusion review](evidence/occlusion-narrow.png)

Source polygon raster IoU averaged 1.0 using coordinates quantized to 1/16 px on the source lattice. This measures agreement for the given planogram and known corners. There is no learned localization, mask or object detection mAP. Early use of convex polygon intersection returned inaccurate overlap for near-identical rounded polygons, so the evaluator uses raster masks with positive and disjoint regression controls.

Measurements used Ryzen 7 7840HS, Windows 11, Python 3.13.15, OpenCV 4.13.0 and NumPy 2.5.5. The 860 × 490 images were already decoded. Timing includes rectification, facing measurement and decision, with 15 runs per held-out scene and a separate first call. Baseline and classifier first calls were 5.444 ms and 5.882 ms, and serial means were 243.4 and 169.3 images/s. The proposed synthetic p95 budget is 40 ms. These are local wall timings on a CPU path. JPEG decoding, network, storage, high-resolution throughput, CPU utilization and peak resident memory were not measured by this benchmark. Grouped synthetic evaluation does not establish field accuracy. A workflow experiment saved editor elapsed time and measured the same automated keyboard correction end to end. See [browser timing evidence](evidence/review-time.json). Human review time is pending.

## 6. Verification and handoff

| Milestone | Acceptance and owner | Evidence and remaining risk |
| --- | --- | --- |
| M0 | Scene-group isolation, label and provenance in [manifest](../data/scenes-v1.json) | 18 original fixture hashes, six training scenes, two validation scenes and nine test scenes. Shared renderer limits generalization |
| M1 | Known warp, source overlay and glare failure in [geometry tests](../tests/test_geometry.py) | 0.05 px tolerance met. Brightness predicted both A1 and A2 as gaps in the first example |
| M2 | Reproducible classical vs fitted comparison in [training](../tools/train.py) and [evaluation](../tools/evaluate.py) | CPU comparison, both a baseline and a classifier failure, synthetic-only results |
| M3 | Versioned review, retained predictions, comparison and download in [API tests](../tests/test_api.py) and [Edge tests](../tests/browser/journey.spec.ts) | Bounded corrupt/chunked input, session denial and one accepted concurrent edit. Reload preserved the corrected label |
| M4 | Per-class scores, false alarms/misses, alignment, timing in [results](../data/evaluation-v1.json) | 27 held-out facings plus six supplemental facings on one two-row shelf, both detector latencies and scripted review timing. Human-time and field validation pending |
| M5 | [Walkthrough](../README.md), screenshots, case study and owner exercises | Inspected screenshots and performed the local flow. Owner narration, teach-backs and sign-off pending |

**November 27, 2026 ledger handoff.** CV‑03 started on unborn local `main` with the standard, starter and dependency lock untracked. Git had no configured remote. Verified the starter's port 8030 liveness. The implementation remains in this checkout. Local checks used Windows 11 x64, Python 3.13.15, Node 22.13.1 and Edge 158.0.4370.45. Ruff, pip dependency consistency, npm production build, 22 Python tests and five Edge journeys passed. Runtime Python statement coverage was 98.17% with 93.64% branch coverage. Browser workflow and axe checks ran in Edge. Python function coverage, frontend coverage thresholds and changed-code duplication were not measured. npm audit and PyPI release advisory lookup returned zero reported advisories within their package scopes. Native binary review, independent manual accessibility, hosted CI, host rollback, store submission and publication remain outside the measured checks. A controlled signature scan of source and artifacts reported zero matches in its supported patterns. The Mermaid diagram parsed and the local documentation targets resolved. The regenerated manifest and model matched their original SHA-256 hashes. The shared ledger can record local implementation and verification with owner approval pending.

For a fresh quality run after the README setup

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend/requirements-dev.lock.txt
npm.cmd run check
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m tools.audit_python
npm.cmd audit --audit-level=moderate
npm.cmd run build
npm.cmd run test:browser
```

## 7. Owner learning checkpoints

All six require the owner's own explanation and evidence. Use the code and screenshots as reference material for the walkthrough.

| Checkpoint | Exercise |
| --- | --- |
| M0 · Ground truth and leakage | Find the two `glare` entries in the manifest. Explain why the occupied A1 label survives glare and why those captures stay in one split. Propose a new whole scene for evidence. |
| M1 · Rectification versus scoring | In `test_geometry.py`, map A1 into the rectified raster, then back. Predict what would happen if two corners were swapped. Explain how you would distinguish an alignment error from the glare scoring error. |
| M2 · Appearance cues and tradeoff | Trace the five features in `backend/vision/facings.py` into the saved coefficients. Explain which cue distinguishes overexposure from plain packaging and why the same classifier still misses an occluded gap. |
| M3 · Review and conflict | Correct A1 and reload. Inspect the export for the original prediction and version 1 review. Explain why two writes with expected version 0 result in just one committed event. |
| M4 · Metrics | Compute baseline gap recall and the classifier's false-alarm count from the per-facing rows. Explain what the pixel IoU measures. Use the two-row sample to explain why a category observation and a gap prediction answer different questions. Time your own A1 correction and record how it differs from the scripted timing. |
| M5 · Narrated demo | Walk through the glare false alarm and occlusion miss. Explain the privacy boundary, why a different shelf layout needs calibration and what evidence you would require before using this with store photos. |

## 8. Version 2 plan and progress

Version 2 turns the synthetic three-facing demo into a tool for real shelf photos. Work happens on branch
`v2/real-product`, started from `origin/main` at `7dfc4e5` on 2026-11-30.

| Step | Done when | Status | How it was checked |
| --- | --- | --- | --- |
| Engineering baseline | TypeScript, ESLint (React Hooks, jsx-a11y), pytest, ruff, mypy, coverage gates, capability packages, CI workflow, `npm run check` | Done 2026-11-30 | See the check record below |
| Real data | SKU-110K fetch with SHA-256, licensed shelf photos, annotation guide, frozen split | Done 2026-11-30 | SKU-110K hash pinned; 12 Commons photos hash-checked in tests; 40/120 val/test images frozen before tuning; 44 drafted gap labels (human check pending); Roboflow sets need your account |
| Detection pipeline | Zero-shot detector (ONNX on CPU), tiling + NMS, shelf rows, gap candidates | Open | |
| Planogram matching | Data-driven planogram, image embeddings, possibly-misplaced candidates | Open | |
| Real evaluation | mAP@0.5, gap precision/recall, latency on a frozen real test split | Open | |
| Demo mode and container | `SHELF_MODE=demo`, Dockerfile, compose file, local smoke test | Open | |
| Documentation and exercises | README, user guide, architecture rewrite, learning pages, `exercises/` | Open | |

**Backend packages.** `backend/api` (HTTP boundary and routes), `backend/inspection` (commands, sample catalog,
analysis and totals), `backend/vision` (geometry, media decoding, facing scorers), `backend/store` (SQLite and
migrations). Imports flow api → inspection/store → vision; `backend/settings.py` holds shared paths.

**Check record, 2026-11-30, Windows 11 x64, Python 3.13.15, Node 22.13.1, Edge.** ruff: no findings. mypy (strict
for `backend/` and new tools; the legacy synthetic-fixture scripts in `tools/` allow untyped signatures): no
issues in 24 files. pytest: 22 passed, backend branch coverage 97.36% (gate 90%). Vitest: 27 passed; statements
91.55%, branches 87.26%, functions 91.44%, lines 93.37% (gates 90/85/90/90; branches sit below the 90% target until
the review UI is rebuilt for real photos). ESLint and `tsc --noEmit`: no findings. Production build passed. Five Edge
journeys with axe scans passed against the TypeScript build. `npm audit`: 0 vulnerabilities (after moving
typescript-eslint to 8.74.0 for a moderate `minimatch` advisory). PyPI advisories for both locks: 0. The CI
workflow has not run on GitHub yet (nothing is
pushed).
