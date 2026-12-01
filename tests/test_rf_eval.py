"""Offline tests for rf_eval — spatial-block CV, calibration, precision@k.

No Earth Engine, no network, no GPU: everything runs on synthetic in-memory
tables, mirroring the review_ingest / historical test style.
"""
import numpy as np
import pandas as pd

import rf_eval


def _synthetic_table(n=400, seed=0):
    """A table with spatial structure: label depends on location BLOCK, and the
    features carry the location signal + noise. This is the setup where random CV
    leaks (nearby train points) and spatial CV does not."""
    rng = np.random.default_rng(seed)
    lng = rng.uniform(56.0, 56.5, n)
    lat = rng.uniform(25.8, 26.2, n)
    # label = 1 in the eastern half (a spatial cluster of positives)
    label = (lng > 56.2).astype(int)
    # two features that encode location (+ noise) so RF can learn it
    f_loc = lng + rng.normal(0, 0.02, n)
    f_noise = rng.normal(0, 1, n)
    return pd.DataFrame({
        "lng": lng, "lat": lat, "label": label, "source": "synthetic",
        "f_loc": f_loc, "f_noise": f_noise,
    })


def test_feature_cols_excludes_meta():
    df = _synthetic_table()
    cols = rf_eval.feature_cols(df)
    assert set(cols) == {"f_loc", "f_noise"}
    for meta in ("lng", "lat", "label", "source"):
        assert meta not in cols


def test_assign_spatial_blocks_grid():
    df = pd.DataFrame({"lng": [56.0, 56.5, 56.0, 56.5],
                       "lat": [25.8, 25.8, 26.2, 26.2]})
    blocks = rf_eval.assign_spatial_blocks(df, n_blocks=2)
    # 4 corners of a 2x2 grid → 4 distinct blocks
    assert len(set(blocks)) == 4


def test_spatial_folds_have_no_block_leakage():
    df = _synthetic_table()
    df["block"] = rf_eval.assign_spatial_blocks(df, n_blocks=4)
    for train_idx, test_idx in rf_eval.spatial_folds(df, n_splits=4):
        train_blocks = set(df.iloc[train_idx]["block"])
        test_blocks = set(df.iloc[test_idx]["block"])
        assert train_blocks.isdisjoint(test_blocks)  # the whole point of spatial CV


def test_spatial_cv_returns_expected_metrics():
    df = _synthetic_table()
    cols = rf_eval.feature_cols(df)
    m = rf_eval.spatial_cv(df, cols, n_blocks=4, n_splits=4, seed=0)
    for k in ("precision", "recall", "f1", "roc_auc", "pr_auc", "brier", "n_folds"):
        assert k in m
    assert 0.0 <= m["roc_auc"] <= 1.0
    assert m["n_folds"] >= 2


def test_random_cv_is_more_optimistic_than_spatial():
    # With label determined by spatial location, random CV leaks via nearby
    # points and overstates accuracy; spatial CV holds out whole regions.
    df = _synthetic_table(n=500, seed=1)
    cols = rf_eval.feature_cols(df)
    spatial = rf_eval.spatial_cv(df, cols, n_blocks=4, n_splits=4, seed=1)
    rnd = rf_eval.random_cv(df, cols, n_splits=4, seed=1)
    assert rnd["roc_auc"] >= spatial["roc_auc"]  # the optimism gap


def test_precision_at_k():
    # scores descending; top-5 labels = [1,1,0,1,0]
    scores = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4]
    labels = [1, 1, 0, 1, 0, 0]
    pk = rf_eval.precision_at_k(scores, labels, ks=(1, 3, 5))
    assert pk[1] == 1.0          # top-1 is a hit
    assert abs(pk[3] - 2 / 3) < 1e-9  # top-3 = 1,1,0
    assert abs(pk[5] - 3 / 5) < 1e-9  # top-5 = 1,1,0,1,0


def test_feature_importance_ranked():
    df = _synthetic_table()
    cols = rf_eval.feature_cols(df)
    imp = rf_eval.feature_importance(df, cols, seed=0)
    assert [name for name, _ in imp] and len(imp) == len(cols)
    vals = [v for _, v in imp]
    assert vals == sorted(vals, reverse=True)       # sorted descending
    assert imp[0][0] == "f_loc"                     # the informative feature ranks first
