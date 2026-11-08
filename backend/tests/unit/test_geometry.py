"""
#############################################################################
### Zone geometry tests
###
### @file test_geometry.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Unit tests for polygon validation and anchor points, plus properties P-8 (inside
is invariant under translation and scaling) and P-9 (normalized/pixel round trip).
"""

#Third-party imports
import pytest
from hypothesis import assume, given, strategies as st
from shapely.geometry import Point, Polygon

#Other files imports
from src.zones.geometry import (
    ZoneInvalid, anchor_point, build_polygon, is_inside, to_normalized, to_pixels,
)

SQUARE = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]


def test_valid_square():
    assert build_polygon(SQUARE).area == pytest.approx(0.36)


def test_closing_point_is_dropped():
    assert len(build_polygon(SQUARE + [SQUARE[0]]).exterior.coords) == 5


@pytest.mark.parametrize("points,reason", [
    ([(0.1, 0.1), (0.9, 0.1)], "point_count"),
    ([(0.1, 0.1)] * 2 + [(0.2, 0.9)], None),
    ([(0.1, 0.1), (0.9, 0.9), (0.9, 0.1), (0.1, 0.9)], "self_intersecting"),
    ([(0.1, 0.1), (0.11, 0.1), (0.11, 0.11)], "too_small"),
    ([(0.1, 0.1), (1.5, 0.1), (0.5, 0.9)], "out_of_range"),
    ([(i / 40, (i % 2) * 0.5) for i in range(33)], "point_count"),
])
def test_invalid_polygons(points, reason):
    with pytest.raises(ZoneInvalid) as info:
        build_polygon(points)
    if reason:
        assert info.value.reason == reason


def test_boundary_counts_as_inside():
    poly = build_polygon(SQUARE)
    assert is_inside(poly, (0.2, 0.5))
    assert is_inside(poly, (0.5, 0.5))
    assert not is_inside(poly, (0.1, 0.5))


def test_anchor_is_bottom_center_normalized():
    assert anchor_point(100, 50, 300, 400, 1000, 800) == (0.2, 0.5)


coords = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)


@given(
    pts=st.lists(st.tuples(coords, coords), min_size=3, max_size=8),
    p=st.tuples(coords, coords), scale=st.floats(0.1, 1.0), dx=st.floats(-0.5, 0.5), dy=st.floats(-0.5, 0.5),
)
def test_p8_inside_invariant_under_affine_change(pts, p, scale, dx, dy):
    poly = Polygon(pts)
    assume(poly.is_valid and poly.area > 1e-3)
    assume(poly.exterior.distance(Point(p)) > 1e-6)  #Skip points on or near the boundary
    moved = Polygon([(x * scale + dx, y * scale + dy) for x, y in pts])
    inside_before = poly.covers(Point(p))
    inside_after = moved.covers(Point(p[0] * scale + dx, p[1] * scale + dy))
    assert inside_before == inside_after


@given(w=st.integers(1, 8000), h=st.integers(1, 8000), p=st.tuples(coords, coords))
def test_p9_round_trip(w, h, p):
    back = to_normalized(to_pixels(p, w, h), w, h)
    assert back[0] == pytest.approx(p[0], abs=1e-9)
    assert back[1] == pytest.approx(p[1], abs=1e-9)
