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
  phone resolution is fine. For the evaluation, keep the originals in `.local/holdout/`.
- Turn off location tagging, or let the app strip it (it removes all metadata from previews).


## Freeze the photos before tuning

Reserve whole physical bays. A burst of photos or a return visit to the same shelf belongs in the same set.

1. Keep the images under `.local/holdout/`. Remove EXIF and GPS and check for faces, plates, reflections and
   financial details. Use the final JPEG or PNG the app will receive. Stay within 2,400 px on the long side
   and 4 MiB so the browser can send the same bytes.
2. Create a private `candidate.json` with `version: 1`, `frozen_on` (ISO date) and `captures` (array). Each
   capture has `sha256`, `bay` (a code for the physical bay), `captured_on` (ISO date), `source` (how you got the
   photo) and `rights` (the authorized uses). For placement, also include `layout_id` and `layout_sha256` for
   the exact `<layout_id>.json`.
3. Keep the entire bay out of gallery building and tuning. Check for near-duplicates yourself. The freeze
   command rejects exact matches with registered Commons and synthetic scene hashes and verifies layout files.
   Preserve the frozen manifest and record the code revision and settings hashes before any prediction.
4. Give the photos to a second reviewer without the predictions. Ask them to mark gaps, ignore regions and
   observed placements as described in the [annotation guide](annotation-guide.md). Keep the exploratory
   report intact and publish future scores only after the independent labels exist.

Example using synthetic inputs:

```powershell
.\.venv\Scripts\python.exe -m tools.placement_holdout freeze .local/holdout/candidate.json --output .local/holdout/frozen.json --layouts data/planograms
```

For a gap-only set, omit both layout fields and `--layouts`. The currently registered Commons photos have
already been used. The new split awaits consented photos.
