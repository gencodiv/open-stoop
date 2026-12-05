# Architecture

Open Stoop is a two-layer engine. The envelope layer validates the parcel
and computes the buildable envelope from setbacks. The massing layer generates
a family of massings from a typology grammar, checks each against the
invariants, and presents a side-by-side comparison.

## Domain model

State is encoded as typed structures, not scattered conditionals. `Parcel`
holds one or more closed exterior rings and their shoelace area. `SetbackSpec`
resolves to per-edge distances. `ZoningRules` holds the three governing numbers
plus the floor height. A `Block` is one footprint polygon over a whole number
of floors. A `Massing` is a list of blocks. A `ComplianceReport` is a massing
judged against the rules.

## Invariants

Five invariants make the model honest. A parcel fails at I1. A massing fails at
I2 through I5. Floating point comparisons use a tolerance of `1e-6`.

- I1. Valid parcel. There is at least one ring; every ring is closed, has
  only finite coordinates, no edge has zero length, no ring self-intersects,
  every ring has non-zero area, and no two exterior rings share interior
  area (they may touch at isolated vertices or along a shared edge). Rings
  may be clockwise or counter-clockwise
  and are normalized to counter-clockwise; collinear intermediate vertices are
  dropped without changing the geometry. Either step can move the input's
  first edge, so the ring is rotated back afterwards: edge 0 is the front by
  contract, and per-role setbacks bind to the sides the user meant.
- I2. Setback containment. Every block lies fully inside the buildable
  envelope. Area alone does not prove this; the engine does real in-polygon
  containment, not a rectangle-equivalent estimate.
- I3. Coverage. Achieved coverage must not exceed TAKS.
- I4. Floor-area ratio. Achieved FAR must not exceed KAKS.
- I5. Height. The tallest block must not exceed Hmaks.

The binding constraint is the largest load ratio of coverage, FAR and height. A
value at or below 1.0 is compliant.

## Numerical policy

Geometry predicates use a metric tolerance in metres: a floor of `1e-9` near
the origin, growing with the coordinate ULP far from it (64 ULPs of the
largest coordinate, about 1e-7 m at southern-UTM northings). Cross products
are never compared to a bare constant — a cross product is gap times edge
length, so each orientation test weighs it against the tolerance times the
relevant edge length. This keeps a rotated UTM ring judged by the same
physical standard as a ring at the origin: rotation and roundtrip noise (a
few ULPs) is tolerated everywhere, while a genuine bend or incursion of
micrometres still registers. Compliance checks use a tolerance of `1e-6`, so
a value exactly at its limit counts as compliant.

Shoelace products are computed on coordinates shifted by the first vertex, so
area stays accurate for rings far from the origin (a UTM parcel near
(668000, 4542000) would otherwise lose centimetres to cancellation).

Floor counts are computed with `floor(numerator / denominator)` after snapping
quotients that are within `1e-9` of an integer up to that integer. Zoning
numbers are entered as decimals but stored as binary floats, so an
 exactly-divisible ratio such as `12.6 / 4.2` or `0.3 / 0.1` can land a hair
below the integer; without the snap a legal storey would be lost. The tolerance
is one part per billion of a storey, far below any construction tolerance, so a
genuinely over-limit ratio (for example `2.999` floors) is still floored down.

Axis-aligned rectangle detection in the generators matches corners with a
`1e-6` tolerance rather than exact float equality, because the mitered offset
can land two corners a hair apart on a shared axis (for example `4.9` versus
`4.899999999999999`) and a CRS roundtrip can skew a corner by a few
coordinate ULPs. The detector does not return the outer bounding box, which
would overhang the real envelope by that skew: each side is clamped to the
vertices matched on it, producing a conservative inscribed rectangle whose
containment is verified against the real ring before any block is placed,
and slab/tower footprints are capped by the inscribed area. A skewed
quadrilateral that fails verification yields no rectangle and the family
falls back to the `maximum-envelope` reference.

The buildable envelope is the exact intersection of the per-edge offset
half-planes. When no offset edge is eliminated this equals the mitered offset
and is returned verbatim; when an edge is eliminated (a setback that eats a
whole side, or one past half a dimension) the mitered vertices fall outside
the half-planes and the intersection is computed by convex clipping instead.
An empty intersection is an error, not a phantom envelope.

## Generation and comparison

1. Validate the parcel against I1.
2. Compute the buildable envelope from the setbacks.
3. Generate the family. `maximum-envelope` is the reference box; `slab`
   maximises coverage; `tower` maximises height. `slab` and `tower` are
   produced only for an axis-aligned rectangular envelope. All three rules
   bind every member. The slab footprint is capped by TAKS, by the envelope
   and by the FAR budget itself, and its storeys by Hmaks. The tower takes
   the Hmaks storey count and a continuous footprint bounded by the FAR share
   of one floor, TAKS and the envelope. On a multipart envelope the GFA
   budget is divided between the parts in proportion to footprint, never
   granted to each part in full. A member that cannot be generated under the
   rules (for example a tower when `hmaks` is below one floor) is omitted
   rather than failing the whole family; `maximum-envelope` is always present.
4. Check every massing against I2 through I5. A failing massing is reported,
   never silently patched.
5. Compare any two reports with the binding constraint named.

## Coordinate systems

The engine is planar and works in local metres. It does no reprojection and
accepts no curved rings. The planar JSON document declares its frame; RFC 7946
GeoJSON is emitted only through a real CRS transform. A declared `srid` is
verified when the scenario loads and must be a projected metre CRS: both
horizontal axes must be metres, and a compound projected+vertical CRS (for
example `EPSG:32635+5773` or `EPSG:7405`) is refused. A transform that fails
or returns non-finite coordinates is refused with a clean error before any
output is written. See `ADR/0002-coordinate-systems.md`.

## Limitations

- Concavity. The v1 setback offset supports convex exterior rings only. A
  non-convex parcel raises an error that tells the caller to split it into
  convex pieces and run each piece.
- Holes. Parcel rings are exteriors only; holes are a non-goal in v1.
- Multi-ring parcels. Several exterior rings are supported and are emitted as
  an RFC 7946 `MultiPolygon`, never as a polygon with holes. Exterior rings
  must not share interior area; rings that touch at vertices or along a
  shared edge are accepted.
- Typologies. `slab` and `tower` need an axis-aligned rectangular envelope; for
  other convex envelopes the family contains only `maximum-envelope`. A
  typology that cannot be generated under the rules is omitted from the family.

## Prior art

The behavior reimplements published zoning arithmetic. No source was copied
from any of these projects; each contributed a convention that a reader can
trace.

- `parcelform` v0.2.0 on PyPI, Yusuf Eminoğlu (geophilo), source at
  `gitlab.com/geophilo1/parcelform_sdk`. It contributes the buildable-envelope
  method and the rule that a setback envelope which splits raises an error
  instead of returning a guess. Its name is the reason this project is not
  called ParcelForm.
- `wmgarchitect/parcel-logic` (GitHub, MIT). Turkish zoning as executable code;
  fixes the governing numbers as KAKS (FAR), TAKS (coverage) and Hmaks
  (height), and notes that the three numbers underdetermine form.
- `trongtintr/UrbGEN` (GitHub, MIT). Generative urban design under BCR, FAR,
  height, orientation and typology constraints.
- `geophilo1/planx_urban_procedural_3d` (GitLab). Contributes the
  binding-constraint ratio `max(coverage/taks, far/kaks, height/hmaks)`.

The arithmetic itself is zoning math, not copyrightable expression. Shoelace
area, inward offsetting and the load ratios are published, cited results.

## Hand-checkable example

Synthetic data only. Parcel P is the axis-aligned rectangle (0,0), (30,0),
(30,50), (0,50) with area 1500 m². TAKS 0.40, KAKS 2.00, Hmaks 21 m, floor
height 3.5 m, uniform 5 m setback.

The envelope is the inset rectangle (5,5), (25,5), (25,45), (5,45): width 20 m,
depth 40 m, area 800 m². Max footprint is 0.40 × 1500 = 600 m². Max GFA is
2.00 × 1500 = 3000 m². Max floors is floor(21 / 3.5) = 6.

Massing A, the slab, fills 20 × 30 = 600 m², floors floor(3000 / 600) = 5,
height 17.5 m, GFA 3000 m². Massing B, the tower, fills 20 × 25 = 500 m², six
floors reach 21 m, GFA 3000 m². Both are compliant. A spends coverage; B spends
height. The three numbers underdetermine form, and the comparison makes that
explicit.
