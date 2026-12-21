import unittest
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

from backend.vision.geometry import CORNERS, projection, rectify
from backend.vision.media import MAX_BYTES, MediaError, decode, preview


def png(width, height):
    output = BytesIO()
    Image.new("RGB", (width, height), "blue").save(output, "PNG")
    return output.getvalue()


class MediaTest(unittest.TestCase):
    def test_encoded_and_decoded_limits(self):
        for data, code in [(b"", "media-size"), (b"x" * (MAX_BYTES + 1), "media-size"),
                           (b"\x89PNG\r\n\x1a\n", "invalid-media"), (png(5001, 120), "media-dimensions"),
                           (png(4000, 3000), "media-dimensions"), (png(120, 1000), "media-dimensions")]:
            with self.subTest(code=code), self.assertRaisesRegex(MediaError, code):
                decode(data)

    def test_rejects_animated_png_and_flattens_transparency(self):
        output = BytesIO()
        frame = Image.new("RGBA", (120, 120), (255, 0, 0, 0))
        frame.save(output, "PNG")
        pixels = decode(output.getvalue())
        self.assertEqual(pixels[0, 0].tolist(), [255, 255, 255])
        animated = BytesIO()
        frame.save(animated, "PNG", save_all=True, append_images=[Image.new("RGBA", frame.size, "red")], duration=100)
        with self.assertRaisesRegex(MediaError, "media-animation"):
            decode(animated.getvalue())

    def test_preview_strips_metadata_and_masks_surroundings(self):
        output = BytesIO()
        image = Image.new("RGB", (400, 200), "red")
        exif = image.getexif()
        exif[274] = 6
        exif[315] = "Private author"
        image.save(output, "JPEG", exif=exif)
        source = decode(output.getvalue())
        self.assertEqual(source.shape, (400, 200, 3))
        with Image.open(BytesIO(preview(source, [(20, 20), (180, 20), (180, 380), (20, 380)]))) as masked:
            self.assertFalse(masked.getexif())
            self.assertLess(max(masked.getpixel((0, 0))), 60)
            self.assertGreater(masked.getpixel((85, 85))[0], 200)

    def test_large_image_tiled_warp_matches_full_warp(self):
        image = np.random.default_rng(112).integers(0, 256, (1200, 1800, 3), dtype=np.uint8)
        corners = [(123, 110), (1579, 124), (1681, 1060), (91, 1118)]
        actual, _, _ = rectify(image, corners)
        expected = cv2.warpPerspective(image, projection(corners, CORNERS), (720, 360))
        # OpenCV can quantize interpolation at individual strip boundaries differently by one step.
        self.assertLess(float(np.mean(np.abs(actual.astype(float) - expected))), .01)
