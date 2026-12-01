"""Multi-model fusion — combine typed detections + prior layers into one
provenance-tracked, confidence-ranked candidate set.

This is the integrating layer of the cascade: type-specific detectors emit
geometry (rectangle->settlement, circle->tomb, ...), the priors
(water_prior terrain/drainage, rf-surface P(site)) gate and corroborate, and
`fuse` produces ranked Candidates that record WHICH signals concurred. A lead
flagged by several independent models outranks one flagged by a single signal.

Honest: the confidence weights are HEURISTIC and uncalibrated until tier-S
labels allow fitting. Fusion sharpens ranking; it does not manufacture truth.
See docs/.../2026-06-01-multimodel-fusion-design.md.
"""
from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np

# How "near drainage" is rewarded: full corroboration within this many metres.
_DRAINAGE_NEAR_M = 60.0
# Weight of the agreement bonus when an independent signal concurs.
_AGREEMENT_WEIGHT = 0.5


@dataclass
class Candidate:
    lat: float
    lng: float
    geom_type: str
    detectors_fired: List[str]
    geometry_score: float
    prior_scores: Dict[str, float] = field(default_factory=dict)
    confidence: float = 0.0
    provenance: str = ""


def _sample(layers: Dict[str, np.ndarray], transform, lat: float, lng: float) -> Dict[str, float]:
    inv = ~transform
    col, row = inv * (lng, lat)
    ci, ri = int(np.floor(col)), int(np.floor(row))
    out: Dict[str, float] = {}
    for name, layer in layers.items():
        h, w = layer.shape
        out[name] = float(layer[ri, ci]) if (0 <= ri < h and 0 <= ci < w) else float("nan")
    return out


def fuse(detections: List[dict], prior_layers: Dict[str, np.ndarray],
         transform) -> List[Candidate]:
    """Combine detections with prior layers into ranked Candidates.

    Each detection is a dict with lat, lng, geom_type, geometry_score. Confidence
    is `geometry_score x terrain_gate x (1 + agreement_bonus)`, where the gate is
    the sampled terrain-suitability (0 suppresses) and agreement rises when extra
    independent signals concur (currently: proximity to drainage).
    """
    cands: List[Candidate] = []
    for d in detections:
        lat, lng = d["lat"], d["lng"]
        gscore = float(d.get("geometry_score", 1.0))
        gtype = d.get("geom_type", "settlement")
        priors = _sample(prior_layers, transform, lat, lng)

        fired = [gtype]
        why = [f"{gtype} geometry (score {gscore:.2f})"]

        # terrain gate (water-prior): 0 suppresses the candidate entirely
        gate = priors.get("terrain_suit", 1.0)
        if np.isnan(gate):
            gate = 1.0
        if gate > 0:
            fired.append("terrain_suit")
            why.append("terrain-suitable")

        # agreement: near a drainage channel corroborates a water-sited village
        bonus = 0.0
        dd = priors.get("drainage_dist_m", np.nan)
        if np.isfinite(dd) and dd <= _DRAINAGE_NEAR_M:
            bonus += _AGREEMENT_WEIGHT
            fired.append("near_drainage")
            why.append(f"near drainage ({dd:.0f}m)")

        # rf-surface P(site), if provided, corroborates at landscape scale
        psite = priors.get("rf_psite", np.nan)
        if np.isfinite(psite) and psite >= 0.5:
            bonus += _AGREEMENT_WEIGHT * psite
            fired.append("rf_surface")
            why.append(f"rf P(site)={psite:.2f}")

        confidence = gscore * gate * (1.0 + bonus)
        cands.append(Candidate(
            lat=lat, lng=lng, geom_type=gtype, detectors_fired=fired,
            geometry_score=gscore, prior_scores=priors,
            confidence=round(float(confidence), 4),
            provenance=" + ".join(why),
        ))

    cands.sort(key=lambda c: -c.confidence)
    return cands
