import math
from scripts.tile_math import deg2tile, tiles_for_bounds, tile_to_3857_bounds, WORLD_M


def test_deg2tile_world_origin():
    # canonical OSM slippy reference
    assert deg2tile(0.0, 0.0, 0) == (0, 0)
    assert deg2tile(0.0, 0.0, 1) == (1, 1)


def test_deg2tile_monotonic():
    # moving east increases x; moving south increases y
    x_w, y = deg2tile(25.4, 55.9, 14)
    x_e, _ = deg2tile(25.4, 56.2, 14)
    _, y_s = deg2tile(25.1, 55.9, 14)
    assert x_e > x_w
    assert y_s > y


def test_tiles_for_bounds_count_and_corner():
    b = {"west": 56.0, "east": 56.3, "south": 25.1, "north": 25.7}
    tiles = tiles_for_bounds(b, 12)
    assert len(tiles) > 0
    assert all(t[0] == 12 for t in tiles)
    x0, y0 = deg2tile(b["north"], b["west"], 12)
    assert (12, x0, y0) in tiles


def test_tile_to_3857_bounds_world_corner():
    minx, miny, maxx, maxy = tile_to_3857_bounds(0, 0, 0)
    assert math.isclose(minx, -WORLD_M, rel_tol=1e-9)
    assert math.isclose(maxy, WORLD_M, rel_tol=1e-9)
    assert math.isclose(maxx, WORLD_M, rel_tol=1e-9)
    assert math.isclose(miny, -WORLD_M, rel_tol=1e-9)


def test_tile_to_3857_bounds_ordering():
    minx, miny, maxx, maxy = tile_to_3857_bounds(12, 2500, 1700)
    assert maxx > minx and maxy > miny
