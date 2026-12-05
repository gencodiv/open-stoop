"""Serialization boundary: parse input, build and write output documents.

The planar JSON document is not RFC 7946 GeoJSON. It declares its coordinate
frame explicitly under ``coordinate_system``. RFC 7946 GeoJSON is produced only
through a real CRS transform and is refused otherwise. See
``ADR/0002-coordinate-systems.md``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

from .errors import FormatError
from .model import (
    Block,
    BuildableEnvelope,
    CoordinateSystem,
    Comparison,
    ComplianceReport,
    Massing,
    Parcel,
    SetbackSpec,
    ZoningRules,
)

PLANAR_TYPE = "local_planar"
PLANAR_UNIT = "metre"
RESULT_FORMAT = "parcelmassing-result"
ENVELOPE_FORMAT = "parcelmassing-envelope"
SCENARIO_FORMAT = "parcelmassing-scenario"


def _read_json(path: str | Path) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _parse_coordinate_system(raw: Any) -> CoordinateSystem:
    if not isinstance(raw, dict):
        raise FormatError("coordinate_system must be an object")
    cs_type = raw.get("type")
    unit = raw.get("unit")
    srid = raw.get("srid")
    if cs_type != PLANAR_TYPE:
        raise FormatError(
            "ParcelMassing is planar: coordinate_system.type must be 'local_planar', "
            "not WGS84 longitude/latitude"
        )
    if unit != PLANAR_UNIT:
        raise FormatError("coordinate_system.unit must be 'metre'")
    return CoordinateSystem(type=cs_type, unit=unit, srid=srid)


def _ring_from_json(raw: Any) -> list[tuple[float, float]]:
    return [(float(x), float(y)) for x, y in raw]


def load_scenario(path: str | Path) -> tuple[Parcel, SetbackSpec, ZoningRules, CoordinateSystem]:
    doc = _read_json(path)
    if not isinstance(doc, dict) or doc.get("format") != SCENARIO_FORMAT:
        raise FormatError(f"expected a '{SCENARIO_FORMAT}' document")
    cs = _parse_coordinate_system(doc.get("coordinate_system"))
    parcel_raw = doc.get("parcel")
    if not isinstance(parcel_raw, dict) or "rings" not in parcel_raw:
        raise FormatError("scenario requires a parcel with rings")
    label = str(parcel_raw.get("label", "parcel"))
    rings = [_ring_from_json(r) for r in parcel_raw["rings"]]
    parcel = Parcel.from_rings(label, rings)

    setback_raw = doc.get("setbacks", {})
    allowed = {"uniform", "front", "side", "rear", "secondary_front"}
    unknown = set(setback_raw) - allowed
    if unknown:
        raise FormatError(f"unknown setback keys: {sorted(unknown)}")
    setbacks = SetbackSpec(**{k: setback_raw[k] for k in allowed if k in setback_raw})

    zoning_raw = doc.get("zoning", {})
    zoning = ZoningRules(
        taks=float(zoning_raw["taks"]),
        kaks=float(zoning_raw["kaks"]),
        hmaks=float(zoning_raw["hmaks"]),
        floor_height=float(zoning_raw["floor_height"]),
    )
    return parcel, setbacks, zoning, cs


def dump_json(doc: Any, path: str | Path) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2, allow_nan=False)
        handle.write("\n")


def _cs_to_json(cs: CoordinateSystem) -> dict:
    out: dict = {"type": cs.type, "unit": cs.unit}
    if cs.srid is not None:
        out["srid"] = cs.srid
    return out


def _ring_to_json(ring: Sequence[tuple[float, float]]) -> list[list[float]]:
    return [[x, y] for x, y in ring]


def _setbacks_to_json(setbacks: SetbackSpec) -> dict:
    out: dict = {}
    if setbacks.uniform is not None:
        out["uniform"] = setbacks.uniform
    for key in ("front", "side", "rear", "secondary_front"):
        value = getattr(setbacks, key)
        if value is not None:
            out[key] = value
    return out


def build_envelope_document(
    parcel: Parcel,
    setbacks: SetbackSpec,
    zoning: ZoningRules,
    envelope: BuildableEnvelope,
    cs: CoordinateSystem | None = None,
) -> dict:
    cs = cs or CoordinateSystem(type=PLANAR_TYPE, unit=PLANAR_UNIT)
    return {
        "format": ENVELOPE_FORMAT,
        "version": 1,
        "coordinate_system": _cs_to_json(cs),
        "parcel": {
            "label": parcel.label,
            "area": parcel.area,
            "rings": [_ring_to_json(r) for r in parcel.rings],
        },
        "setbacks": _setbacks_to_json(setbacks),
        "zoning": {
            "taks": zoning.taks,
            "kaks": zoning.kaks,
            "hmaks": zoning.hmaks,
            "floor_height": zoning.floor_height,
        },
        "envelope": {
            "area": envelope.area,
            "rings": [_ring_to_json(r) for r in envelope.rings],
        },
    }


def _block_to_json(block: Block) -> dict:
    return {
        "label": block.label,
        "ring": _ring_to_json(block.ring),
        "footprint": block.footprint,
        "floors": block.floors,
        "floor_height": block.floor_height,
        "height": block.height,
        "gfa": block.gfa,
    }


def _report_to_json(report: ComplianceReport) -> dict:
    return {
        "label": report.massing.label,
        "footprint": report.massing.footprint,
        "gfa": report.massing.gfa,
        "coverage": report.coverage,
        "far": report.far,
        "height": report.massing.height,
        "floors": report.massing.floors,
        "compliant": report.compliant,
        "binding": report.binding,
        "blocks": [_block_to_json(b) for b in report.massing.blocks],
    }


def build_result_document(
    parcel: Parcel,
    setbacks: SetbackSpec,
    zoning: ZoningRules,
    envelope: BuildableEnvelope,
    reports: Sequence[ComplianceReport],
    cs: CoordinateSystem | None = None,
) -> dict:
    cs = cs or CoordinateSystem(type=PLANAR_TYPE, unit=PLANAR_UNIT)
    return {
        "format": RESULT_FORMAT,
        "version": 1,
        "coordinate_system": _cs_to_json(cs),
        "parcel": {
            "label": parcel.label,
            "area": parcel.area,
            "rings": [_ring_to_json(r) for r in parcel.rings],
        },
        "setbacks": _setbacks_to_json(setbacks),
        "zoning": {
            "taks": zoning.taks,
            "kaks": zoning.kaks,
            "hmaks": zoning.hmaks,
            "floor_height": zoning.floor_height,
        },
        "envelope": {
            "area": envelope.area,
            "rings": [_ring_to_json(r) for r in envelope.rings],
        },
        "massings": [_report_to_json(r) for r in reports],
    }


def to_csv(reports: Sequence[ComplianceReport]) -> str:
    header = (
        "label,footprint,coverage,floors,floor_height,height,gfa,far,"
        "taks_ok,kaks_ok,hmaks_ok,compliant,binding\n"
    )
    lines = [header]
    for report in reports:
        m = report.massing
        ok = {c.rule: c.ok for c in report.checks}
        row = (
            f"{m.label},{m.footprint:.6f},{report.coverage:.6f},{m.floors},"
            f"{report.rules.floor_height:.6f},{m.height:.6f},{m.gfa:.6f},{report.far:.6f},"
            f"{ok['coverage (TAKS)']},{ok['floor-area ratio (KAKS)']},{ok['height (Hmaks)']},"
            f"{report.compliant},{report.binding}\n"
        )
        lines.append(row)
    return "".join(lines)


def _check_line(check: Any) -> str:
    state = "ok" if check.ok else "FAIL"
    return f"{check.rule}: {check.value:.6f} / {check.limit:g} {check.unit} -> {state}"


def to_text_report(
    parcel: Parcel,
    setbacks: SetbackSpec,
    zoning: ZoningRules,
    envelope: BuildableEnvelope,
    reports: Sequence[ComplianceReport],
) -> str:
    max_footprint = zoning.taks * parcel.area
    max_gfa = zoning.kaks * parcel.area
    lines = [
        f"Parcel '{parcel.label}' area = {parcel.area:.2f} m² (shoelace)",
        f"Setbacks: {_setbacks_to_json(setbacks)}",
        f"Zoning: TAKS {zoning.taks}, KAKS {zoning.kaks}, Hmaks {zoning.hmaks:.2f} m, "
        f"floor height {zoning.floor_height:.2f} m",
        f"Envelope area = {envelope.area:.2f} m²",
        f"Max footprint = {zoning.taks} * {parcel.area:.2f} = {max_footprint:.2f} m²",
        f"Max GFA = {zoning.kaks} * {parcel.area:.2f} = {max_gfa:.2f} m²",
        f"Max floors = floor({zoning.hmaks:.2f} / {zoning.floor_height:.2f}) = {zoning.max_floors()}",
        "",
    ]
    for report in reports:
        m = report.massing
        lines.append(f"massing {m.label}")
        lines.append(f"  footprint = {m.footprint:.2f} m²")
        lines.append(f"  floors = {m.floors}")
        lines.append(f"  height = {m.height:.2f} m")
        lines.append(f"  gfa = {m.gfa:.2f} m²")
        lines.append(f"  coverage = {m.footprint:.2f} / {parcel.area:.2f} = {report.coverage:.4f}")
        lines.append(f"  far = {m.gfa:.2f} / {parcel.area:.2f} = {report.far:.4f}")
        lines.append("  checks:")
        for check in report.checks:
            lines.append(f"    {_check_line(check)}")
        lines.append(f"  compliant = {report.compliant}")
        lines.append(f"  binding = {report.binding}")
        lines.append("")
    return "\n".join(lines)


def to_comparison_text(comparison: Comparison) -> str:
    left = comparison.left
    right = comparison.right
    rows = comparison.rows
    col0 = ["metric"] + [r[0] for r in rows]
    col1 = [left.massing.label] + [r[1] for r in rows]
    col2 = [right.massing.label] + [r[2] for r in rows]
    col3 = ["unit"] + [r[3] for r in rows]
    w0 = max(len(c) for c in col0)
    w1 = max(len(c) for c in col1)
    w2 = max(len(c) for c in col2)
    w3 = max(len(c) for c in col3)
    lines = [
        "  ".join(
            [
                col0[0].ljust(w0),
                col1[0].ljust(w1),
                col2[0].ljust(w2),
                col3[0].ljust(w3),
            ]
        ).rstrip()
    ]
    for row in rows:
        lines.append(
            "  ".join(
                [
                    row[0].ljust(w0),
                    row[1].ljust(w1),
                    row[2].ljust(w2),
                    row[3].ljust(w3),
                ]
            ).rstrip()
        )
    return "\n".join(lines)


def to_geojson(
    parcel: Parcel,
    envelope: BuildableEnvelope,
    massings: Sequence[Massing],
    crs: str,
) -> dict:
    """RFC 7946 GeoJSON via a real CRS transform from projected metres to
    longitude/latitude. Refused when pyproj is absent or ``crs`` is empty."""
    if not crs:
        raise FormatError(
            "GeoJSON (RFC 7946) needs a projected CRS for a real transform; "
            "refusing to label metre coordinates as degrees"
        )
    try:
        from pyproj import Transformer
    except ImportError as exc:
        raise FormatError(
            "GeoJSON output needs pyproj; install with 'pip install parcelmassing[geo]'"
        ) from exc

    transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)

    def tx(ring: Sequence[tuple[float, float]]) -> list[list[float]]:
        return [[lon, lat] for lon, lat in transformer.itransform(ring)]

    features: list[dict] = [
        {
            "type": "Feature",
            "properties": {"layer": "parcel", "label": parcel.label},
            "geometry": {"type": "Polygon", "coordinates": [tx(r) for r in parcel.rings]},
        }
    ]
    for ring in envelope.rings:
        features.append(
            {
                "type": "Feature",
                "properties": {"layer": "envelope"},
                "geometry": {"type": "Polygon", "coordinates": [tx(ring)]},
            }
        )
    for massing in massings:
        for block in massing.blocks:
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "layer": "block",
                        "label": block.label,
                        "floors": block.floors,
                    },
                    "geometry": {"type": "Polygon", "coordinates": [tx(block.ring)]},
                }
            )
    return {"type": "FeatureCollection", "features": features}
