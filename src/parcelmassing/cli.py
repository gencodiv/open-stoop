"""Command-line interface for ParcelMassing."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .compare import compare
from .compliance import check_massing
from .envelope import compute_envelope
from .errors import ParcelMassingError
from .generators import generate_family
from .io import (
    build_envelope_document,
    build_result_document,
    dump_json,
    load_scenario,
    to_comparison_text,
    to_csv,
    to_geojson,
    to_text_report,
)
from .model import ComplianceReport, CoordinateSystem, Parcel, SetbackSpec, ZoningRules


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="parcelmassing",
        description="Compare buildable massings from setbacks, coverage, height and FAR.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate the parcel and compute the envelope")
    validate.add_argument("scenario")

    envelope = sub.add_parser("envelope", help="print the buildable envelope")
    envelope.add_argument("scenario")
    envelope.add_argument("--out")
    envelope.add_argument("--geojson", action="store_true")
    envelope.add_argument("--crs")

    family = sub.add_parser("family", help="generate and check the massing family")
    family.add_argument("scenario")
    family.add_argument("--format", choices=["text", "csv", "json"], default="text")
    family.add_argument("--out")

    cmp = sub.add_parser("compare", help="compare two massings side by side")
    cmp.add_argument("scenario")
    cmp.add_argument("--left", required=True)
    cmp.add_argument("--right", required=True)
    cmp.add_argument("--format", choices=["text", "csv"], default="text")
    cmp.add_argument("--out")

    return parser


def _load(scenario: str) -> tuple[Parcel, SetbackSpec, ZoningRules, CoordinateSystem]:
    return load_scenario(scenario)


def _emit_text(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text + "\n", encoding="utf-8")
        print(f"wrote {out}", file=sys.stderr)
    else:
        print(text)


def _emit_json(doc: dict, out: str | None) -> None:
    if out:
        dump_json(doc, out)
        print(f"wrote {out}", file=sys.stderr)
    else:
        print(json.dumps(doc, indent=2))


def _run_validate(args: argparse.Namespace) -> int:
    parcel, setbacks, zoning, _cs = _load(args.scenario)
    envelope = compute_envelope(parcel, setbacks)
    print(f"parcel '{parcel.label}': area {parcel.area:.2f} m², valid")
    print(f"envelope: area {envelope.area:.2f} m²")
    return 0


def _run_envelope(args: argparse.Namespace) -> int:
    parcel, setbacks, zoning, cs = _load(args.scenario)
    envelope = compute_envelope(parcel, setbacks)
    if args.geojson:
        crs = args.crs or cs.srid
        doc = to_geojson(parcel, envelope, [], crs or "")
        _emit_json(doc, args.out)
    else:
        doc = build_envelope_document(parcel, setbacks, zoning, envelope, cs)
        _emit_json(doc, args.out)
    return 0


def _run_family(args: argparse.Namespace) -> int:
    parcel, setbacks, zoning, cs = _load(args.scenario)
    envelope = compute_envelope(parcel, setbacks)
    massings = generate_family(parcel, envelope, zoning)
    reports: list[ComplianceReport] = [
        check_massing(m, parcel, envelope, zoning) for m in massings
    ]
    if args.format == "json":
        _emit_json(build_result_document(parcel, setbacks, zoning, envelope, reports, cs), args.out)
    elif args.format == "csv":
        _emit_text(to_csv(reports), args.out)
    else:
        _emit_text(to_text_report(parcel, setbacks, zoning, envelope, reports), args.out)
    return 0


def _run_compare(args: argparse.Namespace) -> int:
    parcel, setbacks, zoning, _cs = _load(args.scenario)
    envelope = compute_envelope(parcel, setbacks)
    massings = generate_family(parcel, envelope, zoning)
    reports = {m.label: check_massing(m, parcel, envelope, zoning) for m in massings}
    if args.left not in reports:
        raise ParcelMassingError(f"unknown massing '{args.left}'")
    if args.right not in reports:
        raise ParcelMassingError(f"unknown massing '{args.right}'")
    comparison = compare(reports[args.left], reports[args.right])
    if args.format == "csv":
        lines = ["metric,left,right,unit"]
        for metric, a, b, unit in comparison.rows:
            lines.append(f"{metric},{a},{b},{unit}")
        _emit_text("\n".join(lines), args.out)
    else:
        _emit_text(to_comparison_text(comparison), args.out)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            return _run_validate(args)
        if args.command == "envelope":
            return _run_envelope(args)
        if args.command == "family":
            return _run_family(args)
        if args.command == "compare":
            return _run_compare(args)
        parser.error(f"unknown command '{args.command}'")
        return 1
    except ParcelMassingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
