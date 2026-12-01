"""Tests for fusion.py — typed candidates, provenance, fused confidence."""
import numpy as np
from affine import Affine

import fusion


# a detection is a dict: lat, lng, geom_type, geometry_score
def _det(lat, lng, geom_type="settlement", score=1.0):
    return {"lat": lat, "lng": lng, "geom_type": geom_type, "geometry_score": score}


def _priors():
    # 10x10 rasters over [56.0..56.1] x [26.1..26.2], 0.01 deg/px
    transform = Affine(0.01, 0, 56.0, 0, -0.01, 26.2)
    suit = np.ones((10, 10))            # all suitable by default
    suit[:, :5] = 0.0                   # west half unsuitable
    drain = np.full((10, 10), 200.0)    # far from drainage
    drain[5, 5] = 10.0                  # one near-drainage cell
    return {"terrain_suit": suit, "drainage_dist_m": drain}, transform


def test_fuse_returns_candidates_sorted_by_confidence():
    priors, t = _priors()
    dets = [_det(26.2, 56.1, score=0.5), _det(26.1, 56.1, score=1.0)]
    cands = fusion.fuse(dets, priors, t)
    assert len(cands) == 2
    assert cands[0].confidence >= cands[1].confidence


def test_terrain_gate_suppresses_unsuitable():
    priors, t = _priors()
    good = _det(26.2, 56.1)          # east half -> suitable
    bad = _det(26.2, 56.0)           # west half -> unsuitable (suit=0)
    cands = fusion.fuse([good, bad], priors, t)
    by_lng = {round(c.lng, 2): c for c in cands}
    assert by_lng[56.1].confidence > by_lng[56.0].confidence
    assert by_lng[56.0].confidence == 0.0   # gated out


def test_agreement_bonus_raises_confidence():
    priors, t = _priors()
    # same geometry score; one sits on a near-drainage cell (more signals concur).
    # Points sit at pixel centres (transform origin is the top-left corner, so
    # row 5 / col 5 is lat 26.2-0.055, lng 56.0+0.055).
    near = _det(26.145, 56.055)      # col5,row5 -> drainage_dist 10
    far = _det(26.145, 56.085)       # suitable but far from drainage
    cands = fusion.fuse([near, far], priors, t)
    cn = next(c for c in cands if round(c.lng, 2) == 56.06)
    cf = next(c for c in cands if round(c.lng, 2) == 56.09)
    assert cn.confidence > cf.confidence


def test_candidate_carries_type_and_provenance():
    priors, t = _priors()
    cands = fusion.fuse([_det(26.2, 56.1, geom_type="tomb")], priors, t)
    c = cands[0]
    assert c.geom_type == "tomb"
    assert "tomb" in c.detectors_fired
    assert isinstance(c.provenance, str) and c.provenance
    assert "terrain_suit" in c.prior_scores


def test_prior_scores_sampled_at_centroid():
    priors, t = _priors()
    c = fusion.fuse([_det(26.145, 56.055)], priors, t)[0]
    assert c.prior_scores["drainage_dist_m"] == 10.0   # the near-drainage cell (col5,row5)


def test_empty_input_safe():
    priors, t = _priors()
    assert fusion.fuse([], priors, t) == []


def test_confidence_monotonic_in_geometry_score():
    priors, t = _priors()
    lo = fusion.fuse([_det(26.2, 56.1, score=0.3)], priors, t)[0]
    hi = fusion.fuse([_det(26.2, 56.1, score=0.9)], priors, t)[0]
    assert hi.confidence > lo.confidence
