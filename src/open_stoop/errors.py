"""Domain exceptions raised by Open Stoop."""


class OpenStoopError(Exception):
    """Base class for every Open Stoop error."""


class ParcelValidationError(OpenStoopError):
    """The parcel failed invariant I1 (valid parcel)."""


class EnvelopeError(OpenStoopError):
    """The setback envelope could not be computed.

    Raised when a setback is larger than the parcel, splits a non-convex
    parcel, or is applied to a shape the v1 engine does not support.
    """


class InfeasibleError(OpenStoopError):
    """A requested massing cannot be generated under the given rules."""


class FormatError(OpenStoopError):
    """A coordinate-format request is invalid.

    For example, asking for RFC 7946 GeoJSON without a projected CRS that
    would make the transform real.
    """
