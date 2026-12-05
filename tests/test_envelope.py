import pytest

from parcelmassing.envelope import compute_envelope
from parcelmassing.errors import EnvelopeError
from parcelmassing.model import Parcel, SetbackSpec, ZoningRules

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
