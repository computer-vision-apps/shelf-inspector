"""Exercise 4: group product boxes into shelf rows.

Products standing on the same shelf share roughly the same bottom edge (y2). Sort the boxes by y2. Start a new
row whenever a box's y2 is more than `tolerance` x (the median height of the boxes already in the current row)
away from that row's median y2.

Return the rows from top to bottom; each row is a list of box indices sorted from left to right (by x1).
"""

Box = tuple[float, float, float, float]


def group_rows(boxes: list[Box], tolerance: float = 0.5) -> list[list[int]]:
    raise NotImplementedError("Write this: see exercises/test_rows.py")
