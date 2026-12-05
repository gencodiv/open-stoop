"""CLI behavior tests, driven through ``main`` with captured output."""

import json
from pathlib import Path

import pytest

from parcelmassing.cli import main

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _scenario(name):
    return str(FIXTURES / name)


def test_version():
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0


def test_validate_fixture(capsys):
    code = main(["validate", _scenario("30x50.json")])
    out = capsys.readouterr().out
    assert code == 0
    assert "area 1500.00" in out
    assert "envelope: area 800.00" in out


def test_validate_bowtie_exits_nonzero(capsys):
    code = main(["validate", _scenario("bowtie.json")])
    err = capsys.readouterr().err
    assert code == 2
    assert "self-intersects" in err


def test_validate_unclosed_exits_nonzero(capsys):
    code = main(["validate", _scenario("unclosed.json")])
    err = capsys.readouterr().err
    assert code == 2
    assert "unclosed" in err


def test_validate_too_large_setback_exits_nonzero(capsys):
    code = main(["validate", _scenario("30x50-too-large-setback.json")])
    err = capsys.readouterr().err
    assert code == 2
    assert "error:" in err


def test_family_text_reports_slab_and_tower(capsys):
    code = main(["family", _scenario("30x50.json")])
    out = capsys.readouterr().out
    assert code == 0
    assert "massing slab" in out
    assert "massing tower" in out
    assert "gfa = 3000.00 m²" in out


def test_family_json_declares_planar_frame(capsys):
    code = main(["family", _scenario("30x50.json"), "--format", "json"])
    out = capsys.readouterr().out
    assert code == 0
    doc = json.loads(out)
    assert doc["coordinate_system"] == {"type": "local_planar", "unit": "metre"}
    assert doc["format"] == "parcelmassing-result"


def test_compare_slab_vs_tower(capsys):
    code = main(["compare", _scenario("30x50.json"), "--left", "slab", "--right", "tower"])
    out = capsys.readouterr().out
    assert code == 0
    assert "600.00" in out
    assert "500.00" in out


def test_envelope_geojson_without_crs_exits_nonzero(capsys):
    code = main(["envelope", _scenario("30x50.json"), "--geojson"])
    err = capsys.readouterr().err
    assert code == 2
    assert "refusing" in err


def test_missing_file_exits_clean(capsys):
    code = main(["validate", "/nonexistent/scenario.json"])
    err = capsys.readouterr().err
    assert code == 2
    assert "not found" in err
    assert "Traceback" not in err


def test_invalid_json_exits_clean(capsys, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    code = main(["validate", str(bad)])
    err = capsys.readouterr().err
    assert code == 2
    assert "invalid JSON" in err
    assert "Traceback" not in err


def test_nonfinite_zoning_exits_clean(capsys, tmp_path):
    # Build a scenario with a NaN kaks by text replacement, not a JSON round-trip
    # (json.dumps would refuse or corrupt the NaN token).
    raw = open(_scenario("30x50.json")).read()
    raw = raw.replace('"kaks": 2.00', '"kaks": NaN')
    bad = tmp_path / "nan.json"
    bad.write_text(raw)
    code = main(["validate", str(bad)])
    err = capsys.readouterr().err
    assert code == 2
    assert "finite" in err
    assert "Traceback" not in err


def test_empty_rings_exits_clean(capsys, tmp_path):
    import json

    doc = {
        "format": "parcelmassing-scenario",
        "version": 1,
        "coordinate_system": {"type": "local_planar", "unit": "metre"},
        "parcel": {"label": "empty", "rings": []},
        "setbacks": {"uniform": 5.0},
        "zoning": {"taks": 0.40, "kaks": 2.00, "hmaks": 21.0, "floor_height": 3.5},
    }
    path = tmp_path / "empty.json"
    path.write_text(json.dumps(doc))
    code = main(["validate", str(path)])
    err = capsys.readouterr().err
    assert code == 2
    assert "no rings" in err
    assert "Traceback" not in err


def test_directory_scenario_exits_clean(capsys, tmp_path):
    code = main(["validate", str(tmp_path)])
    err = capsys.readouterr().err
    assert code == 2
    assert "Traceback" not in err


def test_unwritable_out_path_exits_clean(capsys, tmp_path):
    out = tmp_path / "missing-directory" / "family.txt"
    code = main(["family", _scenario("30x50.json"), "--out", str(out)])
    err = capsys.readouterr().err
    assert code == 2
    assert "Traceback" not in err
