# Annotation guide

How to draw the boxes that the evaluation compares against. Files use the [COCO detection
format](https://cocodataset.org/#format-data): `bbox` is `[x, y, width, height]` in pixels of the stored image, with
the origin at the top-left corner.

## Labels

**Product facing.** One product you can see from the front, as a shopper would pick it. Draw the tightest box
around the visible front. Two identical packs side by side are two facings. A stack of packs you cannot tell apart
is one facing. Price tags, shelf edges, signs and dividers are not products.

**Gap.** A stretch of shelf where products belong but none stand. Draw it from the last product on the left to
the first product on the right, and from the shelf surface up to the height the neighbouring products reach (or up
to the shelf above when the whole shelf is bare). Mark a gap only when it is at least as wide as one typical product
on that shelf. One continuous empty stretch is one gap, however long.

**Ignore.** A region you cannot judge fairly, stored with `iscrowd: 1`:

- spaces narrower than about one product (a single empty slot is easy to argue either way);
- a sign, hanging display or object in front of the shelf that hides what is behind it;
- the far end of an aisle where shelves meet the camera at a grazing angle;
- shelves cut off by the photo's edge;
- other bays that are not the subject of the photo.

The evaluation drops any prediction whose centre falls in an ignore region, so it counts neither as right nor as
wrong.

## Checks before you save

1. Every gap is at least one product wide and has products, a shelf edge or the bay's end on both sides.
2. Gaps do not overlap each other. Gaps may touch ignore regions.
3. Nothing in the photo identifies a person. If someone is visible, blur them first or leave the photo out.
4. The file name, width and height in `images` match the stored image.

## Where the current labels come from

| File | Images | Labels | Who drew them |
| --- | --- | --- | --- |
| SKU-110K CSV files | Store shelves (not redistributed) | Product facings | The dataset authors |
| [`data/annotations/commons-gaps-v1.json`](../data/annotations/commons-gaps-v1.json) | 8 Commons photos | 44 gaps, 26 ignore regions | Project drafts drawn from gridded views on 2026-11-30. Independent check pending |

The Commons gap labels are a first draft. Treat results on them as indicative until someone has checked each box
against the photo with this guide.

The crop categories in the placement replay come from program rules. Independent gap and placement labels are
currently absent.

## Independent placement labels

Give a second reviewer the frozen photos and their real shelf layouts. Ask them to mark every visible facing in
each photo, including correctly placed products and photos with no violations. Keep predictions from the reviewer
until they have saved the labels. Record violations as you find them against an actual planogram. Keep deliberate
swaps in a separate constructed comparison.

Save a private JSON array with one entry per frozen photo. Each entry has `sha256` (of the exact uploaded bytes),
`labeler` (a reviewer code), `blind: true` and `facings`. A facing has `box` in source pixel coordinates
`[left, top, right, bottom]`, `observed` and `expected`. Use `pantry`, `drinks`, `snacks`, `household` or
`other`. Use `null` for a category you cannot determine. If the photo has no facings, supply an empty array.

After labeling, run each photo with its registered layout and download **Export findings**. Put private layouts
under `data/planograms/` in a private copy of the app, and pass their directory to the scorer. The evaluator
matches detections to labels one-to-one at IoU ≥ 0.5 in descending detection-score order. It reports raw
confusion counts by observed category, photo and facing totals, abstentions, ignored facings and unmatched flags.
A missed detection or unsupported expected category counts as an abstention. Recall includes abstained violations.
Precision includes flags without a matched facing. A zero denominator gives an unmeasured value.

Example using synthetic inputs. Real scores are pending independent labels.

```powershell
.\.venv\Scripts\python.exe -m tools.placement_holdout score .local/holdout/frozen.json --labels .local/holdout/labels.json --exports .local/holdout/report.json --layouts data/planograms
```
