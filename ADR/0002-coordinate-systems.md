# ADR-0002: Distinguish local planar metres from RFC 7946 longitude/latitude

**Status:** accepted
**Date:** 2026-12-05

## Context

The engine operates in metres: parcel area is m², setbacks are m, heights are
m. RFC 7946 (GeoJSON) mandates WGS 84 longitude and latitude in decimal degrees
and, in the 2016 revision, removed the `crs` member that earlier drafts carried.
Labelling metre coordinates as GeoJSON is therefore wrong on two counts: the
units are not degrees and the document type claims a coordinate reference
system it does not have.

The earlier architecture note named GeoJSON as an exchange format without
resolving this. That ambiguity must be settled before the engine exports
geometry.

## Decision

1. The engine is planar only. It works in a local Cartesian frame where x and
   y are metres. It does no reprojection and accepts no curved rings.
2. The primary geometry exchange format is a ParcelMassing planar JSON
   document that declares its frame explicitly under `coordinate_system`:
   `{"type": "local_planar", "unit": "metre"}`. An optional `srid` records a
   projected CRS for provenance; it never changes the arithmetic.
3. RFC 7946 GeoJSON is produced only through a real CRS transform. The caller
   supplies a projected CRS (for example `EPSG:32635`) and the optional
   `pyproj` dependency transforms the metre coordinates to longitude and
   latitude. Without a projected CRS the tool refuses to emit GeoJSON and says
   why.
4. CSV and plain-text outputs carry numbers but no coordinates, so they are
   always unambiguous.

## Consequences

Metre coordinates are never labelled RFC 7946 GeoJSON. The GeoJSON path is an
opt-in extra with a real transform. Tests must read the exported planar JSON
back and recompute areas and footprints from the rings, and must assert that
the GeoJSON path refuses to run without a CRS.
