# Technical decisions after review

This is a record of corrections and the tests that support them.
Three independent, limited reviews examined the optical assumptions,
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

## What to build first

Start with [Air and water](../editions/postcard/fabrication/BUILD.md) if
the goal is a physical trial. Print the calibration controls at the same
time. For the three-city film the first [paired design](../docs/duplex.md)
tolerated combined assembly errors better at frame centers. Choose the
[synchronized version](../docs/synchrony.md) for its continuous timing
and [latitude analysis](../docs/latitude.md) with tighter alignment.
A physical counterexample, changed screen or new measured tolerances
should trigger a new optical fit before relying on those estimates.
