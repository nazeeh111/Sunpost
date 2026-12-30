# Technical decisions after review

This is a record of corrections and the tests that support them.
The first three independent, limited reviews examined the optical assumptions,
capacity argument and one-minute proof. The reviews used separate
snapshots. Later corrections and extensions were checked in the implementation
and with separate numerical methods. This record is not external peer review.
No experimental validation has been performed.

## Optical model and drawings

| Finding | Decision and evidence |
|---|---|
| A thick backing between the code and diffuser can move light into adjacent pixels. | Define the predicted signal at the ink. Prefer direct coating. The [film guide](../editions/duplex/fabrication/BUILD.md) imposes a 25 µm support target for the examples. The [receptor study](../studies/receiver.json) compares fixed pixel apertures at several separations. The largest fine-grid change at 25 µm is 0.0185 of full scale on Postmarks. |
| The pointing prior and a real rotation about the mounting axes have different covariances. | Keep the wider tangent-plane model for design and use physical rotations in the build test. Both choices are named in [the model](../docs/optics.md). [The covariance check](../tools/tolerance_check.py) compares the linearizations with small numerical rotations on and off axis. |
| A rendering transform could change a film without changing its rectangle coordinates. | Reject unrecognized SVG structure, attributes, transforms, overrides and dimensions. Rebuild the entire raster and compare the canonical artwork. [Adverse cases](../tests/test_print.py) include translations and fill changes. A [separate parser](../tools/check_artifacts.py) inspects the exported PDF. |
| Changing the spatial and angular grid at once hides which error changed. | [The wave survey](../tools/wave_survey.py) changes one resolution at a time at the initially worst event of each design. The [sky refinement](../studies/tolerance-check.json) records the illumination, quadrature and maximum difference. |
| The reference file and optical inputs were unavailable to the reviewers. | The [reproduction procedure](../docs/original.md) identifies the original file by digest and separates the capture from the second renderer. The original file remains a separate input. The supplied new films have independent [readback records](../studies/artifact-checks.json). |

## Capacity

* **Threshold arithmetic.** Using a floating tolerance at a capacity
  boundary can admit a mathematically impossible word. For the two-row
  example with diagonal $7/8-2^{-35}$ and error $1/8$, the answer must
  be one. Exactly at $7/8$ it must be two. The [implementation](../src/sunpost/capacity.py)
  normalizes the binary64 input as a dyadic ratio. [Regression tests](../tests/test_capacity.py)
  also test adjacent floating-point values and compare small instances
  with exhaustive enumeration.
* **Nested grids.** A feasible time subset remains feasible in a finer
  grid containing exactly the same rows. The [inherited owner replay](../studies/nested.json)
  closes two earlier intervals and raises the one-minute construction to
  27. [The finite proof](../docs/grid-proof.md) then closes the one-minute
  upper bound at 27 as well.
* **Rounded comparisons.** The executable compares the raw integer
  records at 90% owner mass and 10% error. [Python separately enforces](../tools/check_capacity.py)
  the corrected margins of 90.11% and 12.71%. See the
  [recorded comparison](../studies/capacity-check.json).
* **Construction identity.** Verify that the label vector in
  [the compiler input](../examples/owners.json) is identical to the
  lower-bound vector. Compare the 27 ordered site/time assignments,
  physical plan, extracted masks, numerical matrices and checker identity.
  [The checker](../tools/check_frontier.py) can require exact agreement
  at the threefold cutoff. The [receipt](../studies/frontier-check.json)
  identifies each matrix.
* **Scope.** The proof depends on the binary-tile assumption. The
  independent reviewer also found fractional solutions on cases that
  required branching. The argument makes no claim of fractional optimality,
  universal frame count or precision beyond the tested matrices.

## Meridian and the calibration strip

Two subsequent reviews examined the channel count and optical model,
including whether the geometric result supports the stated light and
print claims. The results and checks below apply to version 0.2.

| Finding | Decision and evidence |
|---|---|
| Equal incident lux alone cannot bound diffuse power in a cell. Spatially varying directional mixtures can concentrate light. | Require the same incident radiance for each direction and wavelength over the face, or a separate upper bound on stray flux. Apply the same assumption to the direct beam. The [derivation](../docs/meridian-theory.md) specifies the optical constants. The 3∶1 test at 2,000 diffuse lux passes at 3.40 viewer lux and fails at 3.41. |
| Solar directions and ray travel have opposite horizontal signs. | Use east, north, up for the vector to the Sun, and negate both horizontal components for propagation. The equinox and reflection checks exercise both hemispheres. |
| An earlier default covered a narrower band, with a weaker elevation test. | The code and declaration now use 31.5°–37.5°, all seasonal declinations, and a 20° minimum after the angular expansion. A high-latitude annual control fails. |
| A constant-success program could imitate a successful integer run. | Append fixed positive controls and six rejections. Report execution separately from a generated question stream. A test substitutes a constant-success program and requires its rejection. |
| A rescaled film PDF with a refreshed manifest could escape an SVG-only audit. | Compare a reproducible PDF, read each physical polygon independently and test a rescaled page with a refreshed inventory. The [reader](../tools/meridian_print.py) reconstructs 1,800 and 1,980 bits on the two versions. |
| Whole-second calendar output cannot represent arbitrary fractional instants. | Restrict calendar export to positive-duration windows and round inward. Preserve exact single instants in the table. Test a spring time change and a Pacific date-line location. |

The [regression suite](../tests/test_meridian.py) includes the synthetic
photographs and error controls. The quadratic optical calculation has no
uniform error estimate relative to the full wave equation. The separate
wave runs are sampled corroboration. The camera decoder assumes a common
linear response and known cell-error bounds.

## Route scheduling and physical support

A separate pair of independent, limited reviews examined the finite
scheduling algorithm, periodic entrance array, transfer claim and solar
stop. They used pinned source and evidence. Follow-up implementations,
including the whole-year interval search, were checked against controls
and independent calculations. The following items changed the release.

| Finding | Decision and evidence |
|---|---|
| Unguarded appointments before 06:00 or after 18:00 were incorrectly discarded even under polar daylight. | Bound sine and cosine using quadrant reflection and all contained extrema. Both solvers accept the 89.5° N, June 21, 05:50 solar example with zero movement. Only the optional guard retains the explicit daytime domain. |
| One skipped transit could abort the whole season or transfer year. | An invalid date excludes intervals containing it. For Apia around December 28, 2011, a one-day radius survives. The transfer scan lists December 30 as unavailable. An explicitly mandatory missing date remains an error. |
| A single dark station could receive a misleading geometric diagnosis. | Test light admission before attributing failure to guard packing. The zero-direct control now reports light and tests a different, explicitly labeled illumination proposal. |
| A translated footprint could straddle an image boundary. | The solver locates a common gap in the occupied rows and columns. It reserves a blank tile on both sides, adjusts the finite aperture allowance and rechecks each printed support. The Daylight screen is intentionally displaced 1.8 mm north. |
| Light can enter a bare slab edge and bypass the fins. | At hour angle 60° in the Amman example, the unsealed control permits about 90 mm of horizontal travel over 40 mm depth, enough to reach the first column. Each Route kit now includes two edge templates, four opaque wraps in assembly and an explicit side-light test. [Build steps](../routes/daylight/BUILD.md) |
| The standalone kit did not label the illumination units or inequality directions. | The local and browser kits specify minima, maxima, spatial uniformity, screen and material assumptions. A job with no contrast requirement has a separate warning. |
| Initial transfer replay only tested the film addresses and timing. | The [extended check](../tools/transfer_study.py) also reads the wall geometry and checks prescribed contrast from reference incidence. It tests every minute of 134 transferred days and detects excessively tall walls, insufficiently tall walls and bright ambient conditions. |

[Route controls](../tests/test_routes.py) compare the retiming solver with
exhaustive enumeration. The [calendar checks](../tests/test_calendar_fit.py)
compare the longest-run procedure with exhaustive short calendars and
reject an incomplete exclusion list. The [offline comparison](../tools/field_compare.cjs)
tests the delivered four examples, clock and aperture geometry and
transferred dates. The browser interface itself was exercised with
simulated elements and canvas rendering. A visual browser session and
physical trials remain unverified.

## What to build first

Start with [Air and water](../editions/postcard/fabrication/BUILD.md) if
the goal is a physical trial. Print the calibration controls at the same
time. For the three-city film the first [paired design](../docs/duplex.md)
tolerated combined assembly errors better at frame centers. Choose the
[synchronized version](../docs/synchrony.md) for its continuous timing
and [latitude analysis](../docs/latitude.md) with tighter alignment.
A physical counterexample, changed screen or new measured tolerances
should trigger a new optical fit before relying on those estimates.
