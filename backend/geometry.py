"""Pixel-center coordinates in the upright source and canonical shelf."""
import cv2
import numpy as np

SIZE = (720, 360)
CORNERS = [(0, 0), (719, 0), (719, 359), (0, 359)]
ROUND_TRIP_PX = 0.05


def projection(source, target):
    return cv2.getPerspectiveTransform(np.float32(source), np.float32(target))


def map_points(points, matrix):
    return cv2.perspectiveTransform(np.float64([points]), matrix)[0]


def rectify(image, corners):
    forward = projection(corners, CORNERS)
    if image.shape[0] * image.shape[1] < 2_000_000:
        canonical = cv2.warpPerspective(image, forward, SIZE)
    else:
        # Large source rasters use fixed-size output strips, with no full-size intermediate warp.
        strips = []
        for top in range(0, SIZE[1], 120):
            offset = np.array([[1, 0, 0], [0, 1, -top], [0, 0, 1]])
            strips.append(cv2.warpPerspective(image, offset @ forward, (SIZE[0], 120)))
        canonical = np.concatenate(strips, axis=0)
    return canonical, forward, np.linalg.inv(forward)


def valid_corners(corners, width, height):
    if len(corners) != 4 or any(not (0 <= x < width and 0 <= y < height) for x, y in corners):
        return False
    tl, tr, br, bl = corners
    if tr[0] <= tl[0] or br[0] <= bl[0] or bl[1] <= tl[1] or br[1] <= tr[1]:
        return False
    polygon = np.float32(corners)
    edges = np.roll(polygon, -1, axis=0) - polygon
    next_edges = np.roll(edges, -1, axis=0)
    cross = edges[:, 0] * next_edges[:, 1] - edges[:, 1] * next_edges[:, 0]
    area = cv2.contourArea(polygon)
    return bool(np.all(cross > 250) and area >= max(2400, width * height * 0.04))
