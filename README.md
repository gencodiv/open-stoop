# Open Stoop

An independent, open-source parcel massing engine. Given a parcel boundary and
user-supplied setbacks, coverage (TAKS), floor-area ratio (KAKS) and height
(Hmaks), it computes the buildable envelope and compares candidate building
massings.

All geometry is planar, in local metres. This project deliberately does not
label metre coordinates as RFC 7946 GeoJSON.

## Name

The working title ParcelForm was retired because `parcelform` already exists on
PyPI as an unrelated geospatial package by Yusuf Eminoğlu (geophilo). The
project is now Open Stoop. See `ADR/0001-name-parcelmassing.md` for the first
naming decision and `ADR/0003-name-open-stoop.md` for the current one.

## Install

Python 3.10 or newer.

```
pip install ".[test,geo]"
```

`test` adds pytest; `geo` adds pyproj for the optional GeoJSON transform path.
The core engine depends only on the standard library.

## Quick start

```
open-stoop family fixtures/30x50.json
```

On the synthetic 30 × 50 m parcel with 5 m setbacks and TAKS 0.40, KAKS 2.00,
Hmaks 21 m, this prints the slab massing (600 m² over 5 floors) and the tower
massing (500 m² over 6 floors), both at 3000 m² GFA.

```
open-stoop compare fixtures/30x50.json --left slab --right tower
```

## Coordinate policy

The planar JSON document declares its `coordinate_system` and is not RFC 7946
GeoJSON. GeoJSON is produced only with `--geojson --crs EPSG:xxxx`, a real CRS
transform through pyproj. Without a CRS the command refuses rather than
labelling metre coordinates as degrees. See `ADR/0002-coordinate-systems.md`.

## Docs

- `docs/usage.md` for commands and the scenario format.
- `docs/architecture.md` for the domain model, invariants and prior art.
- `ADR/` for the naming and coordinate-system decisions.

## Tests

```
pytest -q
```

## License

MIT. See `LICENSE`.
