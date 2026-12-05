"""Independent read-back of the exported documents.

The area, containment and storey arithmetic here is written from the published
formulas and shares no code with the engine. The documents come from the CLI,
which is the interface a user reads, so a reviewer can rerun this against an
export and check the numbers without trusting the implementation that produced
them.
"""

import json
from pathlib import Path

import pytest

from open_stoop.cli import main

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
TOLERANCE = 1e-6


def _area(ring):
    total = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _on_boundary(point, ring, eps=1e-9):
    px, py = point
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        cross = (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)
        if abs(cross) > eps:
            continue
        if (
            min(x1, x2) - eps <= px <= max(x1, x2) + eps
            and min(y1, y2) - eps <= py <= max(y1, y2) + eps
        ):
            return True
    return False


def _inside_or_on(point, ring, eps=1e-9):
    if _on_boundary(point, ring, eps):
        return True
    px, py = point
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > py) != (y2 > py):
            crossing = (x2 - x1) * (py - y1) / (y2 - y1) + x1
            if px < crossing:
                inside = not inside
    return inside


def _max_floors(hmaks, floor_height):
    """The most storeys that fit under the height ceiling, counted without dividing."""
    floors = 0
    while (floors + 1) * floor_height <= hmaks + TOLERANCE:
        floors += 1
    return floors


def _legal_floors(footprint, max_gfa, max_floors):
    """The most storeys a footprint can carry, counted without dividing.

    A generated block always has at least one floor, which is why the count
    starts at one.
    """
    floors = 1
    while floors + 1 <= max_floors and (floors + 1) * footprint <= max_gfa + TOLERANCE:
        floors += 1
    return floors


def _export(tmp_path, name="30x50.json"):
    out = tmp_path / "result.json"
    assert main(["family", str(FIXTURES / name), "--format", "json", "--out", str(out)]) == 0
    return json.loads(out.read_text())


def test_exported_geometry_matches_the_hand_checked_example(tmp_path):
    doc = _export(tmp_path)
    assert doc["coordinate_system"] == {"type": "local_planar", "unit": "metre"}

    parcel_ring = [tuple(p) for p in doc["parcel"]["rings"][0]]
    envelope_ring = [tuple(p) for p in doc["envelope"]["rings"][0]]
    assert _area(parcel_ring) == pytest.approx(1500.0)
    assert _area(parcel_ring) == pytest.approx(doc["parcel"]["area"])
    assert _area(envelope_ring) == pytest.approx(800.0)
    assert _area(envelope_ring) == pytest.approx(doc["envelope"]["area"])
    assert all(_inside_or_on(p, parcel_ring) for p in envelope_ring)

    zoning = doc["zoning"]
    parcel_area = _area(parcel_ring)
    max_gfa = zoning["kaks"] * parcel_area
    max_floors = _max_floors(zoning["hmaks"], zoning["floor_height"])

    by_label = {m["label"]: m for m in doc["massings"]}
    assert list(by_label) == ["maximum-envelope", "slab", "tower"]
    assert _area([tuple(p) for p in by_label["slab"]["blocks"][0]["ring"]]) == pytest.approx(600.0)
    assert by_label["slab"]["floors"] == 5
    assert _area([tuple(p) for p in by_label["tower"]["blocks"][0]["ring"]]) == pytest.approx(500.0)
    assert by_label["tower"]["floors"] == 6

    for massing in doc["massings"]:
        for block in massing["blocks"]:
            ring = [tuple(p) for p in block["ring"]]
            footprint = _area(ring)
            assert footprint == pytest.approx(block["footprint"], abs=TOLERANCE)
            assert block["floors"] == _legal_floors(footprint, max_gfa, max_floors)
            assert block["gfa"] == pytest.approx(footprint * block["floors"], abs=TOLERANCE)
            assert block["height"] == pytest.approx(block["floors"] * block["floor_height"], abs=TOLERANCE)
            assert block["height"] <= zoning["hmaks"] + TOLERANCE
            assert block["gfa"] <= max_gfa + TOLERANCE
            assert all(_inside_or_on(p, envelope_ring) for p in ring)
        if massing["label"] == "maximum-envelope":
            assert massing["compliant"] is False
        else:
            assert massing["footprint"] <= zoning["taks"] * parcel_area + TOLERANCE
            assert massing["compliant"] is True


def test_geojson_reads_back_to_the_planar_rings(tmp_path):
    pytest.importorskip("pyproj")
    from pyproj import Transformer

    doc = _export(tmp_path)
    geo = tmp_path / "geo.json"
    code = main(
        [
            "envelope",
            str(FIXTURES / "30x50.json"),
            "--geojson",
            "--crs",
            "EPSG:32635",
            "--out",
            str(geo),
        ]
    )
    assert code == 0

    back = Transformer.from_crs("EPSG:4326", "EPSG:32635", always_xy=True)
    features = json.loads(geo.read_text())["features"]
    for layer, key in (("parcel", "parcel"), ("envelope", "envelope")):
        feature = next(f for f in features if f["properties"]["layer"] == layer)
        assert feature["geometry"]["type"] == "Polygon"
        recovered = [back.transform(lon, lat) for lon, lat in feature["geometry"]["coordinates"][0]]
        for (rx, ry), (ex, ey) in zip(recovered, doc[key]["rings"][0]):
            assert rx == pytest.approx(ex, abs=1e-4)
            assert ry == pytest.approx(ey, abs=1e-4)


def test_two_exteriors_export_as_a_multipolygon_without_holes(tmp_path):
    pytest.importorskip("pyproj")

    scenario = {
        "format": "open-stoop-scenario",
        "version": 1,
        "coordinate_system": {"type": "local_planar", "unit": "metre"},
        "parcel": {
            "label": "two exteriors",
            "rings": [
                [[0, 0], [30, 0], [30, 50], [0, 50], [0, 0]],
                [[100, 0], [130, 0], [130, 50], [100, 50], [100, 0]],
            ],
        },
        "setbacks": {"uniform": 5.0},
        "zoning": {"taks": 0.40, "kaks": 2.00, "hmaks": 21.0, "floor_height": 3.5},
    }
    path = tmp_path / "two.json"
    path.write_text(json.dumps(scenario))
    geo = tmp_path / "two-geo.json"
    assert main(["envelope", str(path), "--geojson", "--crs", "EPSG:32635", "--out", str(geo)]) == 0

    features = json.loads(geo.read_text())["features"]
    parcel = next(f for f in features if f["properties"]["layer"] == "parcel")
    assert parcel["geometry"]["type"] == "MultiPolygon"
    assert len(parcel["geometry"]["coordinates"]) == 2
    for polygon in parcel["geometry"]["coordinates"]:
        assert len(polygon) == 1


RECT = [[0, 0], [30, 0], [30, 50], [0, 50], [0, 0]]


def _write_scenario(tmp_path, rings, setbacks, taks=0.40, kaks=2.00, hmaks=21.0, floor_height=3.5):
    doc = {
        "format": "open-stoop-scenario",
        "version": 1,
        "coordinate_system": {"type": "local_planar", "unit": "metre"},
        "parcel": {"label": "p", "rings": rings},
        "setbacks": setbacks,
        "zoning": {"taks": taks, "kaks": kaks, "hmaks": hmaks, "floor_height": floor_height},
    }
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(doc))
    return path


@pytest.mark.parametrize("distance", [26.0, 30.0, 40.0])
def test_doubly_inverting_setback_exits_two(tmp_path, capsys, distance):
    # The uniform setback exceeds half of both dimensions, so the half-plane
    # intersection of the offset edges is empty. The CLI must refuse rather
    # than report a phantom envelope.
    path = _write_scenario(tmp_path, [RECT], {"uniform": distance})
    assert main(["validate", str(path)]) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_front_edge_is_stable_across_orientation_and_collinear_start(tmp_path):
    # Three spellings of the same parcel with the same physical front edge:
    # plain counter-clockwise, clockwise, and starting on a collinear vertex
    # of the front edge. Their exported envelopes must coincide.
    setbacks = {"front": 5.0, "side": 3.0, "rear": 5.0}
    cw = [[0, 0], [0, 50], [30, 50], [30, 0], [0, 0]]
    ccw = [[0, 50], [0, 0], [30, 0], [30, 50], [0, 50]]
    collinear = [[15, 0], [30, 0], [30, 50], [0, 50], [0, 0], [15, 0]]
    envelopes = {}
    for name, ring in (("cw", cw), ("ccw", ccw), ("collinear", collinear), ("plain", RECT)):
        path = _write_scenario(tmp_path, [ring], setbacks)
        out = tmp_path / f"{name}.json"
        assert main(["envelope", str(path), "--out", str(out)]) == 0
        envelopes[name] = json.loads(out.read_text())["envelope"]["rings"][0]
    assert _area(envelopes["cw"]) == pytest.approx(880.0)
    assert _area(envelopes["ccw"]) == pytest.approx(880.0)
    assert _area(envelopes["collinear"]) == pytest.approx(960.0)
    assert _area(envelopes["plain"]) == pytest.approx(960.0)
    assert sorted(map(tuple, envelopes["cw"][:-1])) == sorted(map(tuple, envelopes["ccw"][:-1]))
    assert sorted(map(tuple, envelopes["collinear"][:-1])) == sorted(map(tuple, envelopes["plain"][:-1]))


def test_multipart_family_allocates_gfa_and_respects_height(tmp_path):
    rings = [RECT, [[100, 0], [130, 0], [130, 50], [100, 50], [100, 0]]]
    path = _write_scenario(tmp_path, rings, {"uniform": 5.0})
    out = tmp_path / "result.json"
    assert main(["family", str(path), "--format", "json", "--out", str(out)]) == 0
    doc = json.loads(out.read_text())

    parcel_area = sum(_area([tuple(p) for p in r]) for r in doc["parcel"]["rings"])
    max_gfa = doc["zoning"]["kaks"] * parcel_area
    assert doc["massings"][0]["label"] == "maximum-envelope"
    reference = doc["massings"][0]
    total_gfa = sum(b["gfa"] for b in reference["blocks"])
    assert total_gfa <= max_gfa + TOLERANCE
    for block in reference["blocks"]:
        assert block["height"] <= doc["zoning"]["hmaks"] + TOLERANCE
        assert block["gfa"] == pytest.approx(_area([tuple(p) for p in block["ring"]]) * block["floors"])


def test_low_coverage_family_is_feasible_when_recomputed(tmp_path):
    path = _write_scenario(tmp_path, [RECT], {"uniform": 5.0}, taks=0.10, kaks=2.00, hmaks=7.0)
    out = tmp_path / "result.json"
    assert main(["family", str(path), "--format", "json", "--out", str(out)]) == 0
    doc = json.loads(out.read_text())

    parcel_area = _area([tuple(p) for p in doc["parcel"]["rings"][0]])
    max_footprint = doc["zoning"]["taks"] * parcel_area
    max_gfa = doc["zoning"]["kaks"] * parcel_area
    max_floors = _max_floors(doc["zoning"]["hmaks"], doc["zoning"]["floor_height"])
    by_label = {m["label"]: m for m in doc["massings"]}
    assert {"slab", "tower"} <= set(by_label)
    for label in ("slab", "tower"):
        massing = by_label[label]
        assert massing["compliant"] is True
        for block in massing["blocks"]:
            footprint = _area([tuple(p) for p in block["ring"]])
            assert footprint <= max_footprint + TOLERANCE
            assert block["gfa"] <= max_gfa + TOLERANCE
            assert block["floors"] == _legal_floors(footprint, max_gfa, max_floors)
            assert block["height"] <= doc["zoning"]["hmaks"] + TOLERANCE


@pytest.mark.parametrize("kaks, expected_footprint", [(0.0072, 0.9), (0.2392, 29.9)])
def test_continuous_tower_footprint_survives_export(tmp_path, kaks, expected_footprint):
    path = _write_scenario(tmp_path, [RECT], {"uniform": 5.0}, kaks=kaks, hmaks=42.0)
    out = tmp_path / "result.json"
    assert main(["family", str(path), "--format", "json", "--out", str(out)]) == 0
    doc = json.loads(out.read_text())
    tower = next(m for m in doc["massings"] if m["label"] == "tower")
    footprint = _area([tuple(p) for p in tower["blocks"][0]["ring"]])
    assert footprint == pytest.approx(expected_footprint)
    assert tower["compliant"] is True


def test_utm_origin_envelope_area_recomputed(tmp_path):
    ox, oy = 668000.0, 4542000.0
    ring = [[x + ox, y + oy] for x, y in RECT]
    path = _write_scenario(tmp_path, [ring], {"uniform": 4.9})
    out = tmp_path / "envelope.json"
    assert main(["envelope", str(path), "--out", str(out)]) == 0
    doc = json.loads(out.read_text())
    # Translation-stable independent shoelace: shift back to the origin first.
    shifted = [(x - ox, y - oy) for x, y in doc["envelope"]["rings"][0]]
    expected = (30 - 9.8) * (50 - 9.8)
    assert _area(shifted) == pytest.approx(expected, abs=1e-6)
    assert doc["envelope"]["area"] == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize("crs", ["EPSG:32635+5773", "EPSG:7405"])
def test_compound_projected_vertical_crs_is_rejected(tmp_path, capsys, crs):
    pytest.importorskip("pyproj")
    path = _write_scenario(tmp_path, [RECT], {"uniform": 5.0})
    out = tmp_path / "geo.json"
    code = main(["envelope", str(path), "--geojson", "--crs", crs, "--out", str(out)])
    assert code == 2
    assert "Traceback" not in capsys.readouterr().err
    assert not out.exists()


def test_out_of_domain_transform_exits_two_without_writing(tmp_path, capsys):
    pytest.importorskip("pyproj")
    ring = [[1e9, 1e9], [1e9 + 30, 1e9], [1e9 + 30, 1e9 + 50], [1e9, 1e9 + 50], [1e9, 1e9]]
    path = _write_scenario(tmp_path, [ring], {"uniform": 5.0})
    out = tmp_path / "geo.json"
    code = main(["envelope", str(path), "--geojson", "--crs", "EPSG:32635", "--out", str(out)])
    assert code == 2
    assert "Traceback" not in capsys.readouterr().err
    assert not out.exists()
