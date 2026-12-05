"""Failure and infeasibility cases, exercised through the public pipeline."""

from pathlib import Path

import pytest

from open_stoop.compliance import check_massing
from open_stoop.envelope import compute_envelope
from open_stoop.errors import EnvelopeError, ParcelValidationError
from open_stoop.generators import generate_family
from open_stoop.io import load_scenario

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


def test_low_coverage_slab_is_capped_by_height():
    # The slab spends footprint first, but the storeys it stacks on that
    # footprint are capped by Hmaks: 6 floors at 21 m, not 8 floors at 28 m.
    parcel, setbacks, zoning, _ = load_scenario(FIXTURES / "30x50-low-coverage.json")
    envelope = compute_envelope(parcel, setbacks)
    massings = generate_family(parcel, envelope, zoning)
    reports = {m.label: check_massing(m, parcel, envelope, zoning) for m in massings}
    slab = reports["slab"]
    assert slab.massing.footprint == pytest.approx(375.0)
    assert slab.massing.floors == 6
    assert slab.massing.height == pytest.approx(21.0)
    assert slab.compliant is True
    assert slab.binding == "coverage+height"
