<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/open-stoop-header-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/open-stoop-header-light.svg">
    <img alt="Open Stoop — Planar parcel massing engine in Python for setback envelopes, TAKS coverage, KAKS floor-area ratio, and Hmaks height comparison" src="assets/open-stoop-header-light.svg" width="800">
  </picture>
</div>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#massing-family-30x50-m-parcel">3D Massing example</a> ·
  <a href="#coordinate-policy">Coordinate policy</a> ·
  <a href="docs/usage.md">Usage</a> ·
  <a href="docs/architecture.md">Architecture</a>
</p>

An independent, open-source parcel massing engine. Given a parcel boundary and
user-supplied setbacks, coverage (TAKS), floor-area ratio (KAKS) and height
(Hmaks), it computes the buildable envelope and compares candidate building
massings.

All geometry is planar, in local metres. This project deliberately does not
label metre coordinates as RFC 7946 GeoJSON.

> **Status:** Pre-release (stacked on [PR #2](https://github.com/gencodiv/open-stoop/pull/2) `feat/massing-engine`). Not yet published on PyPI; install from source below.

## Name

The working title ParcelForm was retired because `parcelform` already exists on
PyPI as an unrelated geospatial package by Yusuf Eminoğlu (geophilo). The
project is now Open Stoop. See [`ADR/0001-name-parcelmassing.md`](ADR/0001-name-parcelmassing.md) for the first
naming decision and [`ADR/0003-name-open-stoop.md`](ADR/0003-name-open-stoop.md) for the current one.

## Install

Python 3.10 or newer.

```bash
git clone https://github.com/gencodiv/open-stoop.git
cd open-stoop
git checkout feat/massing-engine
pip install ".[test,geo]"
```

`test` adds pytest; `geo` adds pyproj for the optional GeoJSON transform path.
The core engine depends only on the standard library.

## Quick start

```bash
open-stoop family fixtures/30x50.json
open-stoop compare fixtures/30x50.json --left slab --right tower
```

On the synthetic 30 × 50 m parcel with 5 m setbacks and TAKS 0.40, KAKS 2.00,
Hmaks 21 m, this prints the slab massing (600 m² over 5 floors) and the tower
massing (500 m² over 6 floors), both at 3000 m² GFA.

### Massing family (30×50 m parcel)

Rendered directly from `open-stoop family fixtures/30x50.json --format json`:

<p align="center">
  <img src="assets/open-stoop-massing.png" alt="Three isometric 3D building massings rendered from fixtures/30x50.json: non-compliant maximum-envelope (800 m2, 3 floors, 10.5 m, fails TAKS coverage), compliant slab (600 m2, 5 floors, 17.5 m, 3000 m2 GFA), and compliant tower (500 m2, 6 floors, 21.0 m, 3000 m2 GFA) inside the 30x50 m parcel and 5 m dashed setback boundary" width="840">
</p>

<p align="center">
  <img src="assets/open-stoop-cli.png" alt="Terminal capture of open-stoop compare fixtures/30x50.json --left slab --right tower comparing footprint, GFA, coverage, FAR, height, floors, and binding constraints, followed by open-stoop validate rejecting self-intersecting fixtures/bowtie.json" width="800">
</p>

## Coordinate policy

The planar JSON document declares its `coordinate_system` and is not RFC 7946
GeoJSON. GeoJSON is produced only with `--geojson --crs EPSG:xxxx`, a real CRS
transform through pyproj. Without a CRS the command refuses rather than
labelling metre coordinates as degrees. See [`ADR/0002-coordinate-systems.md`](ADR/0002-coordinate-systems.md).

## Docs

- [`docs/usage.md`](docs/usage.md) for commands and the scenario format.
- [`docs/architecture.md`](docs/architecture.md) for the domain model, invariants and prior art.
- [`ADR/`](ADR/) for the naming and coordinate-system decisions.

## Tests

```bash
pytest -q
```

## License

MIT. See [`LICENSE`](LICENSE).
