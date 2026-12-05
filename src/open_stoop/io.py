"""Serialization boundary: parse input, build and write output documents.

The planar JSON document is not RFC 7946 GeoJSON. It declares its coordinate
frame explicitly under ``coordinate_system``. RFC 7946 GeoJSON is produced only
through a real CRS transform and is refused otherwise. See
``ADR/0002-coordinate-systems.md``.
"""

from __future__ import annotations

import json
import math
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
RESULT_FORMAT = "open-stoop-result"
ENVELOPE_FORMAT = "open-stoop-envelope"
SCENARIO_FORMAT = "open-stoop-scenario"


def _read_json(path: str | Path) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise FormatError(f"scenario file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise FormatError(f"invalid JSON in {path}: {exc}") from exc
    except OSError as exc:
        raise FormatError(f"cannot read scenario file {path}: {exc.strerror or exc}") from exc


def _as_float(value: Any, name: str) -> float:
    """Coerce a JSON value to a finite float, rejecting booleans, non-numbers
    and non-finite values with a clean ``FormatError``."""
    if isinstance(value, bool):
        raise FormatError(f"{name} must be a number, not a boolean")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise FormatError(f"{name} must be a number") from exc
    if not math.isfinite(number):
        raise FormatError(f"{name} must be a finite number")
    return number


def _parse_coordinate_system(raw: Any) -> CoordinateSystem:
    if not isinstance(raw, dict):
        raise FormatError("coordinate_system must be an object")
    cs_type = raw.get("type")
    unit = raw.get("unit")
    srid = raw.get("srid")
    if cs_type != PLANAR_TYPE:
        raise FormatError(
            "Open Stoop is planar: coordinate_system.type must be 'local_planar', "
            "not WGS84 longitude/latitude"
        )
    if unit != PLANAR_UNIT:
        raise FormatError("coordinate_system.unit must be 'metre'")
    if srid is not None:
        if not isinstance(srid, str):
            raise FormatError("coordinate_system.srid must be a string CRS identifier")
        # Verified here, at the boundary, so no exported document pairs metre
        # coordinates with a degree CRS.
        _validate_projected_metre_crs(srid)
    return CoordinateSystem(type=cs_type, unit=unit, srid=srid)


def _ring_from_json(raw: Any) -> list[tuple[float, float]]:
    if not isinstance(raw, list):
        raise FormatError("each ring must be a list of [x, y] vertices")
    ring: list[tuple[float, float]] = []
    for point in raw:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise FormatError("each ring vertex must be a [x, y] pair")
        ring.append(
            (
                _as_float(point[0], "ring coordinate"),
                _as_float(point[1], "ring coordinate"),
            )
        )
    return ring


def load_scenario(path: str | Path) -> tuple[Parcel, SetbackSpec, ZoningRules, CoordinateSystem]:
    doc = _read_json(path)
    if not isinstance(doc, dict) or doc.get("format") != SCENARIO_FORMAT:
        raise FormatError(f"expected a '{SCENARIO_FORMAT}' document")
    cs = _parse_coordinate_system(doc.get("coordinate_system"))
    parcel_raw = doc.get("parcel")
    if not isinstance(parcel_raw, dict) or "rings" not in parcel_raw:
        raise FormatError("scenario requires a parcel with rings")
    label = str(parcel_raw.get("label", "parcel"))
    rings_raw = parcel_raw["rings"]
    if not isinstance(rings_raw, list):
        raise FormatError("parcel.rings must be a list of rings")
    rings = [_ring_from_json(r) for r in rings_raw]
    parcel = Parcel.from_rings(label, rings)

    setback_raw = doc.get("setbacks", {})
    if not isinstance(setback_raw, dict):
        raise FormatError("setbacks must be an object")
    allowed = {"uniform", "front", "side", "rear", "secondary_front"}
    unknown = set(setback_raw) - allowed
    if unknown:
        raise FormatError(f"unknown setback keys: {sorted(unknown)}")
    setback_kwargs: dict[str, float] = {}
    for key in allowed:
        if key in setback_raw:
            setback_kwargs[key] = _as_float(setback_raw[key], f"setbacks.{key}")
            if setback_kwargs[key] < 0:
                raise FormatError(f"setback '{key}' must not be negative")
    try:
        setbacks = SetbackSpec(**setback_kwargs)
    except ValueError as exc:
        raise FormatError(str(exc)) from exc

    zoning_raw = doc.get("zoning", {})
    if not isinstance(zoning_raw, dict):
        raise FormatError("zoning must be an object")
    for key in ("taks", "kaks", "hmaks", "floor_height"):
        if key not in zoning_raw:
            raise FormatError(f"zoning requires '{key}'")
    try:
        zoning = ZoningRules(
            taks=_as_float(zoning_raw["taks"], "zoning.taks"),
            kaks=_as_float(zoning_raw["kaks"], "zoning.kaks"),
            hmaks=_as_float(zoning_raw["hmaks"], "zoning.hmaks"),
            floor_height=_as_float(zoning_raw["floor_height"], "zoning.floor_height"),
        )
    except ValueError as exc:
        raise FormatError(str(exc)) from exc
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
            "rings": [_ring_to_json(parcel.ring_in_input_order(i)) for i in range(len(parcel.rings))],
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
            "rings": [_ring_to_json(parcel.ring_in_input_order(i)) for i in range(len(parcel.rings))],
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


def _validate_projected_metre_crs(crs: str) -> None:
    """Raise ``FormatError`` unless ``crs`` is a projected CRS whose horizontal
    axes are metres.

    The engine's coordinates are planar metres. Geographic (EPSG:4326,
    OGC:CRS84), geographic-3D (EPSG:4979), vertical-only (EPSG:5773) and
    compound (EPSG:4326+5773) CRS would label metre coordinates as degrees, so
    they are refused here before any transform runs.
    """
    try:
        from pyproj import CRS
    except ImportError as exc:
        raise FormatError(
            "verifying a CRS needs pyproj; install with 'pip install open-stoop[geo]'"
        ) from exc

    try:
        proj = CRS.from_user_input(crs)
    except Exception as exc:
        raise FormatError(f"unrecognized CRS '{crs}'") from exc
    if proj.is_compound:
        raise FormatError(
            f"CRS '{crs}' is a compound projected+vertical CRS; GeoJSON needs "
            "a single projected metre CRS"
        )
    if not proj.is_projected:
        raise FormatError(
            f"CRS '{crs}' is not a projected CRS; GeoJSON needs projected metre "
            "coordinates, not geographic, vertical or compound coordinates"
        )
    axes = proj.axis_info
    if len(axes) != 2:
        raise FormatError(f"CRS '{crs}' must have exactly two horizontal axes")
    if any(abs(axis.unit_conversion_factor - 1.0) > 1e-9 for axis in axes):
        raise FormatError(
            f"CRS '{crs}' is not in metres; GeoJSON needs a projected metre CRS"
        )


def to_geojson(
    parcel: Parcel,
    envelope: BuildableEnvelope,
    massings: Sequence[Massing],
    crs: str,
) -> dict:
    """RFC 7946 GeoJSON via a real CRS transform from projected metres to
    longitude/latitude. Refused when pyproj is absent, when ``crs`` is empty,
    or when ``crs`` is not a projected, metre CRS.

    A parcel with several exterior rings is emitted as a ``MultiPolygon`` so
    the rings are never interpreted as holes.
    """
    if not crs:
        raise FormatError(
            "GeoJSON (RFC 7946) needs a projected CRS for a real transform; "
            "refusing to label metre coordinates as degrees"
        )
    try:
        from pyproj import Transformer
        from pyproj.exceptions import ProjError
    except ImportError as exc:
        raise FormatError(
            "GeoJSON output needs pyproj; install with 'pip install open-stoop[geo]'"
        ) from exc

    _validate_projected_metre_crs(crs)
    try:
        transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    except Exception as exc:
        raise FormatError(f"could not build a transform for CRS '{crs}': {exc}") from exc

    def tx(ring: Sequence[tuple[float, float]]) -> list[list[float]]:
        out: list[list[float]] = []
        for x, y in ring:
            try:
                lon, lat = transformer.transform(x, y, errcheck=True)
            except ProjError as exc:
                raise FormatError(
                    f"coordinate ({x}, {y}) cannot be transformed from '{crs}': {exc}"
                ) from exc
            if not (math.isfinite(lon) and math.isfinite(lat)):
                raise FormatError(
                    f"coordinate ({x}, {y}) transforms to a non-finite "
                    f"longitude/latitude; the parcel lies outside the domain of '{crs}'"
                )
            out.append([lon, lat])
        return out

    if len(parcel.rings) == 1:
        parcel_geometry: dict = {
            "type": "Polygon",
            "coordinates": [tx(parcel.rings[0])],
        }
    else:
        parcel_geometry = {
            "type": "MultiPolygon",
            "coordinates": [[tx(r)] for r in parcel.rings],
        }
    features: list[dict] = [
        {
            "type": "Feature",
            "properties": {"layer": "parcel", "label": parcel.label},
            "geometry": parcel_geometry,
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
