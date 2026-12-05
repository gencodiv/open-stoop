"""ParcelMassing: an independent open-source parcel massing engine.

All geometry is planar and expressed in local metres. This package never
labels metre coordinates as RFC 7946 GeoJSON; see ``ADR/0002-coordinate-systems.md``.
"""

from __future__ import annotations

from .compare import compare
from .compliance import check_massing
from .envelope import compute_envelope
from .generators import generate_family
from .model import (
    Block,
    BuildableEnvelope,
    Check,
    Comparison,
    ComplianceReport,
    CoordinateSystem,
    Massing,
    Parcel,
    SetbackSpec,
    ZoningRules,
)

__version__ = "0.1.0"

__all__ = [
    "Block",
    "BuildableEnvelope",
    "Check",
    "Comparison",
    "ComplianceReport",
    "CoordinateSystem",
    "Massing",
    "Parcel",
    "SetbackSpec",
    "ZoningRules",
    "check_massing",
    "compare",
    "compute_envelope",
    "generate_family",
    "__version__",
]
