"""Group product boxes into shelf rows by their vertical position.

Boxes are visited from top to bottom by an anchor height: by default their bottom edge, because products standing
on one shelf share that edge even when their heights differ ("centre" uses the box centre instead). A box joins
the current row when its anchor lies within half a typical product height of the row's anchor; otherwise it starts
a new row. This works for photos taken roughly square-on to the shelf; a strongly tilted photo needs the
four-corner rectification first.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from backend.vision.boxes import Boxes


@dataclass(frozen=True)
class Row:
    index: int
    members: NDArray[np.int64]  # indices into the product boxes, left to right
    top: float
    bottom: float
    median_width: float


Anchor = Literal["bottom", "centre"]


def cluster_rows(boxes: Boxes, tolerance: float = 0.5, anchor: Anchor = "bottom") -> list[Row]:
    if len(boxes) == 0:
        return []
    centres = boxes[:, 3] if anchor == "bottom" else (boxes[:, 1] + boxes[:, 3]) / 2
    heights = boxes[:, 3] - boxes[:, 1]
    groups: list[list[int]] = []
    for index in np.argsort(centres, kind="stable"):
        if groups:
            current = groups[-1]
            centre = float(np.median(centres[current]))
            height = float(np.median(heights[current]))
            if abs(centres[index] - centre) <= tolerance * height:
                current.append(int(index))
                continue
        groups.append([int(index)])
    rows = []
    for number, group in enumerate(groups):
        members = np.asarray(sorted(group, key=lambda i: boxes[i, 0]), dtype=np.int64)
        widths = boxes[members, 2] - boxes[members, 0]
        rows.append(Row(number, members, float(np.median(boxes[members, 1])), float(np.median(boxes[members, 3])),
                        float(np.median(widths))))
    return rows
