"""Validated commands for starting an inspection and recording a reviewer decision."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StrictBool, field_validator, model_validator

from backend.inspection.planogram import available
from backend.vision.facings import FacingDetector
from backend.vision.media import MAX_BYTES

Label = Literal["gap", "occupied", "unknown"]
Action = Literal["accept", "reject", "correct"]
Reason = Literal["confirmed", "glare", "occlusion", "shadow", "packaging", "geometry", "other"]
ObservedCategory = Literal["pantry", "drinks", "snacks", "household", "other"]
Sample = Literal["glare", "occlusion", "challenge-upper", "challenge-lower", "shelf-vitamins", "shelf-chiller",
                 "shelf-household", "shelf-drinks"]
Detector = FacingDetector | Literal["owlv2-zero-shot"]
Coordinate = Annotated[FiniteFloat, Field(ge=0, le=5000)]
Encoded = Annotated[str, Field(min_length=4, max_length=4 * ((MAX_BYTES + 2) // 3))]


def planogram_ids() -> set[str]:
    return set(available())


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Upload(Contract):
    image: Encoded
    corners: list[tuple[Coordinate, Coordinate]] = Field(min_length=4, max_length=4)
    captured_at: datetime | None = None

    @field_validator("captured_at")
    @classmethod
    def timestamp_has_offset(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("capture time requires an offset")
        return value


class Submission(Contract):
    planogram: Annotated[str, Field(pattern=r"^[a-z0-9-]{3,40}$")] = "demo-3-v1"
    detector: Detector = "appearance-v1"
    sample: Sample | None = None
    before: Upload | None = None
    after: Upload | None = None
    authorized: bool = False
    aligned_demo_layout: StrictBool = False

    @model_validator(mode="after")
    def validate_sources(self) -> Self:
        shelf = self.detector == "owlv2-zero-shot"
        if shelf == (self.planogram == "demo-3-v1"):
            raise ValueError("the fixture planogram goes with the facing scorers")
        if shelf and self.planogram != "none" and self.planogram not in planogram_ids():
            raise ValueError("unknown planogram")
        if not shelf and self.sample and self.sample.startswith("shelf-"):
            raise ValueError("photo samples need the product detector")
        if self.sample:
            if self.before or self.after:
                raise ValueError("choose one source")
        elif not (self.before and self.authorized):
            raise ValueError("before image and authorization required")
        if self.before and self.after:
            first, second = self.before.captured_at, self.after.captured_at
            if (first is None) != (second is None) or (first is not None and second is not None and second <= first):
                raise ValueError("use two ordered timestamps or leave both blank")
        return self


class Review(Contract):
    version: Annotated[int, Field(strict=True, ge=0, lt=32)]
    action: Action
    label: Label | None = None
    reason: Reason
    observed_category: ObservedCategory | None = None
    elapsed_ms: Annotated[int, Field(strict=True, ge=0, le=600_000)] | None = None

    @model_validator(mode="after")
    def validate_label(self) -> Self:
        if (self.action == "correct") != (self.label is not None):
            raise ValueError("only correct takes a label")
        return self
