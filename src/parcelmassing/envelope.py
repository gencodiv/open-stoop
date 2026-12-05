"""Buildable envelope: the parcel inset inward by its setbacks."""

from __future__ import annotations

from . import geometry
from .errors import EnvelopeError
from .model import BuildableEnvelope, Parcel, SetbackSpec


def compute_envelope(parcel: Parcel, setbacks: SetbackSpec) -> BuildableEnvelope:
    """Compute the buildable envelope for every exterior ring.

    v1 offsets convex rings only. A setback larger than half a dimension
    empties the envelope, and a setback that would split a shape raises an
    error rather than returning a guess. The caller normalizes coordinates
    first; the engine does no reprojection.
    """
    offset_rings: list[list[tuple[float, float]]] = []
    for ring in parcel.rings:
        if not geometry.is_convex(ring):
            raise EnvelopeError(
                "non-convex parcels are not supported for setback offset in v1; "
                "split the parcel into convex pieces and run each piece"
            )
        distances = setbacks.edge_distances(ring)
        try:
            offset = geometry.offset_ring_inward(ring, distances)
        except ValueError as exc:
            raise EnvelopeError(f"could not offset parcel: {exc}") from exc
        if geometry.signed_area(offset) <= geometry.EPS:
            raise EnvelopeError(
                "setback envelope is empty: a setback is larger than half the parcel"
            )
        # An inward offset must shrink a convex ring. When the setback exceeds
        # half the parcel in every direction the offset inverts yet keeps a
        # positive signed area; reject that grown, inverted envelope too.
        if geometry.shoelace_area(offset) > geometry.shoelace_area(ring):
            raise EnvelopeError(
                "setback envelope is empty: a setback is larger than half the parcel"
            )
        if geometry.ring_self_intersects(offset):
            raise EnvelopeError(
                "setback envelope splits into pieces; split the parcel first"
            )
        offset_rings.append(offset)

    area = sum(geometry.shoelace_area(r) for r in offset_rings)
    return BuildableEnvelope(rings=tuple(offset_rings), area=area)
