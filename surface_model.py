"""Local train/predict core for the archaeological probability surface.

Trains a calibrated gradient-boosting classifier locally from the exported
feature table (`export_training_table.py`) and predicts a per-pixel probability
from a stacked covariate array. Keeping this importable + GEE-free lets us:
  - apply the measured no-new-data wins (gradient boosting, EMIT-drop,
    spatial declustering, expert up-weight, isotonic calibration), and
  - unit-test the model logic offline (no Earth Engine, no raster I/O).

The companion script `scripts/build_surface_local.py` pulls the raw covariate
raster from GEE and calls predict_surface() to write the GeoTIFF.
"""
from typing import List, Optional, Sequence

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier

# Features dropped from the model: EMIT bands were measured to HURT spatial-CV
# performance (narrow swath + unmask(0) injects noise).
DROP_PREFIXES = ("emit",)
META_COLS = ("lng", "lat", "label", "source", "block")
DECLUSTER_RADIUS_DEG = 0.005   # ~500 m
EXPERT_WEIGHT = 1.5            # up-weight human-reviewed positives/negatives


def model_feature_cols(columns: Sequence[str]) -> List[str]:
    """Covariate columns used by the model (excludes metadata + dropped bands)."""
    return [c for c in columns
            if c not in META_COLS and not c.startswith(DROP_PREFIXES)]


def declustering_weights(lng: np.ndarray, lat: np.ndarray,
                         radius_deg: float = DECLUSTER_RADIUS_DEG) -> np.ndarray:
    """Down-weight points in dense spatial clusters: w = 1/sqrt(neighbor count).

    A tight cluster (e.g. 35 review pins in one valley) would otherwise dominate
    the fit and teach the model one site's signature. Measured to lift spatial-CV
    ROC-AUC ~0.816 -> 0.833 on the cycle-003 table.
    """
    xy = np.column_stack([np.asarray(lng, float), np.asarray(lat, float)])
    tree = cKDTree(xy)
    counts = np.array([len(tree.query_ball_point(p, r=radius_deg)) for p in xy])
    return 1.0 / np.sqrt(np.maximum(counts, 1))


def sample_weights(df: pd.DataFrame, expert_weight: float = EXPERT_WEIGHT) -> np.ndarray:
    """Combine spatial declustering with an expert up-weight for reviewed points."""
    w = declustering_weights(df["lng"].to_numpy(), df["lat"].to_numpy())
    is_reviewed = df["source"].astype(str).str.startswith("reviewed_").to_numpy()
    w = w * np.where(is_reviewed, expert_weight, 1.0)
    return w


def make_classifier(calibrate: bool = True, seed: int = 42):
    """Calibrated gradient-boosting classifier (the measured best recipe)."""
    base = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05,
                                          random_state=seed)
    if calibrate:
        return CalibratedClassifierCV(base, method="isotonic", cv=3)
    return base


def train_model(df: pd.DataFrame, cols: Optional[List[str]] = None,
                calibrate: bool = True, use_weights: bool = True, seed: int = 42):
    """Fit the model on a feature table. Returns (fitted_model, cols_used)."""
    cols = cols or model_feature_cols(df.columns)
    X = df[cols].to_numpy(dtype=float)
    y = df["label"].to_numpy(dtype=int)
    clf = make_classifier(calibrate=calibrate, seed=seed)
    if use_weights:
        w = sample_weights(df)
        # CalibratedClassifierCV forwards sample_weight to the base estimator.
        clf.fit(X, y, sample_weight=w)
    else:
        clf.fit(X, y)
    return clf, cols


def predict_surface(model, stack: np.ndarray, cols: List[str],
                    band_names: Sequence[str], nodata_mask: Optional[np.ndarray] = None
                    ) -> np.ndarray:
    """Predict P(site) for every pixel of a (bands, H, W) covariate array.

    `band_names` labels stack[i]; `cols` (a subset, in model order) selects + orders
    the bands the model expects. Returns an (H, W) float32 probability array;
    masked/nodata pixels are set to NaN.
    """
    idx = [band_names.index(c) for c in cols]   # raises if a needed band is absent
    sub = stack[idx]                            # (n_cols, H, W) in model order
    n, h, w = sub.shape
    flat = sub.reshape(n, h * w).T              # (H*W, n_cols)
    finite = np.isfinite(flat).all(axis=1)
    out = np.full(h * w, np.nan, dtype=np.float32)
    if finite.any():
        out[finite] = model.predict_proba(flat[finite])[:, 1].astype(np.float32)
    out = out.reshape(h, w)
    if nodata_mask is not None:
        out[nodata_mask] = np.nan
    return out
