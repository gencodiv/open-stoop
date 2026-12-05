"""Export, read-back, and coordinate-format tests."""

import json
from pathlib import Path

import pytest

from parcelmassing import geometry
from parcelmassing.compliance import check_massing
from parcelmassing.envelope import compute_envelope
from parcelmassing.errors import FormatError
from parcelmassing.generators import generate_family
from parcelmassing.io import (
    build_envelope_document,
    build_result_document,
    dump_json,
    load_scenario,
    to_csv,
    to_geojson,
    to_text_report,
)
from parcelmassing.model import CoordinateSystem

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _result(name):
    parcel, setbacks, zoning, cs = load_scenario(FIXTURES / name)
    envelope = compute_envelope(parcel, setbacks)
    massings = generate_family(parcel, envelope, zoning)
    reports = [check_massing(m, parcel, envelope, zoning) for m in massings]
    return parcel, setbacks, zoning, cs, envelope, reports


def test_result_declares_planar_frame():
    parcel, setbacks, zoning, cs, envelope, reports = _result("30x50.json")
    doc = build_result_document(parcel, setbacks, zoning, envelope, reports, cs)
    assert doc["format"] == "parcelmassing-result"
    assert doc["coordinate_system"] == {"type": "local_planar", "unit": "metre"}


def test_srid_is_recorded_when_present():
    parcel, setbacks, zoning, cs, envelope, _ = _result("30x50.json")
    cs = CoordinateSystem(type="local_planar", unit="metre", srid="EPSG:32635")
    doc = build_envelope_document(parcel, setbacks, zoning, envelope, cs)
    assert doc["coordinate_system"]["srid"] == "EPSG:32635"


def test_read_back_recomputes_geometry(tmp_path):
    parcel, setbacks, zoning, cs, envelope, reports = _result("30x50.json")
    doc = build_result_document(parcel, setbacks, zoning, envelope, reports, cs)
    out = tmp_path / "result.json"
    dump_json(doc, out)

    reread = json.loads(out.read_text())
    assert reread["format"] == "parcelmassing-result"
    env_area = sum(
        geometry.shoelace_area([(x, y) for x, y in ring])
        for ring in reread["envelope"]["rings"]
    )
    assert env_area == pytest.approx(800.0)

    slab = next(m for m in reread["massings"] if m["label"] == "slab")
    block_ring = [(x, y) for x, y in slab["blocks"][0]["ring"]]
    assert geometry.shoelace_area(block_ring) == pytest.approx(600.0)
    assert slab["gfa"] == pytest.approx(3000.0)
    assert slab["floors"] == 5

    tower = next(m for m in reread["massings"] if m["label"] == "tower")
    tower_ring = [(x, y) for x, y in tower["blocks"][0]["ring"]]
    assert geometry.shoelace_area(tower_ring) == pytest.approx(500.0)
    assert tower["gfa"] == pytest.approx(3000.0)
    assert tower["floors"] == 6


def test_csv_has_one_row_per_massing():
    parcel, setbacks, zoning, cs, envelope, reports = _result("30x50.json")
    csv = to_csv(reports)
    assert csv.splitlines()[0].startswith("label,footprint,")
    labels = [line.split(",")[0] for line in csv.splitlines()[1:]]
    assert labels == ["maximum-envelope", "slab", "tower"]


def test_text_report_shows_formulas():
    parcel, setbacks, zoning, cs, envelope, reports = _result("30x50.json")
    text = to_text_report(parcel, setbacks, zoning, envelope, reports)
    assert "Max GFA = 2.0 * 1500.00 = 3000.00" in text
    assert "coverage = 600.00 / 1500.00 = 0.4000" in text


def test_geojson_refused_without_crs():
    parcel, setbacks, zoning, cs, envelope, reports = _result("30x50.json")
    massings = [r.massing for r in reports]
    with pytest.raises(FormatError):
        to_geojson(parcel, envelope, massings, "")


def test_geojson_transform_round_trips():
    pytest.importorskip("pyproj")
    from pyproj import Transformer

    parcel, setbacks, zoning, cs, envelope, reports = _result("30x50.json")
    massings = [r.massing for r in reports]
    doc = to_geojson(parcel, envelope, massings, "EPSG:32635")
    assert doc["type"] == "FeatureCollection"

    env_feature = next(f for f in doc["features"] if f["properties"]["layer"] == "envelope")
    lonlat_ring = env_feature["geometry"]["coordinates"][0]
    back = Transformer.from_crs("EPSG:4326", "EPSG:32635", always_xy=True)
    recovered = [tuple(back.transform(lon, lat)) for lon, lat in lonlat_ring]
    for (rx, ry), (ex, ey) in zip(recovered, envelope.rings[0]):
        assert rx == pytest.approx(ex, abs=1e-4)
        assert ry == pytest.approx(ey, abs=1e-4)
