# ParcelMassing

An independent, open-source parcel massing engine. Given a parcel boundary and
user-supplied setbacks, coverage (TAKS), floor-area ratio (KAKS) and height
(Hmaks), it computes the buildable envelope and compares candidate building
massings.

Coordinates are local planar metres. This project deliberately does not label
metre coordinates as RFC 7946 GeoJSON. See `ADR/0002-coordinate-systems.md`
once the engine lands.

## Name

The working title ParcelForm was retired because `parcelform` already exists on
PyPI as an unrelated geospatial package. See `ADR/0001-name-parcelmassing.md`.

## Status

Baseline scaffold. The geometry engine, CLI and fixtures land in a follow-up
pull request.

## License

MIT. See `LICENSE`.
