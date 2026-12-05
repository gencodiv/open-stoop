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

from parcelmassing.cli import main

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
        "format": "parcelmassing-scenario",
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
