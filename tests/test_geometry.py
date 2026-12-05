from parcelmassing import geometry


def test_shoelace_rectangle():
    ring = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    assert geometry.shoelace_area(ring) == 1500.0


def test_signed_area_orientation():
    ccw = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    cw = list(reversed(ccw))
    assert geometry.signed_area(ccw) > 0
    assert geometry.signed_area(cw) < 0


def test_ring_is_closed():
    assert geometry.ring_is_closed([(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)])
    assert not geometry.ring_is_closed([(0, 0), (1, 0), (1, 1), (0, 1)])


def test_zero_length_edge():
    assert geometry.has_zero_length_edge([(0, 0), (0, 0), (1, 0), (0, 0)])
    assert not geometry.has_zero_length_edge([(0, 0), (1, 0), (1, 1), (0, 0)])


def test_bowtie_self_intersects():
    bowtie = [(0.0, 0.0), (10.0, 10.0), (10.0, 0.0), (0.0, 10.0), (0.0, 0.0)]
    assert geometry.ring_self_intersects(bowtie)


def test_square_does_not_self_intersect():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)]
    assert not geometry.ring_self_intersects(square)


def test_point_in_polygon():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)]
    assert geometry.point_in_polygon((5.0, 5.0), square) == 1
    assert geometry.point_in_polygon((0.0, 5.0), square) == 0
    assert geometry.point_in_polygon((15.0, 5.0), square) == -1


def test_polygon_contains_polygon():
    outer = [(0.0, 0.0), (20.0, 0.0), (20.0, 40.0), (0.0, 40.0), (0.0, 0.0)]
    inner = [(5.0, 5.0), (15.0, 5.0), (15.0, 35.0), (5.0, 35.0), (5.0, 5.0)]
    overhang = [(5.0, 5.0), (25.0, 5.0), (25.0, 35.0), (5.0, 35.0), (5.0, 5.0)]
    assert geometry.polygon_contains_polygon(outer, inner)
    assert not geometry.polygon_contains_polygon(outer, overhang)


def test_is_convex():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)]
    concave = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (5.0, 5.0), (0.0, 10.0), (0.0, 0.0)]
    assert geometry.is_convex(square)
    assert not geometry.is_convex(concave)


def test_offset_rectangle_by_uniform_five():
    rect = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    offset = geometry.offset_ring_inward(rect, [5.0, 5.0, 5.0, 5.0])
    assert offset == [(5.0, 5.0), (25.0, 5.0), (25.0, 45.0), (5.0, 45.0), (5.0, 5.0)]
    assert geometry.shoelace_area(offset) == 800.0


def test_floor_div_snaps_exact_decimal_ratios():
    assert geometry.floor_div(12.6, 4.2) == 3
    assert geometry.floor_div(0.3, 0.1) == 3
    assert geometry.floor_div(14.7, 4.9) == 3
    assert geometry.floor_div(3068.3, 613.6600000000001) == 5


def test_floor_div_rejects_over_limit():
    assert geometry.floor_div(2.999, 1.0) == 2
    assert geometry.floor_div(5.9, 1.0) == 5


def test_remove_collinear_vertices():
    ring = [(0.0, 0.0), (15.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    simplified = geometry.remove_collinear_vertices(ring)
    assert simplified == [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]


def test_remove_collinear_vertices_is_start_independent():
    plain = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    rotated = [(15.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0), (15.0, 0.0)]
    simplified = geometry.remove_collinear_vertices(rotated)
    assert len(simplified) == 5
    assert geometry.shoelace_area(simplified) == 1500.0
    assert set(simplified[:-1]) == set(plain[:-1])
