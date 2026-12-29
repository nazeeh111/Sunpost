# A second rear print for synchronized playback

[Open the editor](../synchronized/Studio.html) · [Run the simulator](../synchronized/plate/viewer.html) · [Inspect the two positives](../synchronized/plate/fabrication/film-pair.pdf) · [See the assembly](../synchronized/plate/fabrication/BUILD.md)

**Use this version to keep the three stories in step.** It has the same
front film, spacer, mounting angles, input pictures and schedule as
[the first paired film](duplex.md). The rear encoder has 180 changed
labels among 2,704. These changes flip 149,376 of 3,893,760 physical tiles
in the supplied artwork. Every pixel still has exactly the same clear
area for the same overcast bit. Arbitrary sunny artwork can be substituted.

Each interval lasts twelve minutes. Imagine a conventional dissolve where
the fraction of the second picture follows the same curve in every city.
The **synchronized print** stays within an absolute error of **0.089411**
of one such curve for every binary artwork, every instant during the
18 transitions and every rigid registration displacement inside
$[-0.010,0.010]^2$ mm. The bound allows different displacements on
different copies. The complete view is a simulated direct-light response.
See [the assumptions and proof of the interpolation rule](fades.md).
Printing, scattering, color, weather and perception remain unverified.

## What changed?

The original paired film protected persistent light between appointments.
Its encoder allocated the extra tiles to whichever endpoint received more
light from them during training. A neighboring scene could therefore
arrive at different times on two copies.

A counterexample is small. Print [these three words](../studies/fade-witness.json)
as three source pixels. For two of them, one reading in Lisbon and one
in Dakar should add to one at the same phase. Their shortfall forces a
common timing error of at least 0.099484 on the aligned design. Repeating
that test after a front shift of **5 µm left** gives at least 0.100448.
With 10 µm left the obstruction is 0.101459. These are lower bounds on
the old print. They do not limit the replacement encoder.

The [sensitivity test](../studies/fade-challenge.json) repeats the same
three histories with a different ephemeris, an alternate solar profile,
twelve translations and independent coherent propagation. Under the
high-resolution coherent run with 100 rays per wavelength, the shared
obstruction for these aligned pixels is 0.098021. Changing spatial
resolution matters more here than changing the last angular quadrature.
These three examples cannot establish a global timing guarantee under
that second wave model.

| Quantity | First paired print | Synchronized print |
|---|---:|---:|
| Independently selectable source bits | 31,680 | 31,680 |
| Positive and inverse tile groups, by area | 722 each | 722 each |
| Remaining tiles for the sky bit | 1,260 | 1,260 |
| Worst nominal sun ratio, any artwork | 5.7167 | 5.5933 |
| Worst averaged sun ratio, any artwork | 4.7976 | 4.6393 |
| Worst overcast ratio, any artwork | 1.98237 | 1.98240 |
| Minimum nominal sun ratio, supplied artwork, class averages | 8.96 | 8.37 |
| Common fade error, aligned, sampled | 9.95% | 7.79% |
| Common fade error, five registrations, sampled | 14.28% | 8.36% |

The last two rows use a 40-subdivision independent evaluation at a
threefold frequency cutoff. Both use the exact signed-group minima on
that grid, conservatively rounded. Five registrations means the center
and four corners of the ±10 µm square. The [comparison](../synchronized/design/comparison.json)
also reports corresponding values using just the two positive groups.
Do not substitute these sample statistics for a continuous bound.

## How to assign the tiles

Choose a common monotone fade and a binary assignment simultaneously.
Let $A,B$ denote the mass on the two positive groups and $f$ the new
picture fraction at a particular phase. At every sampled displacement
and exposure require

$$
A+f\ge1-e,\qquad B+1-f\ge1-e,\qquad A+B\ge1-e .
$$

The third condition protects a pixel that stays white. Complementary
transmission protects a pixel that stays black. At the two endpoints
the single corresponding positive group suffices. At each phase the
same scalar $f$ applies to all 18 transitions and five registration
conditions. The unknowns appear linearly. Require a tile to have at
most one positive owner. Interior fade controls are continuous and
nondecreasing between zero and one.

The [design solver](../tools/synchronize.py) fixes obvious primary tiles,
restricts weak address candidates, drops small nonnegative coefficients
and penalizes every tile used, favoring those with high optical response.
It searches on 16 equal subdivisions, five translations and the
twofold optical cutoff. It also requires at least 0.915 mass per primary
group on the assembly-averaged rows. This is a mixed integer search over
a restricted family. The recorded incumbent at $e=0.082$ had 871 primary
tiles. The solver hit its time limit. **No optimality claim is made.**
The [saved starting assignment](../synchronized/design/seed.json)
makes the remaining steps deterministic on the tested runtime.

1. Recompute all constraints without dropping small coefficients.
2. For each positive tile find the largest fraction of available slack
   its removal would consume over the sampled rows. Remove the least
   expensive eligible tile, then recompute the available slack.
   The pruning limits are 0.087 error and 0.91 average-group mass.
   These steps retained 706 primary tiles.
3. Use the spare 16 tiles to strengthen the weakest assembly-averaged
   group one at a time. This keeps the positive count equal to the first
   design. Allocate one complement per positive tile by minimum-cost
   matching with the same distance and leakage costs as the first design.
4. Rebuild the [actual masks](../synchronized/plate/fabrication), recompute
   signed extrema, check the sky field and retest motion on a denser grid.
   The 40-subdivision check includes endpoints used for fitting. It also
   includes many intermediate positions outside the original fit.

## A bound between knots and between alignment settings

Use the [time interpolation calculation](fades.md) on each positive group
and their union. There are 120 subdivisions of each interval, with a knot
every six seconds. At a knot sum the retained series on a 3 × 3 registration
grid at −10, 0 and +10 µm along each axis. For a retained coefficient $c_k$
with optical amplitude $A_k$ at spatial frequency $k$, the second spatial
derivatives are bounded by the amplitude times the squared angular
spatial frequencies. Thus a simultaneous error allowance for bilinear
interpolation at spacing $h_s$ is

$$
\frac{h_s^2}{8}\sum_k |c_k A_k|(2\pi |k|)^2.
$$

Apply linear interpolation in each axis in turn. Both interpolants are
convex combinations, so their maximum errors add. The implementation
uses the slightly larger time curvature divided by the squared maximum
spot speed. This bounds the same quantity with a nonnegative extra term.
Take the smallest of the nine knot values, then subtract the spatial
allowance. The temporal error applies at **any fixed translation** since
the added phase has unit magnitude and is time independent. It can
therefore be charged uniformly throughout the box. The argument needs
no interpolation of the minimizing words.

The largest separate allowances across the 18 transitions are 0.002486
for spatial interpolation, 0.000868 for time curvature, 0.000504 for the
time-varying optical shape and 0.000317 for omitted harmonics. The weakest
union lower bound is 0.910589 at the 63rd six-second step after event 20.
That persistent pixel constraint also sets the calculated shared fade
budget. [Envelope](../synchronized/checks/envelope.json) ·
[Timing curve and 15,386 Rattle checks](../synchronized/checks/fade.json)

A short approximation uses **six control points**. Every 144 seconds
set the new frame fraction to 0, 0.049, 0.278, 0.701, 0.948 and 1,
interpolating linearly. This particular recipe gives a looser 0.0998837
bound in the same box. The [integer replay](../synchronized/checks/short.json)
has 13,312 records. Use the longer curve for the
[geographic extension](latitude.md).

## Checks on finished files

* The [film audit](../synchronized/checks/print.json) verifies both formats,
  unchanged hardware, the identical timing plan, equal clear area at each
  pixel, browser calculation under Node and the downloaded files. The
  [Rattle receipt](../synchronized/plate/rattle.json) records a further
  1,717,718 comparison records for the new rear print.
* The [coherent wave test](../synchronized/checks/coherent.json) used
  the same entrance fields as the first paired print. All 30,240 binary
  pixels at the scheduled centers passed the threshold. The largest
  response change was 0.01001 and its refined value at event 21 was
  0.00499. These figures check the supplied artwork at the centers.
* The [editor test](../synchronized/checks/studio.json) recovers the unedited
  rear SVG exactly. A 7,455-bit edit changed 917,650 physical tiles.
  A fresh Python build from the exported input files produced the same
  changed print. The [control test](../synchronized/checks/controls.json)
  uses mocked handlers. It does not verify browser layout or dialogs.
* A separate [alignment print](../synchronized/alignment/BUILD.md)
  adds 16 border windows. The [window audit](../synchronized/checks/gauge.json)
  reads all 3,893,760 active tiles back without a difference. Both versions
  can use the [viewing shade](hood.md).

## Which film to build

**For a first Lighthouse assembly choose the original paired print.**
The synchronized design is useful when alignment and orientation are
closely controlled and the match between dissolves matters. It is also the
design covered by the [latitude study](latitude.md).

The [paired test](../synchronized/checks/builds.json) applied the same 256
hypothetical builds to the two films. The gauge readings are simulated
separately from the image and are unchanged by the rear artwork. Both
designs recovered all 30,240 binary values in every trial before and
after adjustment. The stricter pass test requires at most 10% error on
each direct class mean, and at least 4 to 1 bright-to-dark mean contrast,
at every center.

| Paired print | Before centering | After one adjustment | Recovered | Lost |
|---|---:|---:|---:|---:|
| First | 209 / 256 | 248 / 256 | 42 | 3 |
| Synchronized | 172 / 256 | 227 / 256 | 64 | 9 |

Every synchronized pass was also a pass for the first film in the
corresponding set. The gap comes from the wider mix of build errors,
including rotation, gap, edge and pointing terms. The time bound only
varies rigid translation. Neither number is a measured production yield.

## Reproduce the design

Use the [compiler setup](usage.md). The first command verifies the
starting assignment, repeats the pruning, rebuilds the pairing and
rechecks the denser grid. Omit `--seed` to try another limited search.
For just the production calculation use the existing
`synchronized/design/mapping.json` with the second and third commands.

```sh
python tools/synchronize.py editions/duplex --seed synchronized/design/seed.json --out search-again
sunpost compile examples/duplex.json -o plain
sunpost duplex plain examples/frames/beacon.png --minimum 1.85 \
  --mapping synchronized/design/mapping.json -o pair
sunpost studio pair -o edited-studio.html
sunpost gauge pair -o corrected-films
python tools/check_variant.py editions/duplex pair synchronized/design/mapping.json \
  --out print-check.json
python tools/fade_bound.py pair --divisions 120 --retain 54000 --box-mm .010 --out square.json
python tools/check_fade.py pair square.json --out square-check.json
python tools/fade_recipe.py pair square.json --out short-curve.json
python tools/wave_survey.py synchronized --only plate --cache wave-cache --out wave-tests
python tools/paired_trials.py editions/duplex synchronized/plate --cache paired-cache --out builds.json
```

For the verified comparison stream add `--rattle verification/sunpost-check`
to `sunpost duplex`, `check_variant.py`, `check_fade.py` and `fade_recipe.py`
on a compatible system after verifying the executable. The film audit
compares a new replay with the receipt saved when the film was compiled.
See [trust and replay](proof.md).
