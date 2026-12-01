# Dataset and model register

Every image set and model this project uses, where it comes from, and what you may do with it. Nothing listed as
"not redistributable" is committed to Git, copied into the container image, or shown in the README or user guide.

## Datasets

| Dataset | Source and owner | License | Allowed here | Redistributed? | Attribution |
| --- | --- | --- | --- | --- | --- |
| SKU-110K (fixed release) | [eg4000/SKU110K_CVPR19](https://github.com/eg4000/SKU110K_CVPR19), Trax Retail and the paper authors (Goldman et al., CVPR 2019) | "Provided for the exclusive use by the recipient and solely for academic and non-commercial purposes" (README, checked 2026-11-30) | Local product-box evaluation and owner-run training | No. Downloaded by `python -m tools.fetch_sku110k` into the git-ignored `.cache/` | Goldman, Herzig, Eisenschtat, Goldberger, Hassner. *Precise Detection in Densely Packed Scenes*, CVPR 2019 |

### SKU-110K details

- Archive: `SKU110K_fixed.tar.gz`, 12,196,152,718 bytes, from the S3 link in the publisher's README. The publisher
  lists no checksum, so the first complete download pins its SHA-256 in
  [`data/datasets/sku110k.json`](../data/datasets/sku110k.json). Later downloads must match.
- Content: about 11,762 photos of store shelves from many countries, with one class (`object`, a product facing) and
  axis-aligned boxes in CSV files. Train, validation and test splits are fixed by the publisher.
- Subjects: shelves and products. Shoppers appear rarely and at the edges. No consent records exist, so never
  publish a frame.
- Retention: keep only on the machine that downloaded it. Delete with `Remove-Item -Recurse .cache\datasets\sku110k`.
- Bias and gaps: dense, well-stocked shelves dominate; empty shelves are rare, and there are no gap labels.
