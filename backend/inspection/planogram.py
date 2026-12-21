"""Data-driven planograms: which product category each part of each shelf row should hold.

A planogram file lists rows from top to bottom. Each row lists segments from left to right, each with an expected
category and its approximate share of the row's width. Detected rows are matched to planogram rows by height:
the space from the top of the highest product to the bottom of the lowest is split evenly between the planogram's
rows. This keeps one over-split detected row from shifting every row below it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.settings import DATA
from backend.vision.boxes import Boxes

Category = Literal["pantry", "drinks", "snacks", "household", "other"]
PLANOGRAMS = DATA / "planograms"


class Segment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    category: Category
    share: Annotated[float, Field(gt=0, le=1)]


class PlanogramRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    segments: Annotated[list[Segment], Field(min_length=1, max_length=12)]

    @model_validator(mode="after")
    def shares_add_up(self) -> PlanogramRow:
        if abs(sum(segment.share for segment in self.segments) - 1) > 0.01:
            raise ValueError("segment shares in a row must add up to 1")
        return self


class Planogram(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: Annotated[str, Field(pattern=r"^[a-z0-9-]{3,40}$")]
    version: int
    title: str
    note: str
    rows: Annotated[list[PlanogramRow], Field(min_length=1, max_length=12)]

    def expected(self, boxes: Boxes, width: float) -> list[str]:
        """Expected category for each product box, from its centre's row band and horizontal position."""
        if len(boxes) == 0:
            return []
        top, bottom = float(boxes[:, 1].min()), float(boxes[:, 3].max())
        span = max(bottom - top, 1.0)
        out: list[str] = []
        for x1, y1, x2, y2 in boxes:
            band = min(int((((y1 + y2) / 2) - top) / span * len(self.rows)), len(self.rows) - 1)
            position = min(max(((x1 + x2) / 2) / max(width, 1.0), 0.0), 1.0)
            cumulative = 0.0
            category = self.rows[band].segments[-1].category
            for segment in self.rows[band].segments:
                cumulative += segment.share
                if position <= cumulative:
                    category = segment.category
                    break
            out.append(category)
        return out


def available() -> dict[str, Planogram]:
    planograms = {}
    for path in sorted(PLANOGRAMS.glob("*.json")):
        planogram = Planogram.model_validate_json(path.read_text(encoding="utf-8"))
        planograms[planogram.id] = planogram
    return planograms


def load(planogram_id: str, folder: Path = PLANOGRAMS) -> Planogram:
    for path in folder.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("id") == planogram_id:
            return Planogram.model_validate(data)
    raise KeyError(planogram_id)
