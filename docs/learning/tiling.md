# Tiling and coordinate mapping

The detector always sees a 960 × 960 image. A 3,000 × 4,000 shelf photo shrinks to a quarter of its size, so a
product 120 px wide becomes 30 px: about two of OWLv2's 16-pixel patches. Small products get lost.

**Tiling** cuts the photo into overlapping squares, runs the detector on each, and maps every box back.

## Planning the tiles

With `per_side = 2` and 20 % overlap on a 4,000 × 3,000 photo
([`plan_tiles` in backend/vision/tiling.py](../../backend/vision/tiling.py)):

- tile side = ⌈4,000 / (2 − 0.2)⌉ = **2,223 px**;
- columns start at x = 0 and x = 1,777; rows start at y = 0 and y = 777;
- four tiles, each shown to the model at 960 px: a scale of 960 / 2,223 = **0.43** instead of 0.24 for the whole
  photo, so products appear 1.8 times larger.

## Mapping back

A tile is padded at the right and bottom to a square of side `S`, then resized to 960. A box the model returns in
normalised centre-size form `(cx, cy, w, h)` becomes, in tile pixels, `(cx − w/2) × S` and so on
([`decode_boxes`](../../backend/vision/owlv2.py)); adding the tile's offset `(tile.x, tile.y)` gives photo pixels
([`to_source`](../../backend/vision/tiling.py)).

Example: tile at (1,777, 777), side 2,223. The model says `cx = 0.5, cy = 0.25, w = 0.04, h = 0.08`.
In tile pixels: x from (0.5 − 0.02) × 2,223 = 1,067 to 1,156, y from (0.25 − 0.04) × 2,223 = 467 to 645.
In the photo: x 2,844 to 2,933, y 1,244 to 1,422.

## Products cut by a tile edge

A product on the border between two tiles appears whole in one tile and cut in the other. The cut box overlaps
the whole one by less than 0.5 IoU, so NMS would keep both. The fix: drop boxes that touch an *inner* tile edge
(one shared with another tile), because the neighbour sees that product whole
([`inside_tile`](../../backend/vision/tiling.py)). The test
`test_detections_from_every_tile_land_on_the_source_objects` checks that 1 and 2 × 2 tiles give the same boxes.

## Is it worth it?

On the validation photos, 2 × 2 tiles raise AP@0.5 from 0.473 to 0.513 for 4.4 times the time per photo. For
*gaps* the extra detail did not help: on the exploratory gap photos the one-pass setting had the better F1 (see the
[evaluation](../evaluation.md)). The app's tiled setting uses a 2 × 2 grid; the public demo uses one pass.

## Try it

Exercise 3 asks you to write the model-to-photo mapping, including the padding step.
