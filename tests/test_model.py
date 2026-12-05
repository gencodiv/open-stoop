import pytest

from parcelmassing.errors import EnvelopeError, ParcelValidationError
from parcelmassing.model import Parcel, SetbackSpec, ZoningRules


def test_parcel_rejects_unclosed():
    with pytest.raises(ParcelValidationError):
        Parcel.from_rings("p", [[(0, 0), (1, 0), (1, 1), (0, 1)]])


def test_parcel_rejects_bowtie():
    with pytest.raises(ParcelValidationError):
        Parcel.from_rings("p", [[(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)]])


def test_parcel_rejects_collinear_degenerate():
    with pytest.raises(ParcelValidationError):
        Parcel.from_rings("p", [[(0, 0), (10, 0), (20, 0), (0, 0)]])


def test_parcel_area_sums_rings():
    ring = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    second = [(100.0, 0.0), (130.0, 0.0), (130.0, 50.0), (100.0, 50.0), (100.0, 0.0)]
    parcel = Parcel.from_rings("two", [ring, second])
    assert parcel.area == 3000.0


def test_setback_requires_a_value():
    with pytest.raises(ValueError):
        SetbackSpec()


def test_setback_uniform_edges():
    spec = SetbackSpec(uniform=5.0)
    ring = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    assert spec.edge_distances(ring) == [5.0, 5.0, 5.0, 5.0]


def test_setback_per_role_requires_quadrilateral():
    spec = SetbackSpec(front=5.0, side=3.0, rear=5.0)
    triangle = [(0.0, 0.0), (10.0, 0.0), (0.0, 10.0), (0.0, 0.0)]
    with pytest.raises(EnvelopeError):
        spec.edge_distances(triangle)


def test_setback_per_role_mapping():
    spec = SetbackSpec(front=5.0, side=3.0, rear=5.0)
    ring = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    assert spec.edge_distances(ring) == [5.0, 3.0, 5.0, 3.0]


def test_zoning_max_floors():
    rules = ZoningRules(taks=0.4, kaks=2.0, hmaks=21.0, floor_height=3.5)
    assert rules.max_floors() == 6


def test_zoning_rejects_bad_values():
    with pytest.raises(ValueError):
        ZoningRules(taks=1.5, kaks=2.0, hmaks=21.0, floor_height=3.5)
    with pytest.raises(ValueError):
        ZoningRules(taks=0.4, kaks=0.0, hmaks=21.0, floor_height=3.5)
