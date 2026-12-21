import pytest

from exercises.tiling import to_photo

pytestmark = pytest.mark.exercise


def test_the_first_tile_only_scales():
    # A 1,920 px tile shown to the model at 960 px: every model pixel is two photo pixels.
    assert to_photo((100, 50, 200, 150), 0, 0, 1920) == pytest.approx((200, 100, 400, 300))


def test_later_tiles_also_shift():
    assert to_photo((0, 0, 96, 96), 1500, 700, 1920) == pytest.approx((1500, 700, 1692, 892))


def test_a_small_tile_is_enlarged_for_the_model():
    assert to_photo((480, 480, 960, 960), 0, 0, 480) == pytest.approx((240, 240, 480, 480))


def test_round_trip_with_the_forward_mapping():
    tile_x, tile_y, side = 731, 412, 1300
    photo_box = (900.0, 600.0, 1000.0, 820.0)
    scale = 960 / side
    model_box = tuple((v - o) * scale for v, o in zip(photo_box, (tile_x, tile_y, tile_x, tile_y), strict=True))
    assert to_photo(model_box, tile_x, tile_y, side) == pytest.approx(photo_box)
