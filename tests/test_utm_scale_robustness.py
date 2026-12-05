"""Regression oracles for the coordinate-scale geometry blockers.

Three reproduced release blockers, pinned across origin, northern and
southern UTM coordinates, rotations and scales:

1. An EPSG:32635 roundtrip (or a corner skewed by 2e-9 m) left the
   axis-aligned rectangle detector emitting the outer bounding box, so slab
   and tower blocks overhung the real envelope. The detector must return a
   conservative inscribed rectangle, cap footprints by it, and verify
   physical containment.
2. Cross products were compared against a bare 1e-9 (an area, not a
   length), so a rotated UTM self-touch pinch or foldback was missed while
   a valid contained shared boundary was falsely rejected.
3. The same unscaled tolerance read float noise on a rotated southern-UTM
   split edge as a reflex vertex and rejected the parcel as non-convex.
"""

import math

import pytest

from open_stoop import geometry
from open_stoop.compliance import check_massing
from open_stoop.envelope import compute_envelope
from open_stoop.errors import EnvelopeError, ParcelValidationError
from open_stoop.generators import generate_family
from open_stoop.model import Parcel, SetbackSpec, ZoningRules

RECT = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
RULES = ZoningRules(taks=0.40, kaks=2.00, hmaks=21.0, floor_height=3.5)
NORTH = (668000.0, 4542000.0)  # EPSG:32635 interior
SOUTH = (500000.0, 9380000.0)  # EPSG:32735 interior


def _rotate(ring, angle, about):
    c, s = math.cos(angle), math.sin(angle)
    ax, ay = about
    return [
        (ax + c * (x - ax) - s * (y - ay), ay + s * (x - ax) + c * (y - ay))
        for x, y in ring
    ]


def _place(ring, origin, angle=0.0):
    ox, oy = origin
    moved = [(x + ox, y + oy) for x, y in ring]
    if angle:
        moved = _rotate(moved, angle, (ox, oy))
    return moved


def _roundtrip_32635(ring):
    pyproj = pytest.importorskip("pyproj")
    fwd = pyproj.Transformer.from_crs("EPSG:32635", "EPSG:4326", always_xy=True)
    inv = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32635", always_xy=True)
    return [inv.transform(*fwd.transform(x, y)) for x, y in ring]


def _blocks_physically_contained(envelope, massings):
    for massing in massings:
        for block in massing.blocks:
            if not any(
                geometry.polygon_contains_polygon(ring, block.ring)
                for ring in envelope.rings
            ):
                return False
    return True


def test_roundtripped_utm_rectangle_inscribes_and_contains():
    roundtripped = _roundtrip_32635(_place(RECT, NORTH))
    parcel = Parcel.from_rings("p", [roundtripped])
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    assert envelope.area == pytest.approx(800.0, abs=1e-6)
    massings = generate_family(parcel, envelope, RULES)
    assert [m.label for m in massings] == ["maximum-envelope", "slab", "tower"]
    by_label = {m.label: m for m in massings}
    # The ordinary 600/500 reference survives the roundtrip.
    assert by_label["slab"].footprint == pytest.approx(600.0, abs=1e-6)
    assert by_label["tower"].footprint == pytest.approx(500.0, abs=1e-6)
    # Independent physical containment: no block vertex leaves the envelope.
    assert _blocks_physically_contained(envelope, massings)
    for label in ("slab", "tower"):
        report = check_massing(by_label[label], parcel, envelope, RULES)
        assert report.compliant is True


def test_skewed_corner_rectangle_never_overhangs():
    # One envelope corner skewed by 2e-9 m: the detector must inscribe, not
    # emit the outer bounds.
    skewed = [(0.0, 0.0), (30.0, 0.0), (30.0 + 2e-9, 50.0), (0.0, 50.0), (0.0, 0.0)]
    parcel = Parcel.from_rings("p", [skewed])
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    massings = generate_family(parcel, envelope, RULES)
    assert _blocks_physically_contained(envelope, massings)
    for massing in massings:
        for block in massing.blocks:
            assert all(
                geometry.point_in_polygon(p, envelope.rings[0]) >= 0
                for p in block.ring[:-1]
            )


def test_rotated_utm_pinch_is_rejected():
    # The boundary passes through (15, 0) twice: a self-touching pinch.
    pinch = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (15.0, 0.0), (0.0, 50.0), (0.0, 0.0)]
    assert geometry.ring_self_intersects(pinch)
    rotated = _place(pinch, NORTH, 0.4)
    assert geometry.ring_self_intersects(rotated)
    with pytest.raises(ParcelValidationError):
        Parcel.from_rings("pinch", [rotated])


def test_rotated_utm_foldback_spike_is_rejected():
    # The ring walks back along its own bottom edge: collinear foldback.
    fold = [(0.0, 0.0), (30.0, 0.0), (20.0, 0.0), (25.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    assert geometry.ring_self_intersects(fold)
    rotated = _place(fold, NORTH, 0.7)
    assert geometry.ring_self_intersects(rotated)
    with pytest.raises(ParcelValidationError):
        Parcel.from_rings("foldback", [rotated])


def test_rotated_utm_shared_edge_multipart_is_accepted():
    a = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (0.0, 50.0), (0.0, 0.0)]
    b = [(30.0, 0.0), (60.0, 0.0), (60.0, 50.0), (30.0, 50.0), (30.0, 0.0)]
    ra = _place(a, NORTH, 0.4)
    rb = _place(b, NORTH, 0.4)
    assert not geometry.rings_overlap(ra, rb)
    parcel = Parcel.from_rings("two", [ra, rb])
    assert parcel.area == pytest.approx(3000.0, abs=1e-6)


def test_rotated_utm_contained_shared_boundary_is_accepted():
    envelope_ring = [(5.0, 5.0), (25.0, 5.0), (25.0, 45.0), (5.0, 45.0), (5.0, 5.0)]
    block = [(5.0, 5.0), (25.0, 5.0), (25.0, 30.0), (5.0, 30.0), (5.0, 5.0)]
    re_ = _place(envelope_ring, NORTH, 0.4)
    rb = _place(block, NORTH, 0.4)
    assert geometry.polygon_contains_polygon(re_, rb)


def test_southern_utm_rotated_split_rectangle_is_convex_and_offsets():
    split = [
        (0.0, 0.0), (15.0, 0.0), (30.0, 0.0),
        (30.0, 25.0), (30.0, 50.0),
        (15.0, 50.0), (0.0, 50.0),
        (0.0, 25.0), (0.0, 0.0),
    ]
    for angle in (0.1, 0.4, 0.7, 1.2):
        ring = _place(split, SOUTH, angle)
        assert geometry.is_convex(ring)
        parcel = Parcel.from_rings("s", [ring])
        envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
        assert envelope.area == pytest.approx(800.0, abs=1e-4)


def test_genuine_small_bend_survives_ulp_tolerance():
    # A 1e-6 m inward dent is orders of magnitude above the coordinate ULP
    # even at southern-UTM northing; it must still read as non-convex.
    dent = [(0.0, 0.0), (30.0, 0.0), (30.0, 50.0), (15.0, 50.0 - 1e-6), (0.0, 50.0), (0.0, 0.0)]
    ring = _place(dent, SOUTH, 0.4)
    assert not geometry.is_convex(ring)
    parcel = Parcel.from_rings("dent", [ring])
    with pytest.raises(EnvelopeError):
        compute_envelope(parcel, SetbackSpec(uniform=5.0))


@pytest.mark.parametrize("origin", [(0.0, 0.0), NORTH, SOUTH])
@pytest.mark.parametrize("angle", [0.0, 0.4, 1.2])
def test_predicates_agree_across_origin_and_rotation(origin, angle):
    ring = _place(RECT, origin, angle)
    parcel = Parcel.from_rings("p", [ring])
    assert parcel.area == pytest.approx(1500.0, abs=1e-4)
    assert geometry.is_convex(ring)
    assert not geometry.ring_self_intersects(ring)
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    assert envelope.area == pytest.approx(800.0, abs=1e-4)
    for p in envelope.rings[0]:
        assert geometry.point_in_polygon(p, parcel.rings[0]) >= 0


def test_shallow_short_edge_pair_offsets_without_parallel_error():
    # Two adjacent 1e-4 m edges meeting at a shallow bend: the miter
    # denominator is ~1e-10, below a bare 1e-9, but the angle is real.
    ring = [
        (0.0, 0.0), (30.0, 0.0), (30.0, 49.9999), (29.99995, 49.99999),
        (29.9999, 50.0), (0.0, 50.0), (0.0, 0.0),
    ]
    parcel = Parcel.from_rings("chamfer", [ring])
    envelope = compute_envelope(parcel, SetbackSpec(uniform=5.0))
    assert envelope.area == pytest.approx(800.0, abs=1e-6)
    assert geometry.is_convex(envelope.rings[0])


def test_small_scale_parcel_at_utm_origin():
    # A 3 x 5 m parcel rotated into southern UTM: predicates must scale down
    # as well as up.
    small = [(x / 10.0, y / 10.0) for x, y in RECT]
    ring = _place(small, SOUTH, 0.7)
    parcel = Parcel.from_rings("kiosk", [ring])
    assert parcel.area == pytest.approx(15.0, abs=1e-6)
    envelope = compute_envelope(parcel, SetbackSpec(uniform=0.5))
    assert envelope.area == pytest.approx(8.0, abs=1e-6)


@pytest.mark.parametrize("origin", [NORTH, SOUTH])
@pytest.mark.parametrize("angle", [0.4, 0.7, 1.1])
def test_rotated_setbacks_must_leave_resolvable_width(origin, angle):
    parcel = Parcel.from_rings("rotated", [_place(RECT, origin, angle)])
    with pytest.raises(EnvelopeError, match="empty"):
        compute_envelope(parcel, SetbackSpec(uniform=15))
    envelope = compute_envelope(parcel, SetbackSpec(uniform=14.9995))
    assert envelope.area == pytest.approx(0.001 * 20.001, abs=1e-6)


def test_micrometre_setback_excess_cannot_invert_both_axes():
    parcel = Parcel.from_rings("lot", [_place(RECT, SOUTH)])
    with pytest.raises(EnvelopeError, match="empty"):
        compute_envelope(parcel, SetbackSpec(front=25.000001, rear=25.000001, side=15.000001))


@pytest.mark.parametrize("origin", [(0, 0), NORTH, SOUTH])
@pytest.mark.parametrize("overshoot", [1.5, 1000])
def test_setback_just_past_chamfer_elimination_clips_the_corner(origin, overshoot):
    chamfer = [(0, 0), (28, 0), (30, 2), (30, 50), (0, 50), (0, 0)]
    parcel = Parcel.from_rings("chamfer", [_place(chamfer, origin)])
    inset = 2 / (2 - math.sqrt(2)) + overshoot * geometry.coordinate_tolerance(*parcel.rings[0])
    envelope = compute_envelope(parcel, SetbackSpec(uniform=inset))
    assert len(envelope.rings[0]) == 5
    assert not geometry.ring_self_intersects(envelope.rings[0])
    assert envelope.area == pytest.approx((30 - 2*inset) * (50 - 2*inset), abs=1e-6)
