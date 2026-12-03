# Dataset and model register

Every image set and model this project uses, where it comes from, and what you may do with it. Nothing listed as
"not redistributed" is committed to Git, copied into the container image, or shown in the README or user guide.

## Datasets

| Dataset | Source and author | License | Used for | Redistributed? |
| --- | --- | --- | --- | --- |
| SKU-110K (fixed release) | [eg4000/SKU110K_CVPR19](https://github.com/eg4000/SKU110K_CVPR19), Trax Retail and the paper authors | "Provided for the exclusive use by the recipient and solely for academic and non-commercial purposes" (README, checked 2026-11-30) | Product-box evaluation; optional training | No. `python -m tools.fetch_sku110k` downloads it into the git-ignored `.cache/` |
| Wikimedia Commons shelf photos | 12 files, authors listed below | CC0, CC BY 2.0/4.0, CC BY-SA 3.0/4.0 (per file) | Gap evaluation, category reference images, demo samples | Yes, in `data/photos/`, with attribution |
| Synthetic three-facing shelves | Rendered by `tools/fixtures.py` in this repository | MIT (this project) | Baseline fixtures and tests | Yes, `data/fixtures/` |
| Your own shelf photos | You | Record permission for each photo | Independent scoring, awaiting captures | Keep private unless publication is permitted; see [photo protocol](photo-protocol.md) |

### SKU-110K

- Archive: `SKU110K_fixed.tar.gz`, 12,196,152,718 bytes. The publisher lists no checksum; the first complete download
  (2026-11-30) pinned SHA-256 `fd40deee21044af97804d6583e62d43f7b317c46c70153a5fb427bd26438c226` in
  [`data/datasets/sku110k.json`](../data/datasets/sku110k.json). Later downloads must match.
- Content: 11,762 photos of store shelves from many countries, one class (`object`, a product facing), axis-aligned
  boxes in CSV files. The publisher fixes the train, validation and test splits.
- Frozen evaluation subsets ([`data/datasets/sku110k-eval.json`](../data/datasets/sku110k-eval.json)): 40 validation
  images (6,319 boxes) for tuning and 120 test images (17,567 boxes) for the reported result, drawn once with seed
  20261130 before any tuning.
- Subjects: shelves and products. Shoppers appear rarely and at the edges. Never publish a frame.
- Retention: only on the machine that downloaded it. Deleting the download cache removes the local copies.
- Gaps in coverage: dense, well-stocked shelves dominate; empty shelves are rare and there are no gap labels.

### Wikimedia Commons photos

Chosen on 2026-11-30 from the categories "Supermarket shelves" and "Empty shelves during the COVID-19 pandemic":
frontal shelf views with no identifiable people. `python -m tools.fetch_photos` re-downloads them and checks each
SHA-256 against [`data/photos/photos.json`](../data/photos/photos.json). Stored at Commons' standard rendering sizes
(960–1,920 px wide).

| File | Use | Author | License | Source |
| --- | --- | --- | --- | --- |
| `tesco-easter-eggs.jpg` | Exploratory gap scoring | Philafrenzy | CC BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Easter_eggs_but_no_toilet_paper,_Tesco,_north_London_7_March_2020.jpg) |
| `nj-jars.jpg` | Exploratory gap scoring | Jedimentat44 | CC BY 2.0 | [Commons](https://commons.wikimedia.org/wiki/File:2020-03-09_%E2%80%94_Empty_shelves_NJ_11.jpg) |
| `consum-pasta.jpg` | Exploratory gap scoring | Pacopac | CC BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:2020-03-14_Desabastiment_a_Consum_Rafelbunyol_per_compra_compulsiva_pel_COVID-19_07.jpg) |
| `pekela-toilet-paper.jpg` | Exploratory gap scoring | Donald Trung Quoc Don | CC BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Nearly_empty_toilet_paper_shelves,_Nieuwe_Pekela_%282020%29.jpg) |
| `woking-bare-shelves.jpg` | Exploratory gap scoring | Owen Blacker | CC0 | [Commons](https://commons.wikimedia.org/wiki/File:Bare_shelves_at_Sainsbury%27s_in_Woking,_16_March_2020_%2811%29.jpg) |
| `london-drugs-toilet-paper.jpg` | Exploratory gap scoring | GoToVan | CC BY 2.0 | [Commons](https://commons.wikimedia.org/wiki/File:Toilet_paper_shortage_@_London_Drugs_%2849673167233%29.jpg) |
| `bevorratung.jpg` | Gap tuning | BlueBreezeWiki | CC BY-SA 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:200313-Bevorratung-02.jpg) |
| `coke-shelves.jpg` | Gap tuning | Dan Keck | CC0 | [Commons](https://commons.wikimedia.org/wiki/File:Empty_Coke_shelves_%2849665875596%29.jpg) |
| `energy-drinks.jpg` | Category reference (drinks) | AlienFood | CC BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Energydrinks.jpg) |
| `candy.jpg` | Category reference (snacks) | Nielsoncaetanosalmeron | CC BY 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Candy_products_displayed_in_a_supermarket.jpg) |
| `spices.jpg` | Category reference (pantry) | Friedrich Haag | CC BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Gewuerze_003_2024_08_07.jpg) |
| `honey.jpg` | Category reference (pantry) | culinary123 | CC BY-SA 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:Honey_selection_at_supermarket.jpeg) |

Brand names and logos on packaging belong to their owners and appear only because they are on the shelves
photographed. CC BY-SA files stay under CC BY-SA when cropped or resized.

Gap labels for the eight gap photos are in
[`data/annotations/commons-gaps-v1.json`](../data/annotations/commons-gaps-v1.json) (44 gaps, 26 ignore regions).
The boxes are project drafts awaiting an independent check; see the [annotation guide](annotation-guide.md).

## Models

| Model | Source | License | How it is used | Redistributed? |
| --- | --- | --- | --- | --- |
| OWLv2 base, patch 16, ensemble | [google/owlv2-base-patch16-ensemble](https://huggingface.co/google/owlv2-base-patch16-ensemble), revision `cfd3195b` | Apache-2.0 | Zero-shot product and empty-shelf detection | No. `python -m tools.export_models` downloads the weights and writes `models/owlv2-image.onnx` |
| DINOv2 small | [facebook/dinov2-small](https://huggingface.co/facebook/dinov2-small), revision `ed25f3a3` | Apache-2.0 | Product-crop embeddings for category matching | No. Exported to `models/dinov2-small.onnx` by the same command |
| RT-DETR-R18 (planned fine-tune) | [PekingU/rtdetr_r18vd](https://huggingface.co/PekingU/rtdetr_r18vd_coco_o365), revision `386c4385` | Apache-2.0 | Optional training on academic, noncommercial data | No |

[`models/manifest.json`](../models/manifest.json) records each exported file's SHA-256 and the largest difference
from PyTorch on a fixed input. The weights retain the [Apache-2.0 terms](https://www.apache.org/licenses/LICENSE-2.0).
The local demo image includes the two pretrained ONNX models. Upstream Safetensors SHA-256 values:

| Publisher | Weight SHA-256 |
| --- | --- |
| Google, OWLv2 | `e1e130b9e404cf91a75ad45644c1da9d7fa5284085eecc864266a6923efb99e7` |
| Meta, DINOv2 | `ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1` |

## Derived data in this repository

| File | What it is | Made from | Licence |
| --- | --- | --- | --- |
| `data/gallery/crops-v1.json` | Product boxes on the Commons photos with a category each | Product detector output and region rules in `backend/evaluation/categories.py` (program-derived; independent check pending) | Follows each source photo |
| `data/gallery/gallery-v1.npz` | 160 DINOv2 embeddings (40 per category) used by the app | Crops from the reference photos | Follows each source photo |
| `data/gallery/heldout-v1.npz` | Embeddings of the tuning and constructed-comparison crops | Crops from the held-out photos | Follows each source photo |
| `data/planograms/household-bay-demo.json` | A layout invented for the Tesco sample to show the feature | Written for this project | MIT |
| `data/*-settings.json` | Detector, gap and matching settings chosen on tuning data | Evaluation tools | MIT |
| `data/results/*.json` | Measured results | Evaluation tools; SKU-110K results contain numbers only, no images | MIT |
| `docs/evidence/failures/*.jpg`, `docs/media/*` | Annotated screenshots and failure panels | Commons photos and app screenshots | Follows each source photo |
