"""Buildable envelope: the parcel inset inward by its setbacks."""

from __future__ import annotations

from . import geometry
from .errors import EnvelopeError
from .model import BuildableEnvelope, Parcel, SetbackSpec


def compute_envelope(parcel: Parcel, setbacks: SetbackSpec) -> BuildableEnvelope:
    """Compute the buildable envelope for every exterior ring.

    v1 offsets convex rings only. The offset is the exact intersection of the
    per-edge offset half-planes, so an edge eliminated by a large setback is
    handled correctly and an empty intersection raises an error rather than
    returning a phantom envelope. The caller normalizes coordinates first;
    the engine does no reprojection.
    """
    offset_rings: list[list[tuple[float, float]]] = []
    for index, ring in enumerate(parcel.rings):
        if not geometry.is_convex(ring):
            raise EnvelopeError(
                "non-convex parcels are not supported for setback offset in v1; "
                "split the parcel into convex pieces and run each piece"
            )
        distances = setbacks.edge_distances(ring)
        if index in parcel.clockwise_inputs:
            distances = [distances[0], *reversed(distances[1:])]
        try:
            offset = geometry.offset_ring_inward(ring, distances)
        except geometry.EmptyOffsetError as exc:
            raise EnvelopeError(
                "setback envelope is empty: the setbacks leave no buildable area"
            ) from exc
        except ValueError as exc:
            raise EnvelopeError(f"could not offset parcel: {exc}") from exc
        offset_rings.append(offset)

    area = sum(geometry.shoelace_area(r) for r in offset_rings)
    return BuildableEnvelope(rings=tuple(offset_rings), area=area)
