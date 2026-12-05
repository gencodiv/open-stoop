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
