"""Pure planar geometry primitives.

Coordinates are local planar metres. A ring is a closed sequence of points
where the last point repeats the first. No CRS, no I/O, no domain rules live
here; the functions are the smallest testable units of computational geometry
the engine needs.

Every predicate uses a small tolerance so that values produced by the offset
and placement arithmetic are handled correctly.
"""

from __future__ import annotations

import math
from typing import Sequence

Point = tuple[float, float]
Ring = list[Point]

EPS = 1e-9


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def signed_area(ring: Sequence[Point]) -> float:
    """Shoelace area of a closed ring. Positive for counter-clockwise rings."""
    n = len(ring)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def shoelace_area(ring: Sequence[Point]) -> float:
    """Absolute area of a closed ring, in the coordinate unit squared."""
    return abs(signed_area(ring))


def ring_is_closed(ring: Sequence[Point]) -> bool:
    if len(ring) < 4:
        return False
    first = ring[0]
    last = ring[-1]
    return math.hypot(first[0] - last[0], first[1] - last[1]) <= EPS


def has_zero_length_edge(ring: Sequence[Point]) -> bool:
    for i in range(len(ring) - 1):
        a = ring[i]
        b = ring[i + 1]
        if math.hypot(a[0] - b[0], a[1] - b[1]) <= EPS:
            return True
    return False


def _on_segment(a: Point, b: Point, p: Point, eps: float = EPS) -> bool:
    if abs(_cross(a, b, p)) > eps:
        return False
    return (
        min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps
        and min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps
    )


def segments_intersect(p1: Point, p2: Point, q1: Point, q2: Point, eps: float = EPS) -> bool:
    """True when the two closed segments touch at any point."""
    d1 = _cross(q1, q2, p1)
    d2 = _cross(q1, q2, p2)
    d3 = _cross(p1, p2, q1)
    d4 = _cross(p1, p2, q2)
    if ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and (
        (d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)
    ):
        return True
    if abs(d1) <= eps and _on_segment(q1, q2, p1, eps):
        return True
    if abs(d2) <= eps and _on_segment(q1, q2, p2, eps):
        return True
    if abs(d3) <= eps and _on_segment(p1, p2, q1, eps):
        return True
    if abs(d4) <= eps and _on_segment(p1, p2, q2, eps):
        return True
    return False


def segments_properly_intersect(p1: Point, p2: Point, q1: Point, q2: Point, eps: float = EPS) -> bool:
    """True only when the two segments cross through each other's interiors."""
    d1 = _cross(q1, q2, p1)
    d2 = _cross(q1, q2, p2)
    d3 = _cross(p1, p2, q1)
    d4 = _cross(p1, p2, q2)
    return ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and (
        (d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)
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
    """True for a simple ring whose turns all share one sign."""
    pts = list(ring)
    m = len(pts) - 1
    sign = 0
    for i in range(m):
        a = pts[i]
        b = pts[(i + 1) % m]
        c = pts[(i + 2) % m]
        cr = _cross(a, b, c)
        if abs(cr) <= EPS:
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


def _line_intersection(
    line1: tuple[float, float, float, float], line2: tuple[float, float, float, float]
) -> Point | None:
    """Intersection of two infinite lines, each (px, py, dx, dy)."""
    x1, y1, dx1, dy1 = line1
    x2, y2, dx2, dy2 = line2
    denom = dx1 * dy2 - dy1 * dx2
    if abs(denom) <= EPS:
        return None
    t = ((x2 - x1) * dy2 - (y2 - y1) * dx2) / denom
    return (x1 + t * dx1, y1 + t * dy1)


def offset_ring_inward(ring: Sequence[Point], distances: Sequence[float]) -> Ring:
    """Offset a closed ring inward by one distance per edge.

    The ring is normalized to counter-clockwise first so inward normals point
    into the polygon. The result is a closed ring. It is the caller's job to
    reject a degenerate or self-intersecting result; this function only does
    the mitered offset arithmetic.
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
        if length <= EPS:
            raise ValueError("zero-length edge")
        nx = -dy / length
        ny = dx / length
        d = dists[i]
        lines.append((x1 + d * nx, y1 + d * ny, dx, dy))

    out: Ring = []
    for i in range(m):
        p = _line_intersection(lines[(i - 1) % m], lines[i])
        if p is None:
            raise ValueError("parallel adjacent offset edges")
        out.append(p)
    out.append(out[0])
    return out
