"""Massing generators: the typology family.

The engine is typology-driven, not envelope-driven. Coverage, FAR and height
underdetermine form, so the engine emits a family of massings and reports which
rule each one is up against, rather than a single largest legal box.

v1 generates:

* ``maximum-envelope``, the reference massing that fills the buildable
  envelope (Design A's largest box, reported even when it is non-compliant).
* ``slab``, the max-coverage form that spends footprint before height.
* ``tower``, the max-height form that spends height before footprint.

``slab`` and ``tower`` need an axis-aligned rectangular envelope to place a
block exactly. For other convex envelopes the family contains only the
``maximum-envelope`` reference.
"""

from __future__ import annotations

import math

from . import geometry
from .errors import InfeasibleError
from .model import Block, BuildableEnvelope, Massing, Parcel, Ring, ZoningRules

_EPS = 1e-6
_RECT_EPS = 1e-6


def _envelope_rectangle(rings: tuple[Ring, ...]) -> tuple[float, float, float, float] | None:
    """Return (min_x, min_y, width, depth) of a conservative axis-aligned
    rectangle inscribed in the envelope, else None. The starting corner is
    not assumed.

    The mitered offset can land the four corners a hair apart on their shared
    axes (for example 4.9 versus 4.899999999999999), and a CRS roundtrip can
    skew a corner by a few coordinate ULPs, so corners are matched with a
    tolerance rather than exact float equality. The bounding box itself would
    extend past the real envelope by that skew, so each side is clamped to
    the vertices matched on it: the left side sits at the rightmost of the
    two left corners, and so on. The result is verified against real
    containment before it is returned; a skewed quad that fails verification
    yields None and the family falls back to the ``maximum-envelope``
    reference instead of placing a block outside the envelope.
    """
    if len(rings) != 1:
        return None
    ring = rings[0]
    pts = ring[:-1]
    if len(pts) != 4:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    if max_x - min_x <= _EPS or max_y - min_y <= _EPS:
        return None
    corners = [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)]
    matched: list[tuple[float, float] | None] = [None] * 4
    for p in pts:
        found = False
        for k, corner in enumerate(corners):
            if matched[k] is None and math.hypot(p[0] - corner[0], p[1] - corner[1]) <= _RECT_EPS:
                matched[k] = p
                found = True
                break
        if not found:
            return None
    if any(m is None for m in matched):
        return None
    bl, br, tr, tl = (m for m in matched if m is not None)
    x_lo = max(bl[0], tl[0])
    x_hi = min(br[0], tr[0])
    y_lo = max(bl[1], br[1])
    y_hi = min(tl[1], tr[1])
    width = x_hi - x_lo
    depth = y_hi - y_lo
    if width <= _EPS or depth <= _EPS:
        return None
    inscribed = [
        (x_lo, y_lo),
        (x_hi, y_lo),
        (x_hi, y_hi),
        (x_lo, y_hi),
        (x_lo, y_lo),
    ]
    if not geometry.polygon_contains_polygon(ring, inscribed):
        return None
    return (x_lo, y_lo, width, depth)


def _rectangle_for_area(
    rect: tuple[float, float, float, float], area: float
) -> tuple[float, float]:
    """Return (width, depth) of an axis-aligned rectangle of the given area that
    fits inside ``rect``, preferring the full width."""
    min_x, min_y, width, depth = rect
    if area <= 0:
        raise InfeasibleError("block area must be positive")
    if area > width * depth + _EPS:
        raise InfeasibleError("requested block area exceeds the envelope")
    if area / width <= depth + _EPS:
        return (width, area / width)
    if area / depth <= width + _EPS:
        return (area / depth, depth)
    raise InfeasibleError("no axis-aligned rectangle of the requested area fits")


def _block_ring(min_x: float, min_y: float, width: float, depth: float) -> Ring:
    return [
        (min_x, min_y),
        (min_x + width, min_y),
        (min_x + width, min_y + depth),
        (min_x, min_y + depth),
        (min_x, min_y),
    ]


def _maximum_envelope_massing(
    label: str, envelope: BuildableEnvelope, rules: ZoningRules, parcel: Parcel
) -> Massing:
    # The GFA budget is parcel-wide, so on a multipart envelope it is divided
    # between the parts in proportion to their footprints; giving each part
    # the full budget overshoots KAKS by the part count. Storeys are also
    # capped by Hmaks, as on every other massing.
    max_gfa = rules.kaks * parcel.area
    max_floors = rules.max_floors()
    footprints = [geometry.shoelace_area(ring) for ring in envelope.rings]
    total = sum(footprints)
    blocks: list[Block] = []
    for ring, footprint in zip(envelope.rings, footprints):
        if footprint > 0 and total > 0:
            share = max_gfa * footprint / total
            floors = max(1, min(max_floors, geometry.floor_div(share, footprint)))
        else:
            floors = 1
        blocks.append(
            Block(
                label=label,
                ring=list(ring),
                footprint=footprint,
                floors=floors,
                floor_height=rules.floor_height,
            )
        )
    return Massing(label=label, blocks=tuple(blocks))


def _slab_massing(
    parcel: Parcel,
    envelope: BuildableEnvelope,
    rect: tuple[float, float, float, float],
    rules: ZoningRules,
) -> Massing:
    max_footprint = rules.taks * parcel.area
    max_gfa = rules.kaks * parcel.area
    # The footprint is bounded by coverage, by the detected rectangle, and by
    # the FAR budget itself: a one-floor slab must already fit under KAKS. The
    # detected rectangle is the conservative inscribed one, so its area caps
    # the target rather than the (hair larger) raw envelope area.
    target = min(max_footprint, max_gfa, rect[2] * rect[3])
    if target <= _EPS:
        raise InfeasibleError("no positive footprint fits the rules")
    floors = min(rules.max_floors(), geometry.floor_div(max_gfa, target))
    if floors < 1:
        raise InfeasibleError("hmaks is smaller than one floor")
    width, depth = _rectangle_for_area(rect, target)
    min_x, min_y, _, _ = rect
    block = Block(
        label="slab",
        ring=_block_ring(min_x, min_y, width, depth),
        footprint=width * depth,
        floors=floors,
        floor_height=rules.floor_height,
    )
    return Massing(label="slab", blocks=(block,))


def _tower_massing(
    parcel: Parcel,
    envelope: BuildableEnvelope,
    rect: tuple[float, float, float, float],
    rules: ZoningRules,
) -> Massing:
    floors = rules.max_floors()
    if floors < 1:
        raise InfeasibleError("hmaks is smaller than one floor")
    max_gfa = rules.kaks * parcel.area
    # The footprint is the continuous FAR share of one floor, bounded by
    # coverage and by the detected rectangle. Flooring it to whole square
    # metres dropped sub-metre candidates entirely and shaved fractional ones.
    target = min(max_gfa / floors, rules.taks * parcel.area, rect[2] * rect[3])
    if target <= _EPS:
        raise InfeasibleError("no positive footprint fits the rules")
    width, depth = _rectangle_for_area(rect, target)
    min_x, min_y, _, _ = rect
    block = Block(
        label="tower",
        ring=_block_ring(min_x, min_y, width, depth),
        footprint=width * depth,
        floors=floors,
        floor_height=rules.floor_height,
    )
    return Massing(label="tower", blocks=(block,))


def generate_family(parcel: Parcel, envelope: BuildableEnvelope, rules: ZoningRules) -> list[Massing]:
    """Generate the massing family, largest first is not assumed; order is fixed.

    ``maximum-envelope`` is always produced. ``slab`` and ``tower`` are produced
    only when the envelope is one axis-aligned rectangle and the typology can
    be generated under the rules; an infeasible member is omitted so it cannot
    suppress the rest of the family.
    """
    massings: list[Massing] = [
        _maximum_envelope_massing("maximum-envelope", envelope, rules, parcel)
    ]
    rect = _envelope_rectangle(envelope.rings)
    if rect is None:
        return massings
    for generator in (_slab_massing, _tower_massing):
        try:
            massings.append(generator(parcel, envelope, rect, rules))
        except InfeasibleError:
            continue
    return massings