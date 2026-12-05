# Usage

## Install

Python 3.10 or newer.

```
pip install .            # core, standard library only
pip install ".[test]"    # adds pytest for the test suite
pip install ".[geo]"     # adds pyproj for the GeoJSON transform path
```

The install provides the `parcelmassing` command.

## Scenario input

A scenario is a JSON document. Coordinates are local planar metres.

```json
{
  "format": "parcelmassing-scenario",
  "version": 1,
  "coordinate_system": {"type": "local_planar", "unit": "metre"},
  "parcel": {
    "label": "30x50 rectangular parcel",
    "rings": [[[0, 0], [30, 0], [30, 50], [0, 50], [0, 0]]]
  },
  "setbacks": {"uniform": 5.0},
  "zoning": {"taks": 0.40, "kaks": 2.00, "hmaks": 21.0, "floor_height": 3.5}
}
```

`taks` is the coverage ceiling (fraction of parcel area), `kaks` the
floor-area-ratio ceiling (multiple of parcel area), `hmaks` the height ceiling
in metres and `floor_height` the floor-to-floor height in metres. Setbacks are
either `{"uniform": d}` or per-role `{"front", "side", "rear",
"secondary_front"}` on a quadrilateral, where edge 0 is the front, edge 1 the
side, edge 2 the rear and edge 3 the secondary front (defaulting to the side
value).

Rings may be clockwise or counter-clockwise; the engine normalizes them to
counter-clockwise. Collinear intermediate vertices are dropped automatically, so
a rectangle described with an extra point on an edge parses the same as the
plain rectangle. A ring must be closed (first and last vertex equal), have no
zero-length edge, not self-intersect, and have non-zero area. Two exterior
rings must not overlap (they may touch only at isolated vertices). A scenario
with malformed JSON, non-finite or non-numeric values, an unknown setback key,
a missing file, or an empty ring list is rejected with a clean error rather
than a traceback.

## Commands

```
parcelmassing validate SCENARIO
parcelmassing envelope SCENARIO [--out FILE.json] [--geojson --crs EPSG:xxxx]
parcelmassing family SCENARIO [--format text|csv|json] [--out FILE]
parcelmassing compare SCENARIO --left LABEL --right LABEL [--format text|csv]
```

`validate` checks the parcel and prints its area and the envelope area. It
exits non-zero for an invalid or infeasible parcel.

`family` generates the massing family and checks each member against the
invariants. The family is `maximum-envelope` (the reference box), `slab` (max
coverage) and `tower` (max height). The last two are produced only for an
axis-aligned rectangular envelope; a typology that cannot be generated under
the rules (for example a tower when `hmaks` is below one floor) is omitted, and
`maximum-envelope` is always present.

`compare` renders two massings side by side with the binding constraint named.

## Reading the output back

The `--format json` output is a `parcelmassing-result` document. It carries the
envelope ring and every block ring, so a reviewer recomputes areas and
footprints from the coordinates rather than trusting the printed numbers.

## Coordinate policy

The planar JSON document declares `coordinate_system` and is not RFC 7946
GeoJSON. RFC 7946 GeoJSON is produced only with `--geojson --crs EPSG:xxxx`,
which runs a real transform through pyproj. The CRS must be a projected,
metre CRS: geographic (for example `EPSG:4326`, `OGC:CRS84`), geographic-3D
(`EPSG:4979`), vertical-only (`EPSG:5773`) and compound (`EPSG:4326+5773`) CRS
are refused because they would label metre coordinates as degrees. Without a
CRS the command refuses rather than labelling metre coordinates as degrees. A
parcel with several exterior rings is emitted as an RFC 7946 `MultiPolygon`,
never as a polygon with holes.

A scenario that declares `coordinate_system.srid` is checked when it loads, not
only when it is exported. The declared SRID must be a projected metre CRS, and
the check needs pyproj. A declared SRID that is geographic, vertical, compound,
in another unit, or unrecognised is refused at load, so no exported document
pairs metre coordinates with a degree CRS.
