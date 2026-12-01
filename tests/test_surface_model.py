"""Offline tests for surface_model — no Earth Engine, no raster I/O, no network."""
import numpy as np
import pandas as pd

import surface_model as sm


def _table(n=120, seed=0):
    rng = np.random.default_rng(seed)
    lng = rng.uniform(56.0, 56.5, n)
    lat = rng.uniform(25.8, 26.2, n)
    label = (lng > 56.2).astype(int)
    return pd.DataFrame({
        "lng": lng, "lat": lat, "label": label,
        "source": np.where(label == 1, "reviewed_confirmed", "random"),
        "iron_index": lng + rng.normal(0, 0.02, n),
        "ndvi_winter": rng.normal(0, 1, n),
        "emit_carbonate": rng.normal(0, 1, n),   # must be dropped
    })


def test_model_feature_cols_drops_emit_and_meta():
    cols = sm.model_feature_cols(_table().columns)
    assert set(cols) == {"iron_index", "ndvi_winter"}
    assert "emit_carbonate" not in cols
    for m in ("lng", "lat", "label", "source"):
        assert m not in cols


def test_declustering_weights_downweight_dense_points():
    # 5 points piled on one spot + 1 isolated point → the cluster gets lower weight.
    lng = np.array([56.1] * 5 + [56.4])
    lat = np.array([26.0] * 5 + [26.2])
    w = sm.declustering_weights(lng, lat)
    assert w[:5].mean() < w[5]                       # cluster down-weighted
    assert np.all(w > 0)


def test_sample_weights_upweight_reviewed():
    df = _table()
    w = sm.sample_weights(df, expert_weight=1.5)
    src = df["source"].to_numpy().astype(str)
    rev = np.char.startswith(src, "reviewed_")
    # reviewed points carry the 1.5x factor on top of declustering
    assert w[rev].mean() > w[~rev].mean()


def test_train_and_predict_surface_roundtrip():
    df = _table(n=200)
    model, cols = sm.train_model(df, calibrate=True, use_weights=True)
    assert cols == ["iron_index", "ndvi_winter"]

    # build a 2-band stack whose iron_index increases west→east; east should score high
    h, w = 4, 6
    band_names = ["iron_index", "ndvi_winter", "emit_carbonate"]
    iron = np.tile(np.linspace(56.0, 56.5, w), (h, 1))
    stack = np.stack([iron, np.zeros((h, w)), np.zeros((h, w))])
    surf = sm.predict_surface(model, stack, cols, band_names)
    assert surf.shape == (h, w)
    assert np.all((surf >= 0) & (surf <= 1))
    # eastern column (high iron) should score higher than western column
    assert np.nanmean(surf[:, -1]) > np.nanmean(surf[:, 0])


def test_predict_surface_nan_for_nonfinite_pixels():
    df = _table(n=150)
    model, cols = sm.train_model(df)
    band_names = ["iron_index", "ndvi_winter", "emit_carbonate"]
    stack = np.zeros((3, 2, 2))
    stack[0, 0, 0] = np.nan                       # one nodata pixel
    surf = sm.predict_surface(model, stack, cols, band_names)
    assert np.isnan(surf[0, 0])
    assert np.isfinite(surf[1, 1])


def test_predict_surface_missing_band_raises():
    df = _table()
    model, cols = sm.train_model(df)
    # band_names missing 'ndvi_winter' → selecting model cols must raise
    bad_bands = ["iron_index", "emit_carbonate"]
    stack = np.zeros((2, 2, 2))
    try:
        sm.predict_surface(model, stack, cols, bad_bands)
        assert False, "expected ValueError for missing band"
    except ValueError:
        pass
