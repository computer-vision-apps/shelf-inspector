"""Validated transport records for inspection and reviewer intent."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    field_validator,
    model_validator,
)

from backend.media import MAX_BYTES

Label = Literal["gap", "occupied", "unknown"]
Action = Literal["accept", "reject", "correct"]
Reason = Literal["confirmed", "glare", "occlusion", "shadow", "packaging", "geometry", "other"]
ObservedCategory = Literal["pantry", "drinks", "other"]
Detector = Literal["brightness-v1", "appearance-v1"]
Coordinate = Annotated[FiniteFloat, Field(ge=0, le=5000)]
Encoded = Annotated[str, Field(min_length=4, max_length=4 * ((MAX_BYTES + 2) // 3))]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Upload(Contract):
    image: Encoded
    corners: list[tuple[Coordinate, Coordinate]] = Field(min_length=4, max_length=4)
    captured_at: datetime | None = None

    @field_validator("captured_at")
    @classmethod
    def timestamp_has_offset(cls, value):
        if value is not None and value.utcoffset() is None:
            raise ValueError("capture time requires an offset")
        return value


class Submission(Contract):
    planogram: Literal["demo-3-v1"] = "demo-3-v1"
    detector: Detector = "appearance-v1"
    sample: Literal["glare", "occlusion", "challenge-upper", "challenge-lower"] | None = None
    before: Upload | None = None
    after: Upload | None = None
    authorized: bool = False

    @model_validator(mode="after")
    def validate_sources(self):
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
    def validate_label(self):
        if (self.action == "correct") != (self.label is not None):
            raise ValueError("only correct takes a label")
        return self
