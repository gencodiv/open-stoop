"""Acceptance test for the synthetic 30 x 50 m fixture.

Every number is reproducible by hand and documented in README. The slab massing
must deliver 600 m² over 5 floors and the tower 500 m² over 6 floors, both at
3000 m² GFA, on the 1500 m² parcel with 5 m setbacks and TAKS 0.40 / KAKS 2.00 /
Hmaks 21 m.
"""

from pathlib import Path

import pytest

from parcelmassing.compliance import check_massing
from parcelmassing.envelope import compute_envelope
from parcelmassing.generators import generate_family
from parcelmassing.io import load_scenario

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _run(name):
    parcel, setbacks, zoning, cs = load_scenario(FIXTURES / name)
    envelope = compute_envelope(parcel, setbacks)
    massings = generate_family(parcel, envelope, zoning)
    reports = {m.label: check_massing(m, parcel, envelope, zoning) for m in massings}
    return parcel, envelope, reports


def test_parcel_area():
    parcel, _, _ = _run("30x50.json")
    assert parcel.area == 1500.0


def test_envelope_is_inset_rectangle():
    parcel, envelope, _ = _run("30x50.json")
    assert envelope.area == 800.0
    assert envelope.rings[0] == [(5.0, 5.0), (25.0, 5.0), (25.0, 45.0), (5.0, 45.0), (5.0, 5.0)]


def test_slab_is_600_metres_over_5_floors():
    _, _, reports = _run("30x50.json")
    slab = reports["slab"]
    assert slab.massing.footprint == pytest.approx(600.0)
    assert slab.massing.floors == 5
    assert slab.massing.height == pytest.approx(17.5)
    assert slab.massing.gfa == pytest.approx(3000.0)
    assert slab.coverage == pytest.approx(0.4, abs=1e-6)
    assert slab.far == pytest.approx(2.0, abs=1e-6)
    assert slab.compliant is True
    assert slab.binding == "coverage+far"


def test_tower_is_500_metres_over_6_floors():
    _, _, reports = _run("30x50.json")
    tower = reports["tower"]
    assert tower.massing.footprint == pytest.approx(500.0)
    assert tower.massing.floors == 6
    assert tower.massing.height == pytest.approx(21.0)
    assert tower.massing.gfa == pytest.approx(3000.0)
    assert tower.coverage == pytest.approx(500.0 / 1500.0, abs=1e-6)
    assert tower.far == pytest.approx(2.0, abs=1e-6)
    assert tower.compliant is True
    assert tower.binding == "far+height"


def test_maximum_envelope_is_reported_non_compliant():
    _, _, reports = _run("30x50.json")
    reference = reports["maximum-envelope"]
    assert reference.massing.footprint == pytest.approx(800.0)
    assert reference.compliant is False
    assert reference.binding == "coverage"
