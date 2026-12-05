"""Domain model: typed structures, no scattered conditionals.

State is encoded as frozen dataclasses. Parsing external data happens at the
boundary (``io``), and arithmetic lives in the geometry and compliance layers.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

from . import geometry
from .errors import EnvelopeError, ParcelValidationError

Point = tuple[float, float]
Ring = list[Point]


def _rotate_to_front_edge(ring: Ring, front_start: Point, front_end: Point) -> Ring:
    """Rotate a normalized ring so edge 0 is the input's front edge.

    ``front_start`` and ``front_end`` are the first two vertices of the ring
    as the user wrote it. Reversing a clockwise ring moves its first edge to
    the end, and dropping a collinear start vertex shifts every edge index;
    either would silently reassign the front setback to another side. The
    ring is rotated so the edge carrying the input's first edge leads again.
    """
    open_ring = ring[:-1]
    n = len(open_ring)
    for i in range(n):
        a, b = open_ring[i], open_ring[(i + 1) % n]
        if (geometry.points_equal(a, front_start) and geometry.points_equal(b, front_end)) or (
            geometry.points_equal(a, front_end) and geometry.points_equal(b, front_start)
        ):
            return open_ring[i:] + open_ring[:i] + [open_ring[i]]
    # A collinear removal can merge the front edge into a longer edge; rotate
    # to the edge that carries it.
    for point in (front_start, front_end):
        for i in range(n):
            a, b = open_ring[i], open_ring[(i + 1) % n]
            if geometry.on_segment(a, b, point):
                return open_ring[i:] + open_ring[:i] + [open_ring[i]]
    return ring


@dataclass(frozen=True)
class Parcel:
    """One or more closed exterior rings in local planar metres.

    v1 supports exterior rings only; holes are a documented non-goal.
    """

    label: str
    rings: tuple[Ring, ...]
    area: float

    @classmethod
    def from_rings(cls, label: str, rings: Sequence[Sequence[Point]]) -> "Parcel":
        if not rings:
            raise ParcelValidationError(f"parcel '{label}' has no rings")
        parsed = [list(r) for r in rings]
        for ring in parsed:
            for x, y in ring:
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise ParcelValidationError(
                        f"parcel '{label}' has a non-finite coordinate"
                    )
            if not geometry.ring_is_closed(ring):
                raise ParcelValidationError(
                    f"parcel '{label}' has an unclosed ring; first and last vertex must match"
                )
            if geometry.has_zero_length_edge(ring):
                raise ParcelValidationError(
                    f"parcel '{label}' has a zero-length edge"
                )
            if geometry.ring_self_intersects(ring):
                raise ParcelValidationError(
                    f"parcel '{label}' self-intersects"
                )
            if geometry.shoelace_area(ring) <= geometry.EPS:
                raise ParcelValidationError(
                    f"parcel '{label}' has zero area"
                )
        for i in range(len(parsed)):
            for j in range(i + 1, len(parsed)):
                if geometry.rings_overlap(parsed[i], parsed[j]):
                    raise ParcelValidationError(
                        f"parcel '{label}' has overlapping exterior rings"
                    )
        # Canonicalize: normalize every ring to counter-clockwise and drop
        # collinear intermediate vertices so the mitered offset and rectangle
        # detection see the ring the user meant. Clockwise and counter-clockwise
        # input both describe the same parcel and are accepted. Either step can
        # move the input's first edge, so the ring is rotated back afterwards:
        # edge 0 is the front by contract.
        normalized: list[list[Point]] = []
        for ring in parsed:
            front_start, front_end = ring[0], ring[1]
            if geometry.signed_area(ring) < 0:
                ring = list(reversed(ring))
            simplified = geometry.remove_collinear_vertices(ring)
            normalized.append(_rotate_to_front_edge(simplified, front_start, front_end))
        area = sum(geometry.shoelace_area(r) for r in normalized)
        return cls(label=label, rings=tuple(normalized), area=area)


@dataclass(frozen=True)
class SetbackSpec:
    """User-supplied setbacks, in metres.

    ``uniform`` applies one distance to every edge. The per-role fields apply
    only to quadrilaterals, where edge 0 is the front, edge 1 the side, edge 2
    the rear and edge 3 the secondary front (defaulting to the side value).
    """

    uniform: float | None = None
    front: float | None = None
    side: float | None = None
    rear: float | None = None
    secondary_front: float | None = None

    def __post_init__(self) -> None:
        if self.uniform is None and self.front is None and self.side is None and self.rear is None:
            raise ValueError("setbacks require a uniform distance or per-role distances")
        for name, value in (
            ("uniform", self.uniform),
            ("front", self.front),
            ("side", self.side),
            ("rear", self.rear),
            ("secondary_front", self.secondary_front),
        ):
            if value is None:
                continue
            if not math.isfinite(value):
                raise ValueError(f"setback '{name}' must be a finite number")
            if value < 0:
                raise ValueError(f"setback '{name}' must not be negative")

    def edge_distances(self, ring: Sequence[Point]) -> list[float]:
        """Resolve per-edge setback distances for a closed ring."""
        edge_count = len(ring) - 1
        if self.uniform is not None:
            return [self.uniform] * edge_count
        if edge_count != 4:
            raise EnvelopeError(
                "per-role setbacks require a quadrilateral parcel; use a uniform setback for other shapes"
            )
        front = self.front if self.front is not None else 0.0
        side = self.side if self.side is not None else 0.0
        rear = self.rear if self.rear is not None else 0.0
        secondary = self.secondary_front if self.secondary_front is not None else side
        return [front, side, rear, secondary]


@dataclass(frozen=True)
class ZoningRules:
    """The three governing numbers plus the floor height.

    ``taks`` is the coverage ceiling (fraction of parcel area), ``kaks`` the
    floor-area-ratio ceiling (multiple of parcel area), ``hmaks`` the height
    ceiling in metres and ``floor_height`` the floor-to-floor height in metres.
    """

    taks: float
    kaks: float
    hmaks: float
    floor_height: float

    def __post_init__(self) -> None:
        for name, value in (
            ("taks", self.taks),
            ("kaks", self.kaks),
            ("hmaks", self.hmaks),
            ("floor_height", self.floor_height),
        ):
            if not math.isfinite(value):
                raise ValueError(f"zoning '{name}' must be a finite number")
        if not (0.0 < self.taks <= 1.0):
            raise ValueError("taks must be in (0, 1]")
        if self.kaks <= 0:
            raise ValueError("kaks must be positive")
        if self.hmaks <= 0:
            raise ValueError("hmaks must be positive")
        if self.floor_height <= 0:
            raise ValueError("floor_height must be positive")

    def max_floors(self) -> int:
        return geometry.floor_div(self.hmaks, self.floor_height)


@dataclass(frozen=True)
class BuildableEnvelope:
    """The parcel inset inward by each edge's setback."""

    rings: tuple[Ring, ...]
    area: float


@dataclass(frozen=True)
class Block:
    """One footprint polygon extruded over a whole number of floors."""

    label: str
    ring: Ring
    footprint: float
    floors: int
    floor_height: float

    @property
    def height(self) -> float:
        return self.floors * self.floor_height

    @property
    def gfa(self) -> float:
        return self.footprint * self.floors


@dataclass(frozen=True)
class Massing:
    """One candidate building: a list of blocks."""

    label: str
    blocks: tuple[Block, ...]

    @property
    def footprint(self) -> float:
        return sum(b.footprint for b in self.blocks)

    @property
    def gfa(self) -> float:
        return sum(b.gfa for b in self.blocks)

    @property
    def height(self) -> float:
        return max((b.height for b in self.blocks), default=0.0)

    @property
    def floors(self) -> int:
        return max((b.floors for b in self.blocks), default=0)


@dataclass(frozen=True)
class Check:
    rule: str
    value: float
    limit: float
    ok: bool
    unit: str


@dataclass(frozen=True)
class ComplianceReport:
    massing: Massing
    rules: ZoningRules
    coverage: float
    far: float
    checks: tuple[Check, ...]
    compliant: bool
    binding: str


@dataclass(frozen=True)
class Comparison:
    left: ComplianceReport
    right: ComplianceReport
    rows: tuple[tuple[str, str, str, str], ...] = field(default=())


@dataclass(frozen=True)
class CoordinateSystem:
    """The declared coordinate frame of a document.

    ``type`` is ``local_planar`` for v1. ``unit`` is ``metre``. ``srid`` is an
    optional projected CRS recorded for a later real transform; it never changes
    the planar arithmetic.
    """

    type: str
    unit: str
    srid: str | None = None
