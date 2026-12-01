# Why dense shelves are hard, and how gaps fall out of rows

## Dense scenes

A typical SKU-110K photo holds about 147 products; some hold over 400. Four things make that hard:

1. **Tiny objects.** Shrunk to the model's input size, products are a few patches wide (see [tiling](tiling.md)).
2. **Identical neighbours.** Rows of the same bottle look like one long object, so a detector may box several
   bottles as one or skip some. One missed bottle in a full row looks exactly like a gap.
3. **Touching boxes.** Neighbours share edges. NMS must remove duplicates without removing neighbours.
4. **Query limits.** DETR-style models cap the number of boxes (300 for RT-DETR).

## From boxes to rows

Products standing on one shelf share their **bottom edge**, even when a tall bottle stands next to a short can.
[`cluster_rows`](../../backend/vision/rows.py) sorts boxes by bottom edge and starts a new row when the next box's
bottom is more than half a typical product height away. On the vitamin-shelf sample, grouping by box *centre*
split six shelves into 15 rows; grouping by bottom edge was chosen on the validation photos (F1 0.71 → 0.77 for
the one-pass profile).

## From rows to gaps

Within a row, sort the boxes left to right and look at the spaces between them
([`backend/vision/gaps.py`](../../backend/vision/gaps.py)):

- Row products at x = 0–100, 100–200, 400–500, 500–600; median width 100.
- Spaces: 200–400 (width 200).
- With `k = 2`, a gap must be at least 2 × 100 = 200 px wide: this one qualifies, ratio 2.0, score
  min(1, 2.0 / (2 × 2)) = **0.5**.

The settings chosen on the two validation photos are `k = 2`, rows that run the full width of the photo (so a bare
stretch at either end counts) and, for the one-pass profile, at least 3 products per row.

Then each space is checked for reasons to doubt it: clipped highlights (**glare**), lots of edges (**occluded**:
something is there that was not boxed), weak neighbouring detections (**low-confidence**), or support from the
detector's "empty shelf" prompt (**empty-detected**). Those reasons become the uncertainty shown next to each finding.

## What goes wrong

The [failure gallery](../evaluation.md#failure-gallery) shows the real cases: price tags boxed as products create
thin rows and thin false gaps; steep angles merge rows; fully bare bays have no products to build rows from.

## Try it

Exercises 4 and 5 ask you to group rows and find gaps yourself. The "debug this failure" exercise starts from the
price-tag case.
