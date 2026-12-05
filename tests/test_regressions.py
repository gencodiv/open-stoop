"""Regression tests for the geometry and input-validation blockers.

Each case maps to a reviewer probe: fractional setbacks dropping slab/tower,
geographic or non-metre CRS accepted for metre inputs, collinear vertices
raising a traceback or a false rejection, floor counts losing legal storeys,
and disjoint exteriors exported as holes. Plus the clean-error contract for
malformed input and the per-member infeasibility handling.
"""

import json
from pathlib import Path

import pytest

from parcelmassing.compliance import check_massing
from parcelmassing.envelope import compute_envelope
from parcelmassing.errors import EnvelopeError, FormatError, InfeasibleError
from parcelmassing.generators import generate_family
from parcelmassing.io import load_scenario, to_geojson
from parcelmassing.model import Parcel, SetbackSpec, ZoningRules

RECT = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
RULES = ZoningRules(taks=0.40, kaks=2.00, hmaks=21.0, floor_height=3.5)


def _parcel(ring=None):
    return Parcel.from_rings("p", [ring or RECT])


def _family(parcel, setbacks, rules=RULES):
    envelope = compute_envelope(parcel, setbacks)
    return generate_family(parcel, envelope, rules), envelope


def test_fractional_setback_keeps_slab_and_tower():
    parcel = _parcel()
    massings, envelope = _family(parcel, SetbackSpec(uniform=4.9))
    labels = [m.label for m in massings]
    assert labels == ["maximum-envelope", "slab", "tower"]
    assert envelope.area == pytest.approx((30 - 9.8) * (50 - 9.8))


def test_fractional_origin_keeps_slab_and_tower():
    ring = [(0.1, 0.2), (30.1, 0.2), (30.1, 50.2), (0.1, 50.2), (0.1, 0.2)]
    parcel = _parcel(ring)
    massings, _ = _family(parcel, SetbackSpec(uniform=5.0))
    assert [m.label for m in massings] == ["maximum-envelope", "slab", "tower"]


def test_max_floors_snaps_exact_decimal_ratio():
    rules = ZoningRules(taks=0.4, kaks=2.0, hmaks=12.6, floor_height=4.2)
    assert rules.max_floors() == 3


def test_max_floors_still_rejects_over_limit():
    rules = ZoningRules(taks=0.4, kaks=2.0, hmaks=2.999, floor_height=1.0)
    assert rules.max_floors() == 2


def test_fractional_parcel_slab_gets_five_floors():
    ring = [(0.0, 0.0), (30.5, 0.0), (30.5, 50.3), (0.0, 50.3), (0.0, 0.0)]
    parcel = _parcel(ring)
    massings, _ = _family(parcel, SetbackSpec(uniform=5.0))
    slab = next(m for m in massings if m.label == "slab")
    assert slab.footprint == pytest.approx(613.66, abs=1e-6)
    assert slab.floors == 5
    assert slab.gfa == pytest.approx(2.0 * parcel.area, abs=1e-6)


def test_collinear_vertex_is_simplified_and_accepted():
    ring = [(0.0, 0.0), (15.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    parcel = _parcel(ring)
    assert parcel.area == 1500.0
    assert len(parcel.rings[0]) == 5  # 4 edges plus the closing vertex
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    assert envelope.area == 800.0


def test_collinear_start_vertex_offsets_like_the_plain_rectangle():
    ring = [(15.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0), (15.0, 0.0)]
    parcel = _parcel(ring)
    massings, envelope = _family(parcel, SetbackSpec(uniform=5.0))
    assert envelope.area == pytest.approx(800.0)
    assert [m.label for m in massings] == ["maximum-envelope", "slab", "tower"]


def test_clockwise_ring_is_normalized_and_accepted():
    cw = [(0.0, 0.0), (0.0, 50.0), (30.0, 50.0), (30.0, 0.0), (0.0, 0.0)]
    parcel = _parcel(cw)
    assert parcel.area == 1500.0


def test_empty_rings_rejected():
    with pytest.raises(Exception):
        Parcel.from_rings("empty", [])


def test_overlapping_exterior_rings_rejected():
    second = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    with pytest.raises(Exception):
        Parcel.from_rings("overlap", [RECT, second])


def test_disjoint_exterior_rings_accepted():
    second = [(100.0, 0.0), (130.0, 0.0), (130.0, 50.0), (100.0, 50.0), (100.0, 0.0)]
    parcel = Parcel.from_rings("two", [RECT, second])
    assert parcel.area == 3000.0


def test_infeasible_tower_does_not_suppress_family():
    parcel = _parcel()
    rules = ZoningRules(taks=0.4, kaks=0.005, hmaks=42.0, floor_height=3.5)
    massings, _ = _family(parcel, SetbackSpec(uniform=5.0), rules)
    labels = [m.label for m in massings]
    assert labels == ["maximum-envelope", "slab"]


def test_disjoint_exteriors_export_multipolygon():
    pytest.importorskip("pyproj")
    second = [(100.0, 0.0), (130.0, 0.0), (130.0, 50.0), (100.0, 50.0), (100.0, 0.0)]
    parcel = Parcel.from_rings("two", [RECT, second])
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    doc = to_geojson(parcel, envelope, [], "EPSG:32635")
    parcel_feature = next(f for f in doc["features"] if f["properties"]["layer"] == "parcel")
    assert parcel_feature["geometry"]["type"] == "MultiPolygon"
    assert len(parcel_feature["geometry"]["coordinates"]) == 2


@pytest.mark.parametrize(
    "crs",
    ["EPSG:4326", "OGC:CRS84", "EPSG:4979", "EPSG:5773", "EPSG:4326+5773", "nonsense"],
)
def test_geojson_rejects_non_projected_or_non_metre_crs(crs):
    pytest.importorskip("pyproj")
    parcel = _parcel()
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    with pytest.raises(FormatError):
        to_geojson(parcel, envelope, [], crs)


def test_geojson_rejects_non_metre_projected_crs():
    pytest.importorskip("pyproj")
    parcel = _parcel()
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    # EPSG:2263 is a projected CRS in US survey feet.
    with pytest.raises(FormatError):
        to_geojson(parcel, envelope, [], "EPSG:2263")


def _scenario_with_srid(tmp_path, srid):
    scenario = {
        "format": "parcelmassing-scenario",
        "version": 1,
        "coordinate_system": {"type": "local_planar", "unit": "metre", "srid": srid},
        "parcel": {"label": "p", "rings": [[[0, 0], [30, 0], [30, 50], [0, 50], [0, 0]]]},
        "setbacks": {"uniform": 5.0},
        "zoning": {"taks": 0.40, "kaks": 2.00, "hmaks": 21.0, "floor_height": 3.5},
    }
    path = tmp_path / "srid.json"
    path.write_text(json.dumps(scenario))
    return path


@pytest.mark.parametrize(
    "srid",
    ["EPSG:4326", "OGC:CRS84", "EPSG:4979", "EPSG:5773", "EPSG:4326+5773", "EPSG:2263", "nonsense"],
)
def test_load_rejects_a_declared_srid_that_is_not_projected_metres(srid, tmp_path):
    pytest.importorskip("pyproj")
    with pytest.raises(FormatError):
        load_scenario(_scenario_with_srid(tmp_path, srid))


def test_load_accepts_a_projected_metre_srid(tmp_path):
    pytest.importorskip("pyproj")
    _parcel_loaded, _setbacks, _zoning, cs = load_scenario(
        _scenario_with_srid(tmp_path, "EPSG:32635")
    )
    assert cs.srid == "EPSG:32635"
