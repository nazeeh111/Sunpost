# How much misalignment can the code tolerate?

For [The lighthouse](duplex.md) the following numerical bracket answers one
narrow question. Keep the gap, tilt, solar directions, aperture widths, rear
tiles and photometry fixed. Let one ideal lattice move rigidly relative to
the other by $(x,y)$ mm. How large a square $|x|,|y|\le d$ still guarantees
at most 10% direct error for **every** input history at every center?

* **52 µm per axis works** under the full-bandwidth intensity approximation.
  The smallest calculated lower estimate of direct hit after allowing for
  interpolation is 0.900873. The corresponding conservative ratio over
  all appointments is at least 4.32 at the direct preset.
* **54 µm per axis can fail** on the same model. Shift by $(+0.054,+0.054)$
  mm at event 8, the first Lisbon frame. A specific binary history delivers
  0.899222 instead of one. The [record](../studies/registration.json) includes
  that history, sky bit first, in the counterexample. A test recomputes
  the failure from the actual signed layout.
* [Postmarks](../studies/registration-clock.json) trades away that margin.
  The analogous direct bracket is **12–14 µm**. Event 9 can fail at
  $(+0.014,-0.014)$ mm. The conservative contrast test for arbitrary
  artwork does not clear its threshold even at zero offset. The specific
  printed clock has its own measured-in-simulation class contrast.

These estimates concern the analytic model in [optics.md](optics.md).
The continuum argument below bounds the space **between** numerical
samples. Its evaluation uses ordinary floating point. There is no
interval-arithmetic bound on library functions and no physical alignment
warranty. The 54 µm failure margin is small enough that a change of optical
model could move it. The [whole-build trials](validation.md) address a
different question under simultaneous perturbations.

## A finite Fourier series covers all shifts

For event $i$ let $C$ contain just the positive tiles labeled $+i$. For an
exclusive code these are all its owned tiles. For the paired code this
choice drops any additional helpful light coming from the other groups.
Let $P(x,y)$ be the total fraction of light landing in $C$ after the shift.
The power is nonnegative. A requested white gets at least $P$ and a requested
black gets at most $1-P$. The analysis can therefore operate on one
indicator stencil per event, independently of the number of possible movies.

In the square aperture transfer, the two copies of a pupil must overlap
on **both axes** for a nonzero coefficient. For spatial frequency $f$ this
requires $|\lambda(B f)_j|<a$ on each axis. The smallest singular value of
$B=z(I+qq^\mathsf{T})/\mu$ is at least the gap $z$. Consequently the
nonzero Fourier indices $k=p f$ lie in the disk

$$
\|k\|_2 < \sqrt{2}\, a p /(\lambda_{\min} z).
$$

This cutoff is for the quadratic-phase, incoherent-pupil model. A coherent
periodic field with a sharp edge has no such finite series of field
amplitudes. For the paired design a 780 × 780 harmonic grid covers the
whole support of this **intensity** model. The usual production solver uses
a smaller cutoff. This calculation keeps all supported terms, with no
assembly averaging, and checks the center against a high-cutoff tile integral.

Multiply the intensity coefficients by the normalized discrete Fourier
sum over tile centers in $C$, with the appropriate signs for sampling
and translation. This gives complex numbers $c_k$ such that

$$
P(x,y)=\operatorname{Re}\sum_k c_k\exp[-2\pi\,\mathrm{i}(k_x x+k_y y)/p].
$$

Uniformly over translation the pure second derivatives are bounded by

$$
D_x=\sum_k|c_k|(2\pi k_x/p)^2,\qquad
D_y=\sum_k|c_k|(2\pi k_y/p)^2 .
$$

On a rectangular cell of side $h$, one-dimensional linear interpolation
has error at most $h^2 D_x/8$ along the first axis. Interpolating in the
second axis is a convex combination of such results and adds at most
$h^2 D_y/8$. Thus the least of the four corner values minus
$h^2(D_x+D_y)/8$ is a lower bound throughout the cell. No mixed derivative
is needed. The evaluated residuals with $h=0.002$ mm are below 0.000074 on
all 21 Lighthouse events.

For a ratio bound, use the lowest allowed area and signal on white, and the
greatest allowed area and leakage on black. These area endpoints are
$722/2704$ and $1982/2704$ for the paired code. The clock test conservatively
uses zero and one. A negative result from this sufficient ratio test can be
inconclusive. A failure of the **direct** upper endpoint is instead demonstrated
by evaluating a complete binary word, including every complementary group,
at a single offset.

## Reproduce

```sh
python tools/registration.py editions/duplex --out alignment.json
python tools/registration.py editions/postmarks --out clock-alignment.json
python -m pytest -q tests/test_duplex.py
```

A grid spacing in mm can be supplied with `--step`. `--steps` sets the
number of intervals from zero to the tested limit. The script restricts
the displacement to the supported field. The finite array, light after the
rear plane, rotating sheets, scale drift and varying tilt are outside the
continuum argument. Register at several corners and check the actual
scattering surface before using an estimate to design an experiment.

## Measure the alignment on the plate

The [alternative print pair](../alignment/film-pair.pdf) uses the **same**
front, gap and image as The lighthouse. The surplus rows of front apertures
already illuminate the border at normal incidence. Adding eight pairs of
split windows in the unused rear border turns those pupils into an alignment
instrument. Use this rear sheet in place of the ordinary one. During normal
playback an opaque surround must cover the added border openings.

[Map of the windows](../alignment/guide.svg) ·
[Assembly and blank readings](../alignment/BUILD.md) ·
[Measurement coordinates](../alignment/gauge.json)

Four pairs read horizontal offset and four read vertical offset at different
locations. One opening in each pair passes the right side of a spot, the
other the left. Rotate that construction for the second axis. Two adjacent
pupils sample the same nominal response. Integrate light over a square one
pitch wide at each pupil. The usual [knife-edge measurement](https://www.rp-photonics.com/beam_profilers.html)
uses the change of integrated power across an edge. Here both halves are
available simultaneously in neighboring periods.

For background-subtracted signals $L_+$ and $L_-$, the estimator uses
$(L_+-L_-)/(L_++L_-)$. A common multiplicative change in illumination
cancels. Unequal gain, a partial shadow or a spatially varying diffuser
can bias the estimate. A single perpendicular test also cannot distinguish
a common pointing bias from translation. At the 13.185 mm gap an angular
error of 0.02° mimics about 4.6 µm of lateral translation. A calibrated
beam direction is essential.

### Invert one pair

Integrating over one whole pitch along the edge cancels harmonics in that
axis. Write $G_k$ for the remaining one-dimensional pupil and disk transfer
at frequency $k/p$ under normal incidence. For an opening that occupies
fraction $m$ of a pitch with center $c$ and a shift $s$ toward the open side,
the admitted direct fraction is

$$
T(s)=m+2\sum_{k=1}^{k_{\max}}G_k m\,\operatorname{sinc}(k m)
               \cos(2\pi k(c-s)/p).
$$

The ideal half cell has $m=1/2$ and $c=p/4$. The three outside edges extend
slightly beyond the reading square, so a small uniform edge bias acts at
the central knife. The [estimator](../src/sunpost/gauge.py) includes both
sheets' black leakage and checks that the resulting differential signal is
monotone over the proposed capture interval. The inverse interpolates 1,025
samples over ±42% of aperture width, or ±142.8 µm on this design. Coarse
fiducial registration must come first. A periodic mask admits large offsets
that can be mistaken for a small one.

At pair center $(x,y)$ relative to the center of the plate, a small isotropic
scale mismatch $s$, twist $\theta$ in radians and translation $(d_x,d_y)$
predict displacements

$$
u=d_x+s x-\theta y,\qquad v=d_y+\theta x+s y .
$$

Use all eight split readings in a four-parameter least-squares fit. Only
the rigid terms have a direct correction. Scale mismatch, thickness errors
and field mounting error remain. The [file audit](../studies/gauge-check.json)
confirmed all 3,893,760 active PDF tiles are unchanged. It measured the
largest added window discrepancy below 0.000049 mm in PDF coordinate units.
That is file precision, **not** printer capability.

### A paired virtual experiment

We froze all 256 original assembly draws before simulating a corrective
step. A [second implementation](../tools/gauge_trials.py) computes intensities
with real-space Fresnel slit integrals, a projected circular source and
neighboring slit copies. It uses a different forward calculation from the
inverse's Fourier table. The largest normalized pair difference between
the refined slit integral and Fourier prediction was under 0.000059 over
three selected pupil, spacing and edge settings, each with 57 offsets.

The commissioning simulation uses a nominal 0.25° source radius. It draws a
0.02° standard deviation in test-beam direction on each axis, relative gain
errors of 1% and independent 2 µm position errors at each mark. The estimator
sees only the sixteen readings and the nominal model. It rounds its corrective
translation to the nearest 5 µm on each axis and its rotation to the nearest
0.002°. It gets one adjustment. The same ten-parameter assembly model then
scores the whole movie again. Failing fits are retained without a correction.

| Result | Before | After |
|---|---:|---:|
| Median translation magnitude | 43.44 µm | 5.99 µm |
| 95th percentile translation | 84.53 µm | 13.11 µm |
| Median absolute relative twist | 0.00715° | 0.00061° |
| Pass both class targets | 209 / 256 | 248 / 256 |
| Every binary pixel correct | 256 / 256 | 256 / 256 |

The adjustment recovered 42 failures and introduced three. No fit was
rejected. It is possible to correct a displacement that had accidentally
cancelled an unrelated mounting error. [All paired outcomes](../studies/gauge-trials.json)
record input errors, sensor readings, fitted values and final results.
The mounting fixture, reading precision, screen and processing assumptions
need physical testing. The model still ignores space-dependent reflections,
unmodeled beam gradients, bending during lock and blur across the gauge.

### Reproduce or inspect the fixture

```sh
sunpost gauge editions/duplex -o my-gauge
sunpost align editions/duplex studies/gauge-synthetic.csv
python tools/check_gauge.py editions/duplex my-gauge --sample example.csv --out gauge-check.json
python tools/gauge_trials.py editions/duplex studies/assembly/duplex.json --out changes.json
```

The [example CSV](../studies/gauge-synthetic.csv) is **synthetic**.
The imposed front shift was +43 and −34 µm with 0.013° rotation and
85 parts per million scale error. The reducer returned +42.95 and −33.96 µm,
0.012986° and 84.87 parts per million. Only after measuring a real device
should a correction be considered for that device. Observe only a fixed
diffuser with the prescribed test illumination. These sheets cannot protect
eyes or cameras from direct sunlight.
