# ADR-0001: Name the project ParcelMassing, not ParcelForm

**Status:** superseded by ADR-0003
**Date:** 2026-12-05

## Context

The working title was ParcelForm. Before publishing, the name had to be checked
against the public Python Package Index because the deliverable is a packaged
CLI.

## Verified finding

`parcelform` already exists on PyPI as version 0.2.0. It is an unrelated
geospatial package whose summary reads "Parcel and lot geometry metrics from
GeoJSON polygons: shape indices, minimum-area rectangle, frontage and lot type,
depth and width, setback envelopes and subdivision feasibility checks." Its
author is Yusuf Eminoğlu (geophilo) and its source is at
`gitlab.com/geophilo1/parcelform_sdk`.

Publishing a second, unrelated package under `parcelform` would squat on an
existing project name and confuse both users and package managers. The package
name must differ from the project's human-facing working title.

`parcelmassing` is not registered on PyPI at the time of this decision.

## Decision

The package is named `parcelmassing`. The human-facing project is named
ParcelMassing. The working title ParcelForm is retired.

## Consequences

The module, distribution, and CLI command all use `parcelmassing`. Internal
prose may still say "massing" generically, but no public surface uses
"ParcelForm".
