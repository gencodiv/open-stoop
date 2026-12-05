# ADR-0003: Name the project Open Stoop

**Status:** accepted
**Date:** 2026-12-05
**Supersedes:** ADR-0001

## Context

The engine was first named ParcelMassing, because the working title ParcelForm
collided with an existing PyPI package. The repository owner has since named
the project Open Stoop, and the GitHub repository is `gencodiv/open-stoop`. The
package, the CLI command and the document format tokens still carried the old
name.

## Verified finding

Neither name is registered on PyPI. `https://pypi.org/pypi/open-stoop/json` and
`https://pypi.org/pypi/parcelmassing/json` both returned 404 on 2026-12-05, so
the `open-stoop` distribution name is free and nothing published carries the
old name.

## Decision

The human-facing project is Open Stoop. The distribution is `open-stoop`, the
import package is `open_stoop`, and the CLI command is `open-stoop`. The
document format tokens follow the distribution name: `open-stoop-scenario`,
`open-stoop-envelope` and `open-stoop-result`. The base exception is
`OpenStoopError`.

The GitHub repository name is not part of this decision and is not renamed
again.

## Consequences

Every public surface uses the new name. The geometry, the zoning arithmetic and
the numbers are unchanged. A scenario written against the old name must change
its `format` token to `open-stoop-scenario`, and no released version carries
the old token, so there is no compatibility path to keep. ADR-0001 stays in the
repository as the record of the earlier decision.
