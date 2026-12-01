# Taking your own shelf photos

Public photos cover only a few shelf types. Your own photos give the detector and the gap finder a fair test on
shelves it has never seen. Aim for 20–40 photos.

## Where you may take them

Only shelves you are allowed to photograph: your pantry, fridge, bookshelf, a garage shelf, or a shelf you stock
yourself for the purpose. **Do not photograph shops** unless the shop's manager has agreed in writing. No people, no
faces, no reflections of people in glass doors.

## What to vary

Take each shelf several times, changing one thing at a time. Keep a note of what you changed.

| Condition | How to create it | Photos |
| --- | --- | --- |
| Clean, square-on | Stand in front of the shelf, phone level, whole shelf in frame | 6–8 |
| Deliberate gaps | Remove 1, 2 and 3 neighbouring items from a full row | 6–8 |
| Whole empty shelf | Empty one shelf completely | 2–3 |
| Glare | Shoot glossy packs or a glass door with a light behind you | 3–4 |
| Tilt | Step to the side so the shelf recedes at 20–40° | 3–4 |
| Occlusion | Hold a hand, bag or sign in front of part of a row | 2–3 |
| Similar packaging | Put two near-identical products next to each other | 2–3 |
| Misplaced item | Put one item from another category in a row (a can among cereal boxes) | 3–4 |

Take a "before" and an "after" of the same shelf from the same spot for the comparison feature: move a few items
between the two shots.

## Camera settings

- Normal photo mode, no zoom, no portrait mode, no filters.
- JPEG or PNG, up to 25 MB. The browser shrinks photos to 2,400 px on the long side before sending them, so full
  phone resolution is fine. For the evaluation, keep the originals in `.cache/owner-photos/`.
- Turn off location tagging, or let the app strip it (it removes all metadata from previews).

## Splitting the photos

Keep every photo of one physical shelf together. Put whole shelves, not single photos, into either the
evaluation set or the reference set, so the test never sees a near-copy of a photo it learned from.

1. Copy the photos to `.cache/owner-photos/<shelf-name>/` (this folder is not committed).
2. Label gaps and products following the [annotation guide](annotation-guide.md), for example in
   [CVAT](https://github.com/cvat-ai/cvat) or [Label Studio](https://github.com/HumanSignal/label-studio), and export
   COCO JSON next to the photos.
3. Record each shelf in `docs/dataset-register.md` with the date, place type and conditions.
