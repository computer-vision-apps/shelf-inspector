"""Pixel-center coordinates in the upright source image and the rectified shelf raster."""

from collections.abc import Sequence

import cv2
import numpy as np
from numpy.typing import NDArray

SIZE = (720, 360)
CORNERS = [(0, 0), (719, 0), (719, 359), (0, 359)]
ROUND_TRIP_PX = 0.05

Point = Sequence[float]
Matrix = NDArray[np.float64]
Image = NDArray[np.uint8]


def projection(source: Sequence[Point], target: Sequence[Point]) -> Matrix:
    matrix = cv2.getPerspectiveTransform(np.asarray(source, dtype=np.float32), np.asarray(target, dtype=np.float32))
    return np.asarray(matrix, dtype=np.float64)


def map_points(points: Sequence[Point] | NDArray[np.float64], matrix: Matrix) -> NDArray[np.float64]:
    mapped = cv2.perspectiveTransform(np.asarray([points], dtype=np.float64), matrix)
    result: NDArray[np.float64] = np.asarray(mapped, dtype=np.float64)[0]
    return result


def rectify(image: Image, corners: Sequence[Point]) -> tuple[Image, Matrix, Matrix]:
    forward = projection(corners, CORNERS)
    if image.shape[0] * image.shape[1] < 2_000_000:
        canonical: Image = np.asarray(cv2.warpPerspective(image, forward, SIZE), dtype=np.uint8)
    else:
        # Large source rasters use fixed-size output strips, with no full-size intermediate warp.
        strips: list[Image] = []
        for top in range(0, SIZE[1], 120):
            offset = np.array([[1, 0, 0], [0, 1, -top], [0, 0, 1]], dtype=np.float64)
            strips.append(np.asarray(cv2.warpPerspective(image, offset @ forward, (SIZE[0], 120)), dtype=np.uint8))
        canonical = np.concatenate(strips, axis=0)
    return canonical, forward, np.linalg.inv(forward)


def box_points(box: Sequence[float]) -> list[tuple[float, float]]:
    left, top, right, bottom = box
    return [(left, top), (right, top), (right, bottom), (left, bottom)]


def valid_corners(corners: Sequence[Point], width: int, height: int) -> bool:
    if len(corners) != 4 or any(not (0 <= x < width and 0 <= y < height) for x, y in corners):
        return False
    tl, tr, br, bl = corners
    if tr[0] <= tl[0] or br[0] <= bl[0] or bl[1] <= tl[1] or br[1] <= tr[1]:
        return False
    polygon = np.asarray(corners, dtype=np.float32)
    edges = np.roll(polygon, -1, axis=0) - polygon
    next_edges = np.roll(edges, -1, axis=0)
    cross = edges[:, 0] * next_edges[:, 1] - edges[:, 1] * next_edges[:, 0]
    area = cv2.contourArea(polygon)
    return bool(np.all(cross > 250) and area >= max(2400, width * height * 0.04))
