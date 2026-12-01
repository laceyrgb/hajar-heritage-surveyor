"""Offline synthetic-DEM tests for water_prior — no network, no GEE."""
import numpy as np

import water_prior as wp


def _v_valley(n=41):
    """A V-shaped valley running down the grid: elevation = |x - center| + a
    gentle downhill in y. The valley floor is the centre column; water must
    accumulate there."""
    xs = np.arange(n)
    center = n // 2
    cross = np.abs(xs - center).astype(float)        # V cross-section
    dem = np.tile(cross, (n, 1))                      # (y, x)
    dem += np.linspace(0, -5, n)[:, None]             # slight downhill in +y
    return dem


def test_slope_flat_is_zero():
    flat = np.full((20, 20), 100.0)
    s = wp.slope_deg(flat, cellsize=30.0)
    assert np.allclose(s, 0.0, atol=1e-6)


def test_slope_increases_with_gradient():
    ramp = np.tile(np.linspace(0, 300, 20), (20, 1))  # 300m over 19*30m
    s = wp.slope_deg(ramp, cellsize=30.0)
    # interior slope should be a consistent positive angle
    interior = s[5:15, 5:15]
    assert interior.mean() > 20.0
    assert interior.std() < 2.0


def test_flow_accumulates_in_valley_floor():
    dem = _v_valley()
    acc = wp.flow_accumulation(dem)
    center = dem.shape[1] // 2
    # the valley column collects far more flow than the dry flanks
    valley_col = acc[:, center].mean()
    flank_col = acc[:, 5].mean()
    assert valley_col > 5 * flank_col


def test_drainage_distance_small_in_valley_large_on_ridge():
    dem = _v_valley()
    dist = wp.drainage_distance(dem, cellsize=30.0)
    center = dem.shape[1] // 2
    # cells on the valley floor are at/near a drainage cell -> ~0 distance
    assert dist[20, center] < dist[20, 2]
    assert dist[20, center] <= 30.0  # within ~one cell of drainage


def test_twi_higher_in_valley_than_on_slope():
    dem = _v_valley()
    twi = wp.twi(dem, cellsize=30.0)
    center = dem.shape[1] // 2
    assert twi[20, center] > twi[20, 5]


def test_terrain_suitability_rejects_peak_and_cliff():
    # a tall steep cone: peak too high, flanks too steep -> unsuitable
    n = 41
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(yy - n // 2, xx - n // 2)
    dem = (n - r) * 120.0                       # steep cone, summit ~4900m
    suit = wp.terrain_suitability(dem, cellsize=30.0)
    assert suit.dtype == bool
    assert not suit[n // 2, n // 2]             # summit rejected
    assert suit.mean() < 0.5                    # mostly unsuitable


def test_terrain_suitability_accepts_gentle_mid_elevation():
    dem = np.full((20, 20), 600.0) + np.random.default_rng(0).normal(0, 1, (20, 20))
    suit = wp.terrain_suitability(dem, cellsize=30.0)
    assert suit.mean() > 0.9                    # gentle 600m basin: suitable


def test_sample_layers_reads_point_values():
    # identity-ish affine: pixel (col,row) -> (lng,lat); 0.01 deg/px
    from affine import Affine
    transform = Affine(0.01, 0, 56.0, 0, -0.01, 26.2)   # origin top-left
    layer = np.arange(100, dtype=float).reshape(10, 10)
    # pixel centres: col=3,row=4 -> lng=56.035, lat=26.155 ; value = 4*10+3 = 43
    vals = wp.sample_layers([(26.155, 56.035)], {"L": layer}, transform)
    # sample_layers takes (lat, lng) points
    assert vals[0]["L"] == 43.0


def test_drainage_distance_nonnegative_and_finite():
    dem = _v_valley()
    dist = wp.drainage_distance(dem, cellsize=30.0)
    assert np.all(np.isfinite(dist))
    assert np.all(dist >= 0)
