"""Regression tests for the geometry and input-validation blockers.

Each case maps to a reviewer probe: fractional setbacks dropping slab/tower,
geographic or non-metre CRS accepted for metre inputs, collinear vertices
raising a traceback or a false rejection, floor counts losing legal storeys,
and disjoint exteriors exported as holes. Plus the clean-error contract for
malformed input and the per-member infeasibility handling.
"""

import json

import pytest

from open_stoop.compliance import check_massing
from open_stoop.envelope import compute_envelope
from open_stoop.errors import EnvelopeError, FormatError, InfeasibleError, ParcelValidationError
from open_stoop.generators import generate_family
from open_stoop.io import load_scenario, to_geojson
from open_stoop.model import Parcel, SetbackSpec, ZoningRules

RECT = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
SECOND = [(100.0, 0.0), (130.0, 0.0), (130.0, 50.0), (100.0, 50.0), (100.0, 0.0)]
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


def test_infeasible_members_do_not_suppress_the_family():
    # hmaks below one floor makes the slab and the tower infeasible; the
    # reference box must still report.
    parcel = _parcel()
    rules = ZoningRules(taks=0.4, kaks=2.0, hmaks=2.0, floor_height=3.5)
    massings, _ = _family(parcel, SetbackSpec(uniform=5.0), rules)
    labels = [m.label for m in massings]
    assert labels == ["maximum-envelope"]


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
        "format": "open-stoop-scenario",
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


@pytest.mark.parametrize("distance", [26.0, 30.0, 40.0])
def test_doubly_inverting_setback_is_empty(distance):
    # A uniform setback past half of both parcel dimensions inverts the mitered
    # offset twice; the half-plane intersection is empty and the engine must
    # say so instead of returning a phantom envelope.
    with pytest.raises(EnvelopeError):
        compute_envelope(_parcel(), SetbackSpec(uniform=distance))


def test_front_edge_survives_clockwise_normalization():
    # Edge 0 of the input is the front. The clockwise and counter-clockwise
    # spellings of one parcel start on the same physical front edge, so their
    # envelopes under per-role setbacks must coincide.
    cw = [(0.0, 0.0), (0.0, 50.0), (30.0, 50.0), (30.0, 0.0), (0.0, 0.0)]
    ccw = [(0.0, 50.0), (0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0)]
    setbacks = SetbackSpec(front=5.0, side=3.0, rear=5.0)
    env_cw = compute_envelope(Parcel.from_rings("cw", [cw]), setbacks)
    env_ccw = compute_envelope(Parcel.from_rings("ccw", [ccw]), setbacks)
    expected = {(5.0, 3.0), (25.0, 3.0), (25.0, 47.0), (5.0, 47.0)}
    assert set(env_cw.rings[0][:-1]) == expected
    assert set(env_ccw.rings[0][:-1]) == expected
    assert env_cw.area == pytest.approx(880.0)


def test_front_edge_survives_cyclic_collinear_removal():
    # The ring starts on a collinear vertex of the front edge. Dropping that
    # vertex must not rotate the edge roles.
    ring = [(15.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0), (15.0, 0.0)]
    setbacks = SetbackSpec(front=5.0, side=3.0, rear=5.0)
    env = compute_envelope(Parcel.from_rings("p", [ring]), setbacks)
    plain = compute_envelope(_parcel(), setbacks)
    assert set(env.rings[0][:-1]) == set(plain.rings[0][:-1])
    assert env.area == pytest.approx(960.0)


def test_multipart_gfa_is_allocated_and_height_enforced():
    parcel = Parcel.from_rings("two", [RECT, SECOND])
    massings, envelope = _family(parcel, SetbackSpec(uniform=5.0))
    reference = massings[0]
    assert reference.label == "maximum-envelope"
    assert len(reference.blocks) == 2
    for block in reference.blocks:
        assert block.floors == 3
        assert block.height <= RULES.hmaks
    assert reference.gfa == pytest.approx(4800.0)
    assert reference.gfa <= RULES.kaks * parcel.area + 1e-6


def test_slab_uses_coverage_far_and_height_together():
    # TAKS 0.10 caps the footprint at 150 m²; Hmaks 7 caps the storeys at 2.
    # The slab used to stack 20 floors to 70 m.
    rules = ZoningRules(taks=0.10, kaks=2.00, hmaks=7.0, floor_height=3.5)
    massings, envelope = _family(_parcel(), SetbackSpec(uniform=5.0), rules)
    slab = next(m for m in massings if m.label == "slab")
    assert slab.footprint == pytest.approx(150.0)
    assert slab.floors == 2
    assert slab.height <= rules.hmaks
    assert slab.gfa <= rules.kaks * 1500.0 + 1e-6
    report = check_massing(slab, _parcel(), envelope, rules)
    assert report.compliant is True


def test_tower_uses_coverage_far_and_height_together():
    # TAKS 0.10 caps the tower footprint at 150 m²; it used to take 500 m².
    rules = ZoningRules(taks=0.10, kaks=2.00, hmaks=21.0, floor_height=3.5)
    massings, envelope = _family(_parcel(), SetbackSpec(uniform=5.0), rules)
    tower = next(m for m in massings if m.label == "tower")
    assert tower.footprint == pytest.approx(150.0)
    assert tower.floors == 6
    assert tower.gfa == pytest.approx(900.0)
    report = check_massing(tower, _parcel(), envelope, rules)
    assert report.compliant is True


def test_tiny_far_still_generates_feasible_slab_and_tower():
    # KAKS 0.005 leaves 7.5 m² of GFA. Both typologies shrink to fit instead
    # of overshooting FAR or vanishing.
    rules = ZoningRules(taks=0.40, kaks=0.005, hmaks=42.0, floor_height=3.5)
    massings, envelope = _family(_parcel(), SetbackSpec(uniform=5.0), rules)
    by_label = {m.label: m for m in massings}
    assert set(by_label) == {"maximum-envelope", "slab", "tower"}
    assert by_label["slab"].footprint == pytest.approx(7.5)
    assert by_label["slab"].floors == 1
    assert by_label["tower"].footprint == pytest.approx(0.625)
    assert by_label["tower"].floors == 12
    parcel = _parcel()
    for label in ("slab", "tower"):
        report = check_massing(by_label[label], parcel, envelope, rules)
        assert report.compliant is True


@pytest.mark.parametrize(
    "kaks, expected_footprint",
    [(0.0072, 0.9), (0.2392, 29.9)],
)
def test_tower_footprint_is_continuous(kaks, expected_footprint):
    # The tower footprint is kaks * area / max_floors. Flooring it to an
    # integer dropped sub-metre candidates entirely and shaved fractional
    # ones down to the previous square metre.
    rules = ZoningRules(taks=0.40, kaks=kaks, hmaks=42.0, floor_height=3.5)
    massings, _ = _family(_parcel(), SetbackSpec(uniform=5.0), rules)
    tower = next(m for m in massings if m.label == "tower")
    assert tower.footprint == pytest.approx(expected_footprint)


def test_shoelace_is_translation_stable_at_a_utm_origin():
    ox, oy = 668000.0, 4542000.0
    ring = [(x + ox, y + oy) for x, y in RECT]
    parcel = Parcel.from_rings("utm", [ring])
    assert parcel.area == pytest.approx(1500.0, abs=1e-6)
    envelope = compute_envelope(parcel, SetbackSpec(uniform=4.9))
    assert envelope.area == pytest.approx((30 - 9.8) * (50 - 9.8), abs=1e-6)


def test_constructors_reject_non_finite_values():
    with pytest.raises(ParcelValidationError):
        Parcel.from_rings("inf", [[(0.0, 0.0), (30.0, 0.0), (30.0, float("inf")), (0.0, 50.0), (0.0, 0.0)]])
    with pytest.raises(ParcelValidationError):
        Parcel.from_rings("nan", [[(0.0, 0.0), (float("nan"), 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]])
    with pytest.raises(ValueError):
        SetbackSpec(uniform=float("nan"))
    with pytest.raises(ValueError):
        SetbackSpec(front=float("inf"), side=3.0)
    with pytest.raises(ValueError):
        ZoningRules(taks=0.4, kaks=float("nan"), hmaks=21.0, floor_height=3.5)
    with pytest.raises(ValueError):
        ZoningRules(taks=0.4, kaks=2.0, hmaks=float("inf"), floor_height=3.5)
