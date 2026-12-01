# Dataset leakage between near-duplicate photos

A model that has seen a photo, or a near-copy of it, will look better on it than on a new shelf. If test photos
leak into training or tuning, the reported accuracy describes memory, not skill.

## How leakage sneaks in on shelves

- **Bursts.** People take three photos of the same shelf seconds apart. Put one in training and one in testing and
  the test is nearly a repeat.
- **Same shelf, different day.** The products and layout barely change. The shelf, not the photo, is the unit.
- **Tuning on the test set.** Picking a threshold, a prompt or a setting because it looks good on the test photos
  leaks too, just more slowly.

## What this project does

- **Split by shelf or source, never by photo.** Your own photos go into the evaluation or the reference set as
  whole shelves ([photo protocol](../photo-protocol.md)).
- **Freeze the test set first.** The 120 SKU-110K test images and 40 validation images were drawn once, with a
  fixed seed, before any tuning ([`data/datasets/sku110k-eval.json`](../../data/datasets/sku110k-eval.json)). The
  evaluation tool refuses to score test until settings exist that were chosen on validation
  ([`tools/evaluate_products.py`](../../tools/evaluate_products.py)).
- **Separate photos per job.** Category references come from photos that are not used to test matching
  ([`backend/evaluation/categories.py`](../../backend/evaluation/categories.py)), except that the Tesco photo
  supplies both household references (paper towels) and household test crops (nappies). That is a known weakness,
  recorded with the result.
- **Report when the line was crossed.** After the first gap test run, a screenshot of a *test* photo suggested
  grouping rows by bottom edge. The choice was then made on validation photos, but the idea came from the test set,
  so both test runs are kept in [`data/results/gaps-commons-test.json`](../../data/results/gaps-commons-test.json).
  The change made no real difference on test (F1 0.53 → 0.52 for the one-pass profile).

## A quick check you can run

If two photos in different splits look alike, compare their embeddings: a cosine similarity above about 0.95 for
whole-photo DINOv2 embeddings usually means the same scene. Treat such pairs as one shelf and keep them together.
