import pytest

from open_stoop.envelope import compute_envelope
from open_stoop.errors import EnvelopeError
from open_stoop.model import Parcel, SetbackSpec, ZoningRules

RECT = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]


def _parcel():
    return Parcel.from_rings("p", [RECT])


def test_envelope_uniform_five():
    envelope = compute_envelope(_parcel(), SetbackSpec(uniform=5.0))
    assert envelope.area == 800.0
    assert envelope.rings[0] == [(5.0, 5.0), (25.0, 5.0), (25.0, 45.0), (5.0, 45.0), (5.0, 5.0)]


def test_envelope_per_role():
    envelope = compute_envelope(_parcel(), SetbackSpec(front=5.0, side=3.0, rear=5.0))
    assert envelope.area == (30 - 6) * (50 - 10)


def test_envelope_too_large_setback_raises():
    with pytest.raises(EnvelopeError):
        compute_envelope(_parcel(), SetbackSpec(uniform=20.0))


def test_envelope_non_convex_raises():
    concave = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (5.0, 5.0), (0.0, 10.0), (0.0, 0.0)]
    parcel = Parcel.from_rings("concave", [concave])
    with pytest.raises(EnvelopeError):
        compute_envelope(parcel, SetbackSpec(uniform=1.0))


def test_clockwise_subdivided_front_receives_setback():
    ring = [(30, 0), (15, 0), (0, 0), (0, 50), (30, 50), (30, 0)]
    envelope = compute_envelope(Parcel.from_rings("p", [ring]), SetbackSpec(front=10, side=0, rear=0))
    assert envelope.area == 1200
    assert min(y for _, y in envelope.rings[0]) == 10


def test_setback_collapsing_parcel_to_line_is_empty():
    with pytest.raises(EnvelopeError, match="empty"):
        compute_envelope(_parcel(), SetbackSpec(uniform=15))


def test_split_front_at_projected_coordinates_keeps_physical_side():
    ring = [
        (668002.7511884461, 4542005.009072908),
        (668001.6552135001, 4542003.013637656),
        (668000.0, 4542000.0),
        (667973.1603359701, 4542014.7414451605),
        (667977.6448505571, 4542022.906374958),
        (668004.484514587, 4542008.164929798),
    ]
    parcel = Parcel.from_rings("split front", [ring + [ring[0]]])
    assert set(parcel.rings[0][:2]) == {ring[2], ring[5]}
    with pytest.raises(EnvelopeError, match="empty"):
        compute_envelope(parcel, SetbackSpec(front=0.82, side=10.65, rear=0.23))


def test_side_and_secondary_front_follow_each_input_ring_direction():
    ccw = RECT
    cw = [(30, 0), (15, 0), (0, 0), (0, 50), (30, 50), (30, 0)]
    setbacks = SetbackSpec(front=1, side=2, rear=3, secondary_front=6)
    for ring, bounds in [(ccw, (6, 28)), (cw, (2, 24))]:
        parcel = Parcel.from_rings("lot", [ring])
        for shape in [parcel, Parcel.from_rings("copy", [parcel.ring_in_input_order(0)])]:
            envelope = compute_envelope(shape, setbacks)
            xs = [x for x, _ in envelope.rings[0]]
            assert (min(xs), max(xs)) == bounds
