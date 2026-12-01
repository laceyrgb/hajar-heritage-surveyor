"""Offline synthetic-raster tests for house_detect — no network, no GPU."""
import cv2
import numpy as np

import house_detect as hd


def _canvas(size=300, bg=180):
    rng = np.random.default_rng(0)
    img = np.full((size, size, 3), bg, np.uint8)
    noise = rng.integers(-12, 12, (size, size, 3))
    return np.clip(img.astype(int) + noise, 0, 255).astype(np.uint8)


def _draw_rect(img, cx, cy, w, h, angle=0, color=60, thickness=2):
    box = cv2.boxPoints(((cx, cy), (w, h), angle)).astype(np.int32)
    cv2.drawContours(img, [box], 0, (color, color, color), thickness)
    return img


def test_detects_rectangle_of_known_size():
    # mpp=0.15 (z20-ish); 40px x 30px = 6.0m x 4.5m = 27 m2, aspect 1.33
    img = _canvas()
    _draw_rect(img, 150, 150, 40, 30, angle=0)
    dets = hd.detect_rectangles(img, mpp=0.15)
    assert dets, "should detect the rectangle"
    d = max(dets, key=lambda x: x.score)
    assert 5.0 <= d.length_m <= 7.0
    assert 3.5 <= d.width_m <= 5.5
    assert 1.1 <= d.aspect <= 1.6
    assert 18 <= d.area_m2 <= 60


def test_rejects_filled_circle():
    img = _canvas()
    cv2.circle(img, (150, 150), 22, (60, 60, 60), -1)
    dets = hd.detect_rectangles(img, mpp=0.15)
    # a tomb/enclosure blob must not be reported as a tight rectangle
    assert not any(d.rectangularity >= 0.95 for d in dets)


def test_rejects_out_of_envelope():
    img = _canvas()
    _draw_rect(img, 80, 80, 8, 6, angle=0)        # ~1m -> too small
    _draw_rect(img, 200, 200, 200, 160, angle=0)  # ~30m -> too large
    dets = hd.detect_rectangles(img, mpp=0.15)
    for d in dets:
        assert 18 <= d.area_m2 <= 60


def test_detects_rotated_rectangle():
    img = _canvas()
    _draw_rect(img, 150, 150, 40, 28, angle=35)
    dets = hd.detect_rectangles(img, mpp=0.15)
    assert dets
    d = max(dets, key=lambda x: x.score)
    assert 18 <= d.area_m2 <= 60


def test_dedupe_collapses_overlapping():
    box = [[10, 10], [50, 10], [50, 40], [10, 40]]
    a = hd.Detection(30, 25, box, 6.0, 4.5, 1.33, 27.0, 0.0, 0.9, 0.9)
    b = hd.Detection(31, 26, [[11, 11], [51, 11], [51, 41], [11, 41]],
                     6.0, 4.5, 1.33, 27.0, 0.0, 0.8, 0.8)
    far = hd.Detection(200, 200, [[190, 190], [230, 190], [230, 220], [190, 220]],
                       6.0, 4.5, 1.33, 27.0, 0.0, 0.85, 0.85)
    kept = hd.dedupe([a, b, far], iou_thresh=0.4)
    assert len(kept) == 2
    assert any(k.score == 0.9 for k in kept)


def test_pixel_box_to_lnglat_roundtrip():
    box = [[0, 0], [40, 0], [40, 30], [0, 30]]
    poly = hd.pixel_box_to_lnglat(box, origin_lng=56.5, origin_lat=26.1, mpp=0.15)
    assert poly[0] == poly[-1]            # closed ring
    assert poly[1][0] > poly[0][0]        # +x -> east
    assert poly[2][1] < poly[0][1]        # +y -> south


def test_empty_input_safe():
    img = np.full((100, 100, 3), 180, np.uint8)
    assert hd.detect_rectangles(img, mpp=0.15) == []


# --- Segment-assembly detector (LSD/Hough pivot) -----------------------------
# Real eroded foundations show as faint, BROKEN wall lines. Canny fragments them
# and closed-contour detection finds nothing (verified on real z20 imagery,
# 2026-05-30). These tests drive a detector that assembles rectangles from wall
# line-segments, tolerating the gaps.

def _dashed_rect(img, cx, cy, w, h, angle=0, color=110, thickness=2,
                 dash=8, gap=6):
    """Draw a rectangle whose walls are broken into dashes (eroded foundation)."""
    box = cv2.boxPoints(((cx, cy), (w, h), angle))
    for i in range(4):
        p0, p1 = box[i], box[(i + 1) % 4]
        seg = p1 - p0
        length = float(np.hypot(*seg))
        if length == 0:
            continue
        direction = seg / length
        t = 0.0
        while t < length:
            a = p0 + direction * t
            b = p0 + direction * min(t + dash, length)
            cv2.line(img, tuple(a.astype(int)), tuple(b.astype(int)),
                     (color, color, color), thickness)
            t += dash + gap
    return img


def test_closed_contour_misses_broken_rectangle():
    # Motivating fact: the original primitive fails on broken walls.
    img = _canvas()
    _dashed_rect(img, 150, 150, 40, 30, angle=0)
    assert hd.detect_rectangles(img, mpp=0.15) == []


def test_segments_detect_broken_rectangle():
    # 40px x 30px @ mpp 0.15 = 6.0m x 4.5m = 27 m2, aspect 1.33
    img = _canvas()
    _dashed_rect(img, 150, 150, 40, 30, angle=0)
    dets = hd.detect_rectangles_segments(img, mpp=0.15)
    assert dets, "segment detector should recover the broken rectangle"
    d = max(dets, key=lambda x: x.score)
    assert 5.0 <= d.length_m <= 7.0
    assert 3.5 <= d.width_m <= 5.5
    assert 18 <= d.area_m2 <= 60


def test_segments_detect_rotated_broken_rectangle():
    img = _canvas()
    _dashed_rect(img, 150, 150, 40, 28, angle=35)
    dets = hd.detect_rectangles_segments(img, mpp=0.15)
    assert dets
    d = max(dets, key=lambda x: x.score)
    assert 18 <= d.area_m2 <= 60


def test_segments_reject_parallel_lines_without_closure():
    # Terrace / falaj walls: long parallel lines, NO perpendicular cross-walls.
    # Must NOT be reported as houses.
    img = _canvas()
    cv2.line(img, (40, 120), (260, 120), (90, 90, 90), 2)
    cv2.line(img, (40, 150), (260, 150), (90, 90, 90), 2)
    dets = hd.detect_rectangles_segments(img, mpp=0.15)
    assert dets == [], "parallel lines without closure are not houses"


def test_segments_reject_circle():
    # Circular tomb / enclosure must not read as a rectangle.
    img = _canvas()
    cv2.circle(img, (150, 150), 22, (70, 70, 70), 2)
    dets = hd.detect_rectangles_segments(img, mpp=0.15)
    assert dets == []


def test_segments_reject_out_of_envelope():
    img = _canvas(size=500)
    _dashed_rect(img, 80, 80, 8, 6, angle=0)          # ~1 m -> too small
    _dashed_rect(img, 300, 300, 200, 160, angle=0)    # ~30 m -> too large
    dets = hd.detect_rectangles_segments(img, mpp=0.15)
    for d in dets:
        assert 18 <= d.area_m2 <= 60


def test_segments_empty_input_safe():
    img = np.full((100, 100, 3), 180, np.uint8)
    assert hd.detect_rectangles_segments(img, mpp=0.15) == []


def test_segments_ignore_subwall_texture_fragments():
    # Short fragments (rocky-terrain texture) are too small to be a house side
    # and must not be assembled into a detection, even if they happen to align.
    img = _canvas()
    rng = np.random.default_rng(3)
    for _ in range(40):
        x, y = rng.integers(20, 280, 2)
        ang = float(rng.integers(0, 180))
        _draw_rect(img, int(x), int(y), 6, 2, angle=ang, color=70, thickness=1)
    dets = hd.detect_rectangles_segments(img, mpp=0.15)
    assert dets == []


def test_segment_detections_flow_through_dedupe_and_geo():
    img = _canvas()
    _dashed_rect(img, 150, 150, 40, 30, angle=0)
    dets = hd.detect_rectangles_segments(img, mpp=0.15)
    assert dets
    # same Detection contract as the closed-contour detector
    kept = hd.dedupe(dets, iou_thresh=0.4)
    assert kept
    poly = hd.pixel_box_to_lnglat(kept[0].box_px, origin_lng=56.5,
                                  origin_lat=26.1, mpp=0.15)
    assert poly[0] == poly[-1]
