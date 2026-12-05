"""Side-by-side comparison of two compliance reports."""

from __future__ import annotations

from .model import Comparison, ComplianceReport


def _fmt(value: float, unit: str) -> str:
    if unit == "ratio":
        return f"{value:.4f}"
    if unit == "m" or unit == "m²":
        return f"{value:.2f}"
    return f"{value:g}"


def compare(left: ComplianceReport, right: ComplianceReport) -> Comparison:
    left_m = left.massing
    right_m = right.massing
    rows: list[tuple[str, str, str, str]] = [
        ("footprint", _fmt(left_m.footprint, "m²"), _fmt(right_m.footprint, "m²"), "m²"),
        ("gross floor area", _fmt(left_m.gfa, "m²"), _fmt(right_m.gfa, "m²"), "m²"),
        ("coverage", _fmt(left.coverage, "ratio"), _fmt(right.coverage, "ratio"), "ratio"),
        ("floor-area ratio", _fmt(left.far, "ratio"), _fmt(right.far, "ratio"), "ratio"),
        ("height", _fmt(left_m.height, "m"), _fmt(right_m.height, "m"), "m"),
        ("floors", str(left_m.floors), str(right_m.floors), "floors"),
        ("compliant", str(left.compliant), str(right.compliant), ""),
        ("binding constraint", left.binding, right.binding, ""),
    ]
    return Comparison(left=left, right=right, rows=tuple(rows))
