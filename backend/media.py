"""Bounded raster input and metadata-free, region-masked previews."""
import hashlib
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 4 * 1024 * 1024
MAX_PIXELS = 10_000_000
FORMATS = ("JPEG", "PNG")


class MediaError(ValueError):
    pass


def decode(data):
    if not 0 < len(data) <= MAX_BYTES:
        raise MediaError("media-size")
    try:
        with Image.open(BytesIO(data), formats=FORMATS) as image:
            width, height = image.size
            if (min(width, height) < 120 or max(width, height) > 5000
                    or width * height > MAX_PIXELS or max(width, height) > 8 * min(width, height)):
                raise MediaError("media-dimensions")
            if getattr(image, "n_frames", 1) != 1:
                raise MediaError("media-animation")
            image.verify()
        with Image.open(BytesIO(data), formats=FORMATS) as image:
            upright = ImageOps.exif_transpose(image)
            if "A" in upright.getbands() or "transparency" in upright.info:
                canvas = Image.new("RGBA", upright.size, "white")
                upright = Image.alpha_composite(canvas, upright.convert("RGBA"))
            return cv2.cvtColor(np.asarray(upright.convert("RGB")), cv2.COLOR_RGB2BGR)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, OverflowError, TypeError) as e:
        raise MediaError("invalid-media") from e


def preview(image, corners=None):
    height, width = image.shape[:2]
    scale = min(1.0, 1200 / max(width, height))
    small = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))),
                       interpolation=cv2.INTER_AREA) if scale < 1 else image.copy()
    if corners is not None:
        mask = np.zeros(small.shape[:2], dtype=np.uint8)
        scaled = np.rint(np.array(corners) * [small.shape[1] / width, small.shape[0] / height])
        cv2.fillConvexPoly(mask, scaled.astype(np.int32), 255)
        # Remove the resampling fringe at the polygon boundary.
        mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
        small[mask == 0] = (45, 37, 31)
    ok, jpeg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 84])
    if not ok:
        raise MediaError("preview-failed")
    return jpeg.tobytes()


def asset(data, pixels, role, capture_time):
    height, width = pixels.shape[:2]
    return {"role": role, "width": width, "height": height, "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data), "captured_at": capture_time}
