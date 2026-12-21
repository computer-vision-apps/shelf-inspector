"""Exercise 3: from a tile back to the whole photo.

The detector sees one square tile at a time. A tile starts at (tile_x, tile_y) in the full photo and covers
`tile_side` x `tile_side` pixels (or less at the photo's edge). Before the detector sees it, the tile is padded at the
right and bottom to a square and resized to `model_size` x `model_size`.

The detector returns boxes in *model* pixels. Return the same box in *full-photo* pixels.
"""

Box = tuple[float, float, float, float]


def to_photo(box: Box, tile_x: int, tile_y: int, tile_side: int, *, model_size: int = 960) -> Box:
    raise NotImplementedError("Write this: see exercises/test_tiling.py")
