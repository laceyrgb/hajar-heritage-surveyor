"""Slippy-map tile math shared by archive_tiles and eos_fetch."""
import math

WORLD_M = 20037508.342789244  # half-extent of EPSG:3857


def deg2tile(lat, lng, zoom):
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = int((lng + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


def tiles_for_bounds(bounds, zoom):
    x1, y1 = deg2tile(bounds["north"], bounds["west"], zoom)
    x2, y2 = deg2tile(bounds["south"], bounds["east"], zoom)
    tiles = []
    for x in range(min(x1, x2), max(x1, x2) + 1):
        for y in range(min(y1, y2), max(y1, y2) + 1):
            tiles.append((zoom, x, y))
    return tiles


def tile_to_3857_bounds(z, x, y):
    n = 2 ** z
    tile_m = (2 * WORLD_M) / n
    minx = -WORLD_M + x * tile_m
    maxy = WORLD_M - y * tile_m
    return minx, maxy - tile_m, minx + tile_m, maxy
