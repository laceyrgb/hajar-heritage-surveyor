"""Classical-CV rectangular-foundation detector for high-res imagery.

Finds rectangular building footprints (the ~5-6 m Hajar mountain house) in a
high-res image patch using edge detection -> contours -> minAreaRect ->
geometric filter. No training labels: every detection is explained by a metric
size/aspect/rectangularity rule, so it is interpretable and reproducible.

Detection-only. Reports geometry as measured fact; makes NO cultural/period
claim (a later, expert-owned sub-project). Lives outside the digit-prefixed
pipeline scripts so it is importable + unit-testable on synthetic rasters with
no network and no GPU.
"""
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional

import cv2
import numpy as np


@dataclass
class DetectParams:
    """Geometric envelope for a rectangular house, in METRIC units.

    Defaults from the observed ~5-6 m Hajar footprint, widened to admit 2-room
    variants. Tighten from real Measure-tool L x W pairs.
    """
    area_min_m2: float = 18.0
    area_max_m2: float = 60.0
    aspect_min: float = 1.0
    aspect_max: float = 2.2
    rect_min: float = 0.62        # contour_area / minAreaRect_area (rejects blobs/circles)
    min_side_px: int = 8          # reject sub-resolution boxes


@dataclass
class Detection:
    cx_px: float
    cy_px: float
    box_px: List[List[float]]     # 4 corner [x,y] pairs (minAreaRect)
    length_m: float
    width_m: float
    aspect: float
    area_m2: float
    orientation_deg: float
    rectangularity: float
    score: float

    def to_dict(self) -> Dict:
        return asdict(self)


def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 3:
        return cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    return image


def _auto_canny(gray: np.ndarray, sigma: float = 0.33) -> np.ndarray:
    v = float(np.median(gray))
    lo = int(max(0, (1.0 - sigma) * v))
    hi = int(min(255, (1.0 + sigma) * v))
    return cv2.Canny(gray, lo, hi)


def detect_rectangles(image: np.ndarray, mpp: float,
                      params: Optional[DetectParams] = None) -> List[Detection]:
    """Detect rectangular footprints in an image patch.

    image: HxW or HxWx3 uint8 array. mpp: meters-per-pixel. Returns Detections
    whose metric size/aspect/rectangularity fall inside `params`.
    """
    p = params or DetectParams()
    gray = _to_gray(image)
    if gray.dtype != np.uint8:
        gray = np.clip(gray, 0, 255).astype(np.uint8)

    # contrast-normalize so faint desert walls are not lost
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    edges = _auto_canny(gray)
    # bridge small wall gaps so a foundation reads as a closed contour
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=1)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out: List[Detection] = []
    for c in contours:
        if len(c) < 4:
            continue
        (cx, cy), (w_px, h_px), angle = cv2.minAreaRect(c)
        if w_px < p.min_side_px or h_px < p.min_side_px:
            continue
        long_px, short_px = max(w_px, h_px), min(w_px, h_px)
        aspect = long_px / short_px if short_px > 0 else 999.0
        length_m, width_m = long_px * mpp, short_px * mpp
        area_m2 = length_m * width_m
        rect_area_px = w_px * h_px
        contour_area = cv2.contourArea(c)
        rectangularity = contour_area / rect_area_px if rect_area_px > 0 else 0.0

        if not (p.area_min_m2 <= area_m2 <= p.area_max_m2):
            continue
        if not (p.aspect_min <= aspect <= p.aspect_max):
            continue
        if rectangularity < p.rect_min:
            continue

        box = cv2.boxPoints(((cx, cy), (w_px, h_px), angle)).tolist()
        score = float(rectangularity)
        out.append(Detection(
            cx_px=float(cx), cy_px=float(cy), box_px=box,
            length_m=round(length_m, 2), width_m=round(width_m, 2),
            aspect=round(aspect, 2), area_m2=round(area_m2, 1),
            orientation_deg=round(float(angle), 1),
            rectangularity=round(rectangularity, 3), score=round(score, 3),
        ))
    return out


# --- Segment-assembly detector ----------------------------------------------
# Real eroded foundations read as faint, BROKEN wall lines: Canny fragments them
# and they never close into a contour (see RESEARCH_NOTES / 2026-05-30 finding).
# This path detects wall line-segments (Hough, gap-tolerant), merges collinear
# fragments back into full walls, then assembles rectangles from a pair of
# parallel walls at house spacing closed at BOTH ends by perpendicular
# cross-walls. The both-ends closure is what separates a house from a
# terrace/falaj (parallel lines, no cross-walls). Circular tombs/enclosures
# inscribe rectangles, so a HoughCircles veto rejects those separately.

_PARALLEL_TOL_DEG = 12.0   # max orientation diff to call two walls "parallel"
_PERP_TOL_DEG = 18.0       # tolerance around 90 deg for a closing cross-wall
_MERGE_ANGLE_TOL_DEG = 10.0
_MERGE_RHO_TOL_PX = 4.0    # collinear if perpendicular line offset within this
_MERGE_GAP_PX = 12.0       # only fuse fragments this close ALONG the line
_MIN_OVERLAP_RATIO = 0.4   # parallel walls must co-extend by this fraction
_CLOSURE_SPAN_RATIO = 0.5  # cross-wall must bridge >= this fraction of the gap
_MIN_WALL_FRACTION = 0.5   # a wall must be >= this fraction of the min house side
_MAX_WALLS = 300           # cap on walls considered (longest first) — bounds O(n^2)


def _seg_unit(seg: np.ndarray):
    x1, y1, x2, y2 = seg
    dx, dy = x2 - x1, y2 - y1
    length = float(np.hypot(dx, dy))
    if length == 0:
        return None
    return np.array([dx, dy]) / length, length


def _seg_len(seg: np.ndarray) -> float:
    unit = _seg_unit(seg)
    return unit[1] if unit else 0.0


def _seg_theta_deg(seg: np.ndarray) -> float:
    """Orientation in [0,180) degrees (undirected line)."""
    x1, y1, x2, y2 = seg
    ang = np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180.0
    return float(ang)


def _angle_diff(a: float, b: float) -> float:
    """Smallest difference between two undirected orientations (0..90)."""
    d = abs(a - b) % 180.0
    return d if d <= 90.0 else 180.0 - d


def _sensitive_canny(gray: np.ndarray) -> np.ndarray:
    """Canny tuned for faint, broken walls: thresholds from Otsu, not median.

    Median-based ``_auto_canny`` thresholds off the bright desert background and
    discards low-contrast foundation edges; Otsu picks the foreground/background
    split, recovering the dashes that make up an eroded wall.
    """
    otsu, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return cv2.Canny(gray, int(0.5 * otsu), int(otsu))


def _detect_circles(gray: np.ndarray) -> np.ndarray:
    """Circular tombs/enclosures. A circle inscribes rectangles, so segment
    closure alone can't reject it; we veto detections that fall inside one."""
    blurred = cv2.medianBlur(gray, 3)
    circles = cv2.HoughCircles(blurred, cv2.HOUGH_GRADIENT, dp=1.2, minDist=20,
                               param1=100, param2=30, minRadius=6, maxRadius=60)
    if circles is None:
        return np.empty((0, 3), dtype=float)
    return circles[0]


def _circle_matches_box(cx: float, cy: float, half_diag: float,
                        circles: np.ndarray, ctol: float = 6.0,
                        rtol: float = 0.22) -> bool:
    """True if a detected circle *coincides* with this candidate box.

    A circle inscribes a rectangle whose centre is the circle centre and whose
    half-diagonal equals the radius — that is the only way a tomb fakes a house.
    We veto only on that match, NOT on any circle anywhere: real imagery yields
    hundreds of spurious HoughCircles, so a blanket "inside any circle" veto
    erases all recall (verified on cached z20 tiles, 2026-05-31).
    """
    for ccx, ccy, r in circles:
        if (np.hypot(cx - ccx, cy - ccy) <= ctol and
                abs(r - half_diag) <= rtol * half_diag):
            return True
    return False


def _hough_segments(gray: np.ndarray) -> np.ndarray:
    edges = _sensitive_canny(gray)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=25,
                            minLineLength=10, maxLineGap=8)
    if lines is None:
        return np.empty((0, 4), dtype=float)
    return lines.reshape(-1, 4).astype(float)


def _merge_collinear(segs: np.ndarray) -> List[np.ndarray]:
    """Fuse fragments lying on the same line into one wall segment.

    Two segments merge when their orientations agree and they share the same
    infinite line (perpendicular offset within tolerance). The merged segment
    spans the extreme endpoints along the shared direction.
    """
    groups: List[dict] = []
    for seg in segs:
        unit = _seg_unit(seg)
        if unit is None:
            continue
        u, _ = unit
        theta = _seg_theta_deg(seg)
        direction = np.array([np.cos(np.radians(theta)), np.sin(np.radians(theta))])
        mid = np.array([(seg[0] + seg[2]) / 2.0, (seg[1] + seg[3]) / 2.0])
        normal = np.array([-u[1], u[0]])
        rho = float(mid @ normal)
        proj = sorted([float(seg[:2] @ direction), float(seg[2:] @ direction)])
        placed = False
        for g in groups:
            if (_angle_diff(theta, g["theta"]) > _MERGE_ANGLE_TOL_DEG or
                    abs(rho - g["rho"]) > _MERGE_RHO_TOL_PX):
                continue
            # only fuse if the fragments are close ALONG the shared line,
            # otherwise scattered noise collapses into image-spanning phantoms
            gap = max(g["proj"][0] - proj[1], proj[0] - g["proj"][1])
            if gap > _MERGE_GAP_PX:
                continue
            g["pts"].extend([seg[:2], seg[2:]])
            g["proj"] = [min(g["proj"][0], proj[0]), max(g["proj"][1], proj[1])]
            placed = True
            break
        if not placed:
            groups.append({"theta": theta, "rho": rho, "proj": proj,
                           "pts": [seg[:2], seg[2:]]})

    merged: List[np.ndarray] = []
    for g in groups:
        pts = np.array(g["pts"])
        ang = np.radians(g["theta"])
        direction = np.array([np.cos(ang), np.sin(ang)])
        proj = pts @ direction
        p_lo, p_hi = pts[proj.argmin()], pts[proj.argmax()]
        merged.append(np.array([p_lo[0], p_lo[1], p_hi[0], p_hi[1]]))
    return merged


def _project_range(seg: np.ndarray, u: np.ndarray, v: np.ndarray):
    """Return (s0, s1) along u and the mean offset p along v for a segment."""
    p0 = np.array([seg[0], seg[1]])
    p1 = np.array([seg[2], seg[3]])
    s = sorted([float(p0 @ u), float(p1 @ u)])
    p = (float(p0 @ v) + float(p1 @ v)) / 2.0
    return s[0], s[1], p


def _has_closure(cross_segs, u, v, s_lo, s_hi, p_a, p_b) -> bool:
    """True if perpendicular cross-walls close the box at BOTH ends.

    A house is a rectangle: two long walls AND two short walls. A terrace/falaj
    is only the two long walls, so requiring a gap-bridging cross-wall near each
    end of the span is what rejects it (and rejects a lone noise bridge).
    """
    p_min, p_max = min(p_a, p_b), max(p_a, p_b)
    gap = p_max - p_min
    if gap <= 0:
        return False
    end_tol = max(_MERGE_GAP_PX, 0.3 * (s_hi - s_lo))
    near_lo = near_hi = False
    for seg in cross_segs:
        cs0, cs1, _ = _project_range(seg, u, v)         # extent along u (small)
        cp0, cp1, _ = _project_range(seg, v, u)         # extent along v (spans gap)
        s_mid = (cs0 + cs1) / 2.0
        if not (s_lo - _MERGE_GAP_PX <= s_mid <= s_hi + _MERGE_GAP_PX):
            continue
        lo, hi = min(cp0, cp1), max(cp0, cp1)
        bridged = min(hi, p_max) - max(lo, p_min)
        if bridged < _CLOSURE_SPAN_RATIO * gap:
            continue
        if s_mid <= s_lo + end_tol:
            near_lo = True
        if s_mid >= s_hi - end_tol:
            near_hi = True
    return near_lo and near_hi


def detect_rectangles_segments(image: np.ndarray, mpp: float,
                               params: Optional[DetectParams] = None) -> List[Detection]:
    """Detect rectangular footprints by assembling them from wall segments.

    Gap-tolerant alternative to ``detect_rectangles`` for faint/broken
    foundations. Returns the same ``Detection`` contract, so the results flow
    through ``dedupe`` and ``pixel_box_to_lnglat`` unchanged.
    """
    p = params or DetectParams()
    gray = _to_gray(image)
    if gray.dtype != np.uint8:
        gray = np.clip(gray, 0, 255).astype(np.uint8)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

    circles = _detect_circles(gray)
    walls = _merge_collinear(_hough_segments(gray))
    # A house side is sqrt(area_min/aspect_max) metres at minimum; a wall shorter
    # than half of that can't be one. This both filters texture fragments and
    # keeps the O(n^2) pairing tractable on real (heavily textured) imagery.
    min_house_side_m = (p.area_min_m2 / p.aspect_max) ** 0.5
    min_wall_px = max(p.min_side_px, _MIN_WALL_FRACTION * min_house_side_m / mpp)
    walls = [w for w in walls if _seg_len(w) >= min_wall_px]
    if len(walls) > _MAX_WALLS:
        walls = sorted(walls, key=_seg_len, reverse=True)[:_MAX_WALLS]

    out: List[Detection] = []
    n = len(walls)
    for i in range(n):
        a = walls[i]
        ua_l = _seg_unit(a)
        if ua_l is None:
            continue
        u, len_a = ua_l
        v = np.array([-u[1], u[0]])
        theta_a = _seg_theta_deg(a)
        sa0, sa1, pa = _project_range(a, u, v)

        for j in range(i + 1, n):
            b = walls[j]
            if _angle_diff(theta_a, _seg_theta_deg(b)) > _PARALLEL_TOL_DEG:
                continue
            sb0, sb1, pb = _project_range(b, u, v)
            d_perp = abs(pa - pb)
            if d_perp < p.min_side_px:
                continue

            s_lo, s_hi = max(sa0, sb0), min(sa1, sb1)
            overlap = s_hi - s_lo
            if overlap <= 0:
                continue
            shorter = min(sa1 - sa0, sb1 - sb0)
            if shorter <= 0 or overlap / shorter < _MIN_OVERLAP_RATIO:
                continue

            along, across = overlap, d_perp
            long_px, short_px = max(along, across), min(along, across)
            if short_px < p.min_side_px:
                continue
            aspect = long_px / short_px
            length_m, width_m = long_px * mpp, short_px * mpp
            area_m2 = length_m * width_m
            if not (p.area_min_m2 <= area_m2 <= p.area_max_m2):
                continue
            if not (p.aspect_min <= aspect <= p.aspect_max):
                continue

            cross = [w for w in walls
                     if _angle_diff(theta_a, _seg_theta_deg(w)) >= 90.0 - _PERP_TOL_DEG]
            if not _has_closure(cross, u, v, s_lo, s_hi, pa, pb):
                continue

            cs = (s_lo + s_hi) / 2.0
            cp = (pa + pb) / 2.0
            center = u * cs + v * cp
            half_diag = 0.5 * float(np.hypot(along, across))
            if _circle_matches_box(center[0], center[1], half_diag, circles):
                continue
            angle = float(np.degrees(np.arctan2(u[1], u[0])))
            box = cv2.boxPoints(((center[0], center[1]),
                                 (along, across), angle)).tolist()
            # score: how completely the two long walls cover the box length
            coverage = min(1.0, (len_a + _seg_len(b)) / (2.0 * along)) \
                if along > 0 else 0.0
            score = round(0.5 + 0.5 * coverage, 3)
            out.append(Detection(
                cx_px=float(center[0]), cy_px=float(center[1]), box_px=box,
                length_m=round(length_m, 2), width_m=round(width_m, 2),
                aspect=round(aspect, 2), area_m2=round(area_m2, 1),
                orientation_deg=round(angle, 1),
                rectangularity=round(coverage, 3), score=score,
            ))
    return dedupe(out)


def _iou(a: Detection, b: Detection) -> float:
    """Axis-aligned IoU of two detections' bounding boxes (cheap dedupe proxy)."""
    def aabb(d):
        xs = [pt[0] for pt in d.box_px]; ys = [pt[1] for pt in d.box_px]
        return min(xs), min(ys), max(xs), max(ys)
    ax0, ay0, ax1, ay1 = aabb(a); bx0, by0, bx1, by1 = aabb(b)
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    ua = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter
    return inter / ua if ua > 0 else 0.0


def dedupe(dets: List[Detection], iou_thresh: float = 0.4) -> List[Detection]:
    """Non-max suppression by box IoU, keeping the highest score."""
    kept: List[Detection] = []
    for d in sorted(dets, key=lambda x: -x.score):
        if all(_iou(d, k) < iou_thresh for k in kept):
            kept.append(d)
    return kept


def pixel_box_to_lnglat(box_px: List[List[float]], origin_lng: float,
                        origin_lat: float, mpp: float) -> List[List[float]]:
    """Map a pixel box to a closed [lng,lat] polygon.

    origin_(lng,lat) is the geo position of pixel (0,0) (top-left of the patch);
    +x is east, +y is south. Local equirectangular approximation (fine at house
    scale).
    """
    m_per_deg_lat = 111_320.0
    m_per_deg_lng = 111_320.0 * np.cos(np.radians(origin_lat))
    poly = []
    for x, y in box_px:
        lng = origin_lng + (x * mpp) / m_per_deg_lng
        lat = origin_lat - (y * mpp) / m_per_deg_lat
        poly.append([round(float(lng), 7), round(float(lat), 7)])
    if poly and poly[0] != poly[-1]:
        poly.append(poly[0])
    return poly
