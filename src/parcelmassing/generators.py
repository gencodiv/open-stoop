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


def _envelope_rectangle(rings: tuple[Ring, ...]) -> tuple[float, float, float, float] | None:
    """Return (min_x, min_y, width, depth) when the envelope is one axis-aligned
    rectangle, else None. The starting corner is not assumed."""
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
    corners = {(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)}
    if set(pts) != corners:
        return None
    for i in range(4):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % 4]
        if not (abs(x1 - x2) <= _EPS or abs(y1 - y2) <= _EPS):
            return None
        if math.hypot(x1 - x2, y1 - y2) <= _EPS:
            return None
    width = max_x - min_x
    depth = max_y - min_y
    if width <= _EPS or depth <= _EPS:
        return None
    return (min_x, min_y, width, depth)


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
    max_gfa = rules.kaks * parcel.area
    blocks: list[Block] = []
    for ring in envelope.rings:
        footprint = geometry.shoelace_area(ring)
        floors = max(1, int(max_gfa // footprint)) if footprint > 0 else 1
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
    target = min(max_footprint, envelope.area)
    width, depth = _rectangle_for_area(rect, target)
    min_x, min_y, _, _ = rect
    floors = max(1, int(rules.kaks * parcel.area // target))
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
    target = min(math.floor(rules.kaks * parcel.area / floors), envelope.area)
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
    """Generate the massing family, largest first is not assumed; order is fixed."""
    massings: list[Massing] = [
        _maximum_envelope_massing("maximum-envelope", envelope, rules, parcel)
    ]
    rect = _envelope_rectangle(envelope.rings)
    if rect is None:
        return massings
    massings.append(_slab_massing(parcel, envelope, rect, rules))
    massings.append(_tower_massing(parcel, envelope, rect, rules))
    return massings
