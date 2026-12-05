"""Failure and infeasibility cases, exercised through the public pipeline."""

from pathlib import Path

import pytest

from parcelmassing.compliance import check_massing
from parcelmassing.envelope import compute_envelope
from parcelmassing.errors import EnvelopeError, ParcelValidationError
from parcelmassing.generators import generate_family
from parcelmassing.io import load_scenario

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def test_bowtie_is_invalid():
    with pytest.raises(ParcelValidationError):
        load_scenario(FIXTURES / "bowtie.json")


def test_unclosed_ring_is_invalid():
    with pytest.raises(ParcelValidationError):
        load_scenario(FIXTURES / "unclosed.json")


def test_too_large_setback_is_infeasible():
    parcel, setbacks, zoning, _ = load_scenario(FIXTURES / "30x50-too-large-setback.json")
    with pytest.raises(EnvelopeError):
        compute_envelope(parcel, setbacks)


def test_no_setback_maximum_envelope_fails_coverage():
    parcel, setbacks, zoning, _ = load_scenario(FIXTURES / "30x50-nosetback.json")
    envelope = compute_envelope(parcel, setbacks)
    massings = generate_family(parcel, envelope, zoning)
    reports = {m.label: check_massing(m, parcel, envelope, zoning) for m in massings}
    reference = reports["maximum-envelope"]
    assert reference.coverage == pytest.approx(1.0)
    assert reference.compliant is False
    assert reference.binding == "coverage"
    assert reports["slab"].compliant is True


def test_low_coverage_slab_fails_height():
    parcel, setbacks, zoning, _ = load_scenario(FIXTURES / "30x50-low-coverage.json")
    envelope = compute_envelope(parcel, setbacks)
    massings = generate_family(parcel, envelope, zoning)
    reports = {m.label: check_massing(m, parcel, envelope, zoning) for m in massings}
    slab = reports["slab"]
    assert slab.massing.footprint == pytest.approx(375.0)
    assert slab.massing.floors == 8
    assert slab.massing.height == pytest.approx(28.0)
    assert slab.compliant is False
    assert slab.binding == "height"
