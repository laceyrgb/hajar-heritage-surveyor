"""Honest, GEE-free evaluation of the RF archaeological probability surface.

The pipeline trains + scores the RF inside Earth Engine and reports only an
out-of-bag (OOB) accuracy. OOB is *optimistic* under spatial autocorrelation:
when positive sites cluster (they do), nearby points leak between the OOB
train/test split and the number overstates real-world performance.

This module evaluates the SAME sampled covariates locally in sklearn so we can:
  - run spatial-block cross-validation (whole regions held out — no leakage),
  - contrast it with naive random CV to expose the optimism gap,
  - measure probability calibration (Brier), and
  - measure precision@k on mined candidates once they're adjudicated.

Input is the CSV from `scripts/export_training_table.py`: one row per training
point with columns lng, lat, label, source, then the 26 covariate bands.

Lives outside the digit-prefixed pipeline scripts so it is importable + testable
(same pattern as georef.py / review_ingest.py).
"""

from typing import Dict, Iterator, List, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold, StratifiedKFold

META_COLS = ("lng", "lat", "label", "source", "block")
N_TREES = 200


def load_table(path) -> pd.DataFrame:
    return pd.read_csv(path)


def feature_cols(df: pd.DataFrame) -> List[str]:
    """Covariate columns — everything that isn't metadata."""
    return [c for c in df.columns if c not in META_COLS]


def assign_spatial_blocks(df: pd.DataFrame, n_blocks: int = 5) -> np.ndarray:
    """Assign each row to a cell of an n_blocks x n_blocks grid over the lng/lat
    extent. Returns an integer block id per row (0 .. n_blocks**2 - 1)."""
    lng = df["lng"].to_numpy(dtype=float)
    lat = df["lat"].to_numpy(dtype=float)

    def _bin(v):
        lo, hi = v.min(), v.max()
        span = (hi - lo) or 1.0
        idx = np.floor((v - lo) / span * n_blocks).astype(int)
        return np.clip(idx, 0, n_blocks - 1)  # the max value lands in the last cell

    return _bin(lng) * n_blocks + _bin(lat)


def spatial_folds(df: pd.DataFrame, n_splits: int = 5) -> Iterator[Tuple[np.ndarray, np.ndarray]]:
    """Yield (train_idx, test_idx) where whole spatial blocks are held out — a
    block never appears in both train and test. Requires a `block` column."""
    groups = df["block"].to_numpy()
    n_groups = len(np.unique(groups))
    splits = min(n_splits, n_groups)
    gkf = GroupKFold(n_splits=splits)
    X = np.zeros((len(df), 1))
    yield from gkf.split(X, groups=groups)


def _oof_predictions(df, cols, fold_iter, seed) -> Tuple[np.ndarray, np.ndarray]:
    """Train a fresh RF per fold, collect out-of-fold predicted probabilities."""
    y = df["label"].to_numpy(dtype=int)
    X = df[cols].to_numpy(dtype=float)
    oof = np.full(len(df), np.nan)
    n_folds = 0
    for train_idx, test_idx in fold_iter:
        if len(np.unique(y[train_idx])) < 2:
            continue  # a fold with one class can't train a classifier
        clf = RandomForestClassifier(n_estimators=N_TREES, random_state=seed, n_jobs=-1)
        clf.fit(X[train_idx], y[train_idx])
        oof[test_idx] = clf.predict_proba(X[test_idx])[:, 1]
        n_folds += 1
    return oof, n_folds


def _metrics(y, proba, threshold) -> Dict:
    mask = ~np.isnan(proba)
    y, proba = y[mask], proba[mask]
    pred = (proba >= threshold).astype(int)
    return {
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, proba)) if len(np.unique(y)) > 1 else float("nan"),
        "pr_auc": float(average_precision_score(y, proba)) if len(np.unique(y)) > 1 else float("nan"),
        "brier": float(brier_score_loss(y, proba)),
        "n_eval": int(len(y)),
    }


def spatial_cv(df, cols, n_blocks=5, n_splits=5, threshold=0.5, seed=42) -> Dict:
    """Honest metrics: held-out whole spatial blocks (no leakage)."""
    d = df.copy()
    d["block"] = assign_spatial_blocks(d, n_blocks=n_blocks)
    oof, n_folds = _oof_predictions(d, cols, spatial_folds(d, n_splits), seed)
    m = _metrics(d["label"].to_numpy(int), oof, threshold)
    m["n_folds"] = n_folds
    m["scheme"] = f"spatial-block ({n_blocks}x{n_blocks} grid, {n_folds} folds)"
    return m


def random_cv(df, cols, n_splits=5, threshold=0.5, seed=42) -> Dict:
    """Optimistic baseline: stratified random folds, ignoring space."""
    y = df["label"].to_numpy(dtype=int)
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    oof, n_folds = _oof_predictions(df, cols, skf.split(np.zeros((len(df), 1)), y), seed)
    m = _metrics(y, oof, threshold)
    m["n_folds"] = n_folds
    m["scheme"] = f"random stratified ({n_folds} folds)"
    return m


def precision_at_k(scores: Sequence[float], labels: Sequence[int],
                   ks: Sequence[int] = (10, 25, 50)) -> Dict[int, float]:
    """Precision among the top-k highest-scored items. Used to measure the hit
    rate of the model's MINED candidates once they're adjudicated."""
    order = np.argsort(np.asarray(scores, dtype=float))[::-1]
    lab = np.asarray(labels, dtype=int)[order]
    out = {}
    for k in ks:
        kk = min(k, len(lab))
        out[k] = float(lab[:kk].sum() / kk) if kk else 0.0
    return out


def feature_importance(df, cols, seed=42) -> List[Tuple[str, float]]:
    """RF impurity importances on the full table, sorted descending."""
    clf = RandomForestClassifier(n_estimators=N_TREES, random_state=seed, n_jobs=-1)
    clf.fit(df[cols].to_numpy(dtype=float), df["label"].to_numpy(dtype=int))
    pairs = list(zip(cols, (float(v) for v in clf.feature_importances_)))
    return sorted(pairs, key=lambda x: -x[1])


def evaluate(path, n_blocks=5, n_splits=5, threshold=0.5, seed=42) -> Dict:
    """Full report: spatial CV vs random CV (optimism gap) + feature importance."""
    df = load_table(path)
    cols = feature_cols(df)
    pos = int(df["label"].sum())
    report = {
        "n_points": int(len(df)),
        "n_positive": pos,
        "n_negative": int(len(df) - pos),
        "n_features": len(cols),
        "spatial_cv": spatial_cv(df, cols, n_blocks, n_splits, threshold, seed),
        "random_cv": random_cv(df, cols, n_splits, threshold, seed),
        "feature_importance": feature_importance(df, cols, seed)[:12],
    }
    s, r = report["spatial_cv"], report["random_cv"]
    report["optimism_gap_roc_auc"] = round(r["roc_auc"] - s["roc_auc"], 4)
    return report


def _print_report(rep: Dict) -> None:
    print("=" * 64)
    print("RF SURFACE — HONEST EVALUATION")
    print("=" * 64)
    print(f"points: {rep['n_points']}  (+{rep['n_positive']} / -{rep['n_negative']})  "
          f"features: {rep['n_features']}")
    for key in ("random_cv", "spatial_cv"):
        m = rep[key]
        print(f"\n{m['scheme']}")
        print(f"  ROC-AUC {m['roc_auc']:.3f}  PR-AUC {m['pr_auc']:.3f}  "
              f"P {m['precision']:.3f}  R {m['recall']:.3f}  F1 {m['f1']:.3f}  "
              f"Brier {m['brier']:.3f}")
    print(f"\nOPTIMISM GAP (random - spatial ROC-AUC): {rep['optimism_gap_roc_auc']:+.3f}")
    print("  → how much OOB/random CV overstates real performance.")
    print("\nTop feature importances:")
    for name, val in rep["feature_importance"]:
        print(f"  {name:18} {val:.4f}")


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Honest RF evaluation (spatial CV, calibration)")
    ap.add_argument("--table", default="data/rf_surface/training_table.csv")
    ap.add_argument("--n-blocks", type=int, default=5)
    ap.add_argument("--n-splits", type=int, default=5)
    ap.add_argument("--threshold", type=float, default=0.5)
    args = ap.parse_args()
    _print_report(evaluate(args.table, args.n_blocks, args.n_splits, args.threshold))


if __name__ == "__main__":
    main()
