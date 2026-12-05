"""Domain exceptions raised by ParcelMassing."""


class ParcelMassingError(Exception):
    """Base class for every ParcelMassing error."""


class ParcelValidationError(ParcelMassingError):
    """The parcel failed invariant I1 (valid parcel)."""


class EnvelopeError(ParcelMassingError):
    """The setback envelope could not be computed.

    Raised when a setback is larger than the parcel, splits a non-convex
    parcel, or is applied to a shape the v1 engine does not support.
    """


class InfeasibleError(ParcelMassingError):
    """A requested massing cannot be generated under the given rules."""


class FormatError(ParcelMassingError):
    """A coordinate-format request is invalid.

    For example, asking for RFC 7946 GeoJSON without a projected CRS that
    would make the transform real.
    """
