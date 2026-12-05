"""Pure planar geometry primitives.

Coordinates are local planar metres. A ring is a closed sequence of points
where the last point repeats the first. No CRS, no I/O, no domain rules live
here; the functions are the smallest testable units of computational geometry
the engine needs.

Every predicate works against a metric tolerance in metres, never a bare
cross product: a cross product has units of area, so comparing it to a fixed
constant conflates the perpendicular gap with the edge length. The tolerance
has an absolute floor near the origin and grows with the coordinate ULP far
from it, so a ring rotated into UTM coordinates (where one ULP is already
a nanometre or more) is judged by the same physical standard as a ring at
the origin, while a genuine bend orders of magnitude above the ULP is still
seen exactly.
"""

from __future__ import annotations

import math
from typing import Sequence

Point = tuple[float, float]
Ring = list[Point]

EPS = 1e-9

# Predicate tolerance budget in ULPs of the coordinate scale. Rotating,
# translating back and forth, or offsetting a ring moves a vertex by a few
# ULPs of the coordinate magnitude, never by metres; 64 ULPs covers that
# arithmetic with an order of magnitude to spare. Near the origin the
# absolute floor EPS governs instead, so behaviour there is unchanged.
_ULP_BUDGET = 64.0

# Floor thresholds. Zoning numbers are entered as decimals, but binary floating
# point can place an exactly-divisible ratio a hair below the integer (for
# example 12.6 / 4.2 and 0.3 / 0.1). Plain floor division then loses a legal
# storey. A quotient within this tolerance of an integer is snapped up to it;
# the tolerance is one part per billion of a storey, far below any construction
# tolerance, so a genuinely over-limit ratio is still floored down.
FLOOR_EPS = 1e-9


def floor_div(numerator: float, denominator: float) -> int:
    """Floor ``numerator / denominator``, snapping a quotient within
    ``FLOOR_EPS`` of an integer up to that integer.

    Decimal zoning numbers such as 12.6 / 4.2 are exactly divisible, but their
    binary representation is not; without the snap, ``floor`` would drop a
    legal storey. The tolerance is far below any construction tolerance, so a
    genuinely over-limit ratio (say 2.999 in place of 3.0) is still floored
    down.
    """
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    quotient = numerator / denominator
    nearest = round(quotient)
    if abs(quotient - nearest) <= FLOOR_EPS:
        return int(nearest)
    return math.floor(quotient)


def coordinate_tolerance(*points: Point) -> float:
    """Metric tolerance in metres for geometric predicates near ``points``.

    Near the origin the floor ``EPS`` applies. Far from the origin (a UTM
    parcel near northing 9.38e6, where one ULP is already 2e-9 m) a fixed
    1e-9 m tolerance is below the representation itself, so the tolerance
    scales with the coordinate ULP. The result stays orders of magnitude
    below any genuine feature: a real bend, setback or skew is micrometres
    or more, while this bound is nanometres even at UTM scale.
    """
    scale = 1.0
    for x, y in points:
        scale = max(scale, abs(x), abs(y))
    return max(EPS, _ULP_BUDGET * math.ulp(scale))


def remove_collinear_vertices(ring: Sequence[Point]) -> Ring:
    """Drop vertices that lie on the straight segment between their two
    neighbours, including the vertex a ring happens to start on.

    A valid ring with a collinear vertex describes the same geometry without
    it, and the mitered inward offset needs the simplified form (two collinear
    adjacent edges would otherwise offset to parallel lines with no
    intersection). The ring is walked as a cycle, so the result does not depend
    on which vertex the caller listed first.
    """
    pts = list(ring)
    if len(pts) < 4:
        return pts
    open_ring = pts[:-1]
    changed = True
    while changed and len(open_ring) > 3:
        changed = False
        for i in range(len(open_ring)):
            a = open_ring[i - 1]
            b = open_ring[i]
            c = open_ring[(i + 1) % len(open_ring)]
            # Perpendicular error is a length in metres, independent of edge
            # length; the cross product is compared against tolerance times
            # span so the units match. A near-coincident a-c pair is not a
            # simplification candidate: dropping b would hide a spike.
            tol = coordinate_tolerance(a, b, c)
            span = math.dist(a, c)
            if span > tol and abs(_cross(a, c, b)) <= tol * span and (
                min(a[0], c[0]) - tol <= b[0] <= max(a[0], c[0]) + tol
                and min(a[1], c[1]) - tol <= b[1] <= max(a[1], c[1]) + tol
            ):
                del open_ring[i]
                changed = True
                break
    return open_ring + [open_ring[0]]


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def signed_area(ring: Sequence[Point]) -> float:
    """Shoelace area of a closed ring. Positive for counter-clockwise rings.

    The products are computed on coordinates shifted by the first vertex, so
    the sum stays accurate for rings far from the origin (a UTM parcel near
    (668000, 4542000) would otherwise lose centimetres to cancellation).
    """
    n = len(ring)
    if n < 3:
        return 0.0
    x0, y0 = ring[0]
    total = 0.0
    for i in range(n - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        total += (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    return total / 2.0


def shoelace_area(ring: Sequence[Point]) -> float:
    """Absolute area of a closed ring, in the coordinate unit squared."""
    return abs(signed_area(ring))


def ring_is_closed(ring: Sequence[Point]) -> bool:
    if len(ring) < 4:
        return False
    first = ring[0]
    last = ring[-1]
    tol = coordinate_tolerance(first, last)
    return math.hypot(first[0] - last[0], first[1] - last[1]) <= tol


def has_zero_length_edge(ring: Sequence[Point]) -> bool:
    for i in range(len(ring) - 1):
        a = ring[i]
        b = ring[i + 1]
        if math.hypot(a[0] - b[0], a[1] - b[1]) <= coordinate_tolerance(a, b):
            return True
    return False


def _on_segment(a: Point, b: Point, p: Point, eps: float | None = None) -> bool:
    """True when ``p`` lies on the closed segment ``a``-``b``.

    ``eps`` overrides the metric tolerance in metres; by default it is the
    coordinate-ULP-aware tolerance of the three points. The cross product is
    compared against tolerance times segment length so the test measures a
    perpendicular distance, not an area.
    """
    tol = coordinate_tolerance(a, b, p) if eps is None else eps
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if length <= tol:
        return math.hypot(p[0] - a[0], p[1] - a[1]) <= tol
    if abs(_cross(a, b, p)) > tol * length:
        return False
    return (
        min(a[0], b[0]) - tol <= p[0] <= max(a[0], b[0]) + tol
        and min(a[1], b[1]) - tol <= p[1] <= max(a[1], b[1]) + tol
    )


def _segment_crosses(
    p1: Point, p2: Point, q1: Point, q2: Point, tol: float
) -> tuple[tuple[float, float, float, float], float, float]:
    """Orientations of each segment's endpoints against the other segment.

    Returns the four cross products plus the cross tolerance per segment.
    ``d1``/``d2`` measure the endpoints of p against the line q1-q2, so they
    are compared against ``tol`` times the length of q (a cross is gap times
    length); ``d3``/``d4`` likewise against the length of p.
    """
    len_p = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    len_q = math.hypot(q2[0] - q1[0], q2[1] - q1[1])
    tol_p = tol * max(len_p, tol)
    tol_q = tol * max(len_q, tol)
    d1 = _cross(q1, q2, p1)
    d2 = _cross(q1, q2, p2)
    d3 = _cross(p1, p2, q1)
    d4 = _cross(p1, p2, q2)
    return (d1, d2, d3, d4), tol_p, tol_q


def segments_intersect(p1: Point, p2: Point, q1: Point, q2: Point, eps: float | None = None) -> bool:
    """True when the two closed segments touch at any point."""
    tol = coordinate_tolerance(p1, p2, q1, q2) if eps is None else eps
    (d1, d2, d3, d4), tol_p, tol_q = _segment_crosses(p1, p2, q1, q2, tol)
    if ((d1 > tol_q and d2 < -tol_q) or (d1 < -tol_q and d2 > tol_q)) and (
        (d3 > tol_p and d4 < -tol_p) or (d3 < -tol_p and d4 > tol_p)
    ):
        return True
    if abs(d1) <= tol_q and _on_segment(q1, q2, p1, tol):
        return True
    if abs(d2) <= tol_q and _on_segment(q1, q2, p2, tol):
        return True
    if abs(d3) <= tol_p and _on_segment(p1, p2, q1, tol):
        return True
    if abs(d4) <= tol_p and _on_segment(p1, p2, q2, tol):
        return True
    return False


def segments_properly_intersect(p1: Point, p2: Point, q1: Point, q2: Point, eps: float | None = None) -> bool:
    """True only when the two segments cross through each other's interiors.

    The cross tolerances scale with the segment lengths and the coordinate
    ULP, so edges that are merely collinear within rotation noise (a shared
    boundary, a flush block wall) are not misread as crossings, while a real
    pinch or foldback still flips the signs well past the tolerance.
    """
    tol = coordinate_tolerance(p1, p2, q1, q2) if eps is None else eps
    (d1, d2, d3, d4), tol_p, tol_q = _segment_crosses(p1, p2, q1, q2, tol)
    return ((d1 > tol_q and d2 < -tol_q) or (d1 < -tol_q and d2 > tol_q)) and (
        (d3 > tol_p and d4 < -tol_p) or (d3 < -tol_p and d4 > tol_p)
    )


def ring_self_intersects(ring: Sequence[Point]) -> bool:
    """True when any two non-adjacent edges of a closed ring touch."""
    pts = list(ring)
    m = len(pts) - 1
    for i in range(m):
        a = pts[i]
        b = pts[i + 1]
        for j in range(i + 1, m):
            if j == i + 1:
                continue
            if i == 0 and j == m - 1:
                continue
            c = pts[j]
            d = pts[j + 1]
            if segments_intersect(a, b, c, d):
                return True
    return False


def is_convex(ring: Sequence[Point]) -> bool:
    """True for a simple ring whose turns all share one sign.

    Each turn's cross product is weighed against the metric tolerance times
    the adjacent edge lengths, so float noise on a collinear split edge at
    UTM scale (a few ULPs over tens of metres, well past a bare 1e-9) does
    not flip a straight line into a reflex vertex, while a genuine bend of
    micrometres still registers.
    """
    pts = list(ring)
    m = len(pts) - 1
    tol = coordinate_tolerance(*pts)
    sign = 0
    for i in range(m):
        a = pts[i]
        b = pts[(i + 1) % m]
        c = pts[(i + 2) % m]
        cr = _cross(a, b, c)
        tol_cr = tol * (math.dist(a, b) + math.dist(b, c))
        if abs(cr) <= tol_cr:
            continue
        s = 1 if cr > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


def point_in_polygon(point: Point, ring: Sequence[Point]) -> int:
    """Ray-casting classification. -1 outside, 0 on boundary, 1 inside."""
    x, y = point
    pts = list(ring)
    n = len(pts) - 1
    inside = False
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        if _on_segment((x1, y1), (x2, y2), (x, y)):
            return 0
        if (y1 > y) != (y2 > y):
            xint = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < xint:
                inside = not inside
    return 1 if inside else -1


def polygon_contains_polygon(outer: Sequence[Point], inner: Sequence[Point]) -> bool:
    """True when ``inner`` lies fully inside or on ``outer``.

    Area alone is not enough; a polygon that fits by area can still overhang a
    corner. Every inner vertex must sit inside or on the outer ring and no inner
    edge may properly cross an outer edge.
    """
    outer_pts = list(outer)
    inner_pts = list(inner)
    for p in inner_pts[:-1]:
        if point_in_polygon(p, outer_pts) < 0:
            return False
    m_out = len(outer_pts) - 1
    m_in = len(inner_pts) - 1
    for i in range(m_in):
        a = inner_pts[i]
        b = inner_pts[i + 1]
        for j in range(m_out):
            c = outer_pts[j]
            d = outer_pts[j + 1]
            if segments_properly_intersect(a, b, c, d):
                return False
    return True


def rings_overlap(a: Sequence[Point], b: Sequence[Point]) -> bool:
    """True when two closed rings share interior area.

    A parcel's exterior rings must be disjoint in area: they may touch at
    isolated vertices or along a shared edge, never overlap. Proper edge
    crossings, one ring inside another, and coincident rings all count as
    overlap.
    """
    pts_a = list(a)
    pts_b = list(b)
    for i in range(len(pts_a) - 1):
        for j in range(len(pts_b) - 1):
            if segments_properly_intersect(
                pts_a[i], pts_a[i + 1], pts_b[j], pts_b[j + 1]
            ):
                return True
    # A vertex or edge midpoint of one ring strictly inside the other means
    # containment (a midpoint catches a ring whose vertices all sit on the
    # boundary, such as a rotated square inscribed in a square).
    for ring, other in ((pts_a, pts_b), (pts_b, pts_a)):
        for p in ring[:-1]:
            if point_in_polygon(p, other) > 0:
                return True
        for i in range(len(ring) - 1):
            mid = (
                (ring[i][0] + ring[i + 1][0]) / 2.0,
                (ring[i][1] + ring[i + 1][1]) / 2.0,
            )
            if point_in_polygon(mid, other) > 0:
                return True
    # Coincident rings: each boundary carries every vertex of the other.
    if all(point_in_polygon(p, pts_b) == 0 for p in pts_a[:-1]) and all(
        point_in_polygon(p, pts_a) == 0 for p in pts_b[:-1]
    ):
        return True
    return False


def points_equal(a: Point, b: Point, eps: float | None = None) -> bool:
    """True when ``a`` and ``b`` coincide within the metric tolerance."""
    tol = coordinate_tolerance(a, b) if eps is None else eps
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


def on_segment(a: Point, b: Point, p: Point, eps: float | None = None) -> bool:
    """True when ``p`` lies on the closed segment ``a``-``b``."""
    return _on_segment(a, b, p, eps)


def _line_intersection(
    line1: tuple[float, float, float, float], line2: tuple[float, float, float, float]
) -> Point | None:
    """Intersection of two infinite lines, each (px, py, dx, dy).

    Parallelism is judged dimensionally: the denominator is edge-length
    cross edge-length times the sine of the angle, so it is compared against
    the metric tolerance times the summed lengths. Two genuinely
    perpendicular short edges (denominator ~ length squared) still
    intersect; only an angle below the coordinate resolution reads as
    parallel.
    """
    x1, y1, dx1, dy1 = line1
    x2, y2, dx2, dy2 = line2
    denom = dx1 * dy2 - dy1 * dx2
    tol = coordinate_tolerance((x1, y1), (x2, y2))
    len1 = math.hypot(dx1, dy1)
    len2 = math.hypot(dx2, dy2)
    if abs(denom) <= tol * (len1 + len2):
        return None
    t = ((x2 - x1) * dy2 - (y2 - y1) * dx2) / denom
    return (x1 + t * dx1, y1 + t * dy1)


def _mitered_vertices(
    lines: Sequence[tuple[float, float, float, float]]
) -> list[Point]:
    out: list[Point] = []
    m = len(lines)
    for i in range(m):
        p = _line_intersection(lines[(i - 1) % m], lines[i])
        if p is None:
            raise ValueError("parallel adjacent offset edges")
        out.append(p)
    return out


def _satisfies_halfplanes(
    vertices: Sequence[Point],
    lines: Sequence[tuple[float, float, float, float]],
    diameter: float,
) -> bool:
    """True when every vertex lies on or inside every offset half-plane.

    A mitered offset is the true inward offset of a convex ring only when no
    offset edge is eliminated; an eliminated edge leaves its mitered vertices
    outside some other offset half-plane. The tolerance scales with the ring
    so float noise never counts as a violation, while a genuinely eliminated
    edge (a setback past half a dimension) violates by metres.
    """
    metric = coordinate_tolerance(*vertices)
    for px, py, dx, dy in lines:
        length = math.hypot(dx, dy)
        tolerance = metric * length * max(1.0, diameter)
        for vx, vy in vertices:
            side = dx * (vy - py) - dy * (vx - px)
            if side < -tolerance:
                return False
    return True


def _clip_halfplane(
    points: Sequence[Point], line: tuple[float, float, float, float]
) -> list[Point]:
    """Sutherland-Hodgman clip of a convex vertex list by one half-plane.

    The half-plane's interior is the left side of the directed line
    (cross of the direction with ``x - p`` non-negative), matching the
    counter-clockwise offset lines.
    """
    px, py, dx, dy = line

    def side(p: Point) -> float:
        return dx * (p[1] - py) - dy * (p[0] - px)

    out: list[Point] = []
    n = len(points)
    for i in range(n):
        s = points[i - 1]
        e = points[i]
        ds = side(s)
        de = side(e)
        if de >= 0:
            if ds < 0:
                t = ds / (ds - de)
                out.append((s[0] + t * (e[0] - s[0]), s[1] + t * (e[1] - s[1])))
            out.append(e)
        elif ds > 0:
            t = ds / (ds - de)
            out.append((s[0] + t * (e[0] - s[0]), s[1] + t * (e[1] - s[1])))
    return out


def _ring_diameter(points: Sequence[Point]) -> float:
    best = 0.0
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            best = max(best, math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1]))
    return best


def _clip_to_halfplanes(
    points: Sequence[Point], lines: Sequence[tuple[float, float, float, float]]
) -> list[Point]:
    clipped = list(points)
    for line in lines:
        if not clipped:
            break
        clipped = _clip_halfplane(clipped, line)
    return clipped


class EmptyOffsetError(ValueError):
    """The offset half-planes intersect in nothing: no buildable area."""


def offset_ring_inward(ring: Sequence[Point], distances: Sequence[float]) -> Ring:
    """Offset a closed ring inward by one distance per edge.

    The ring is normalized to counter-clockwise first so inward normals point
    into the polygon. The true inward offset of a convex ring is the
    intersection of its per-edge offset half-planes. When no offset edge is
    eliminated that intersection equals the mitered offset, which is returned
    verbatim. When an edge is eliminated (a setback that eats a whole side,
    or one past half a dimension) the mitered vertices fall outside the
    half-planes and the exact intersection is computed by convex clipping
    instead. An empty intersection raises ``ValueError``. The result is a
    closed ring; a clipped ring starts at its lexicographically smallest
    vertex for a stable output order.
    """
    pts = list(ring)
    dists = list(distances)
    m = len(pts) - 1
    if m < 3:
        raise ValueError("ring has fewer than three edges")
    if len(dists) != m:
        raise ValueError("distance count must equal edge count")
    if signed_area(pts) < 0:
        pts = pts[::-1]
        dists = dists[::-1]

    lines: list[tuple[float, float, float, float]] = []
    for i in range(m):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy)
        if length <= coordinate_tolerance(pts[i], pts[i + 1]):
            raise ValueError("zero-length edge")
        nx = -dy / length
        ny = dx / length
        d = dists[i]
        lines.append((x1 + d * nx, y1 + d * ny, dx, dy))

    diameter = _ring_diameter(pts[:-1])
    miters = _mitered_vertices(lines)
    clipped = not _satisfies_halfplanes(miters, lines, diameter)
    vertices = _clip_to_halfplanes(pts[:-1], lines) if clipped else miters
    out: list[Point] = []
    for p in vertices:
        if not out or not points_equal(out[-1], p):
            out.append(p)
    if len(out) > 1 and points_equal(out[0], out[-1]):
        out.pop()
    if len(out) < 3:
        raise EmptyOffsetError("setbacks empty the envelope")
    if clipped:
        start = min(range(len(out)), key=out.__getitem__)
        out = out[start:] + out[:start]
    offset = out + [out[0]]
    # Area divided by half the perimeter approximates the width of a thin sliver.
    perimeter = sum(math.dist(a, b) for a, b in zip(offset, offset[1:]))
    if signed_area(offset) <= 0.5 * perimeter * coordinate_tolerance(*pts, *out):
        raise EmptyOffsetError("setbacks empty the envelope")
    return offset
