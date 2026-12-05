"""Compliance: judge a massing against the invariants.

Five invariants make the model honest. I1 (valid parcel) is enforced at
construction. I2 through I5 are checked here, with a tolerance of ``1e-6`` so a
value exactly at its limit counts as compliant. A non-compliant massing is
reported, never silently patched.
"""

from __future__ import annotations

from . import geometry
from .model import (
    BuildableEnvelope,
    Check,
    ComplianceReport,
    Massing,
    Parcel,
    ZoningRules,
)

TOLERANCE = 1e-6


def _contained_ratio(massing: Massing, envelope: BuildableEnvelope) -> float:
    """Fraction of blocks fully inside the buildable envelope."""
    if not massing.blocks:
        return 0.0
    contained = 0
    for block in massing.blocks:
        if any(geometry.polygon_contains_polygon(ring, block.ring) for ring in envelope.rings):
            contained += 1
    return contained / len(massing.blocks)


def check_massing(
    massing: Massing, parcel: Parcel, envelope: BuildableEnvelope, rules: ZoningRules
) -> ComplianceReport:
    coverage = massing.footprint / parcel.area
    far = massing.gfa / parcel.area
    height = massing.height

    containment = _contained_ratio(massing, envelope)
    checks = (
        Check(
            rule="setback containment",
            value=containment,
            limit=1.0,
            ok=containment >= 1.0 - TOLERANCE,
            unit="ratio",
        ),
        Check(
            rule="coverage (TAKS)",
            value=coverage,
            limit=rules.taks,
            ok=coverage <= rules.taks + TOLERANCE,
            unit="ratio",
        ),
        Check(
            rule="floor-area ratio (KAKS)",
            value=far,
            limit=rules.kaks,
            ok=far <= rules.kaks + TOLERANCE,
            unit="ratio",
        ),
        Check(
            rule="height (Hmaks)",
            value=height,
            limit=rules.hmaks,
            ok=height <= rules.hmaks + TOLERANCE,
            unit="m",
        ),
    )

    compliant = all(c.ok for c in checks)
    loads = [
        ("coverage", coverage / rules.taks),
        ("far", far / rules.kaks),
        ("height", height / rules.hmaks),
    ]
    max_load = max(load for _, load in loads)
    binding = "+".join(name for name, load in loads if abs(load - max_load) <= TOLERANCE)

    return ComplianceReport(
        massing=massing,
        rules=rules,
        coverage=coverage,
        far=far,
        checks=checks,
        compliant=compliant,
        binding=binding,
    )
