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
| [`data/annotations/commons-gaps-v1.json`](../data/annotations/commons-gaps-v1.json) | 8 Commons photos | 44 gaps, 26 ignore regions | Drafted by the coding agent from gridded views on 2026-11-30. A person should check them (see the open tasks in the README) |

The Commons gap labels are a first draft. Treat results on them as indicative until someone has checked each box
against the photo with this guide.
