# Does a dim solar rim undo the result?

We changed the solar calculation twice. First we replaced the entire
ephemeris with the [NREL Solar Position Algorithm](https://midcdmz.nlr.gov/spa/)
as implemented in [pvlib 0.13.1](https://github.com/pvlib/pvlib-python/blob/v0.13.1/pvlib/spa.py).
Then we replaced the uniform source with an approximation using two
observed solar intensity profiles. In both comparisons the same 27-position
codebook still worked and a different finite upper certificate still ruled
out a 28th independent position.

These are sensitivity tests. Both calculations retain the optical
approximation, plate, sites, minute grid, atmosphere, 69 second time
correction and direct-error definition of the [original proof](grid-proof.md).
No physical Sunpost prototype supplied the data.

## A measured source profile as an alternative input

At a fractional radial distance $r$ on the apparent disk let
$\mu=\sqrt{1-r^2}$. This is the local solar surface cosine, separate from
the plate incidence cosine used in [optics.md](optics.md).
[Neckel and Labs, Solar Physics 153 (1994), Table I on p. 98](https://articles.adsabs.harvard.edu/pdf/1994SoPh..153...91N#page=8)
report corrected continuum measurements as fifth-order polynomials of
$\mu$ normalized to unit center radiance. We use their 445.125 nm and
640.970 nm rows. Integrating the two polynomials reproduces their mean to
center ratios 0.7596 and 0.8290 to the printed precision.

Between those two wavelengths the comparison interpolates polynomial
coefficients **linearly**. That choice is ours. The resulting three
profiles at 460, 550 and 620 nm are proxies. They omit spectral lines,
local atmospheric scattering, sunspots and other structure. Each profile
is normalized by its disk integral before applying the original design's
spectral weights. The change isolates intensity distribution at the same
total incident illuminance.

For $I(r)=\sum_{j=0}^5 A_j(1-r^2)^{j/2}$ put $\nu_j=1+j/2$.
The disk mean relative to center is $D=\sum_j A_j/\nu_j$. To average a
sinusoidal optical transfer, integrate around the disk and use the
zeroth Bessel function $J_0$. Expanding it in powers of radius, integrating
each power with the beta integral and recombining gives

$$
T(x)=\frac{2}{D}\int_0^1 r I(r) J_0(xr)\,dr
=\frac1D\sum_{j=0}^{5} A_j \Gamma(\nu_j) (2/x)^{\nu_j} J_{\nu_j}(x).
$$

At $x=0$ take the continuous value one. The frequency argument includes the
same oblique solar ellipse as the main solver. Each wavelength has its own
multiplier. The [test script](../tools/solar_shape.py) checks the interpolated
transform against an independent 180-node integral over $\mu$ at 151
frequencies per band. Maximum disagreement is below $10^{-9}$.

## The input-only change limit moves slightly

For two translated copies of the **same radially decreasing** source,
the best discriminator compares their distances to the two centers.
Their equal-intensity boundary is the perpendicular bisector. The total
variation is exactly the mass of a central vertical strip in one disk,
with half-width $u$ equal to center separation divided by disk diameter.

Integrating vertically first, a term $(1-r^2)^{j/2}$ has marginal density
proportional to $(1-x^2)^{(j+1)/2}$. Substituting $t=x^2$ yields the
strip mass

$$
\operatorname{TV}(u)=
\frac1D\sum_{j=0}^{5}\frac{A_j}{\nu_j}
I_{u^2}\!\left(\tfrac12,\nu_j+\tfrac12\right),
$$

where $I_z(a,b)$ is the regularized incomplete beta function. The
same bisector works for all three bands, whose radial profiles are
monotone. Weight their strip masses by their fractional fluxes.

| Allowed absolute error per reading | Uniform, degrees | Darkened limb, degrees | Darkened limb, equinox solar minutes |
|---:|---:|---:|---:|
| 0% | 0.533 | 0.533 | 2.13 |
| 5% | 0.429 | 0.409 | 1.64 |
| 10% | 0.366 | 0.344 | 1.38 |
| 20% | 0.262 | 0.243 | 0.97 |

The dim rim makes overlap less costly at nonzero error. These numbers use
a 0.533° disk. They are necessary angular spacings for a bounded normalized
direct response. They say nothing about whether a specific aperture
can separate the two images.

## Replay the printed designs

All ten films, including the grayscale study, still passed their nominal
quality criteria across the 177 scheduled exposures under the two
alternative calculations. Several editions share the same schedule.
The outputs retained every target bit in the nine binary designs.
The maximum direct change over the tested binary pictures was 0.00210
of full scale in the combined comparison. For the grayscale study it
was 0.00277. This calculation concerns contact-screen openings, with the
original prescribed illumination. It does not test the additional gate
or mirror wells. [Per-design comparisons](../studies/solar-shape.json)

## Repeat the discrete proof on the new matrices

Use the same 1,024 tile owners and all 219 site-time candidates. The two
new matrices use a fourfold Fourier cutoff. Keep the exact normalization
and conservative integer inequalities of [the grid proof](grid-proof.md).
Check which exclusions still apply. Propose fresh integer weights and branch
trees only where needed. A new set of paths survives, so the original
certificate alone would be insufficient.

| Input | Lower hit on 27 owners | Ten-sets requiring leaf checks | Leaf inequalities | Weakest decisive floor |
|---|---:|---:|---:|---:|
| Original uniform, 3× | 90.14% | 344 | 354 | 10.0054% |
| SPA uniform, 4× | 90.05% | 344 | 356 | 10.0016% |
| SPA and limb profiles, 4× | 90.15% | 603 | 688 | 10.00027% |

The floor here is the **minimum weighted infeasibility certificate**
among the surviving leaves. For each leaf its weighted average of errors
cannot be lower than the stated bound. This says that some position must
exceed 10%, with an exceptionally small margin in the last case.
Counts changed while the conditional answer remained 27. This agreement
does not certify any intervening or untested model.

The [new proofs](../studies/profile-proof.json) reference the original
inequalities where they apply unchanged. Rattle ran 4,902 comparator
records on the SPA uniform proof and 5,898 on the limb-profile proof.
The integer program has the same [scope and limitations](proof.md).
Python constructs rows, enumerates schedules and combines the replies.
Both new cases include matrix and checker digests.

```sh
python tools/solar_shape.py editions --spa "$SPA_PY" --out shape.json
python tools/profile_proof.py . --spa "$SPA_PY" --replay studies/profile-proof.json \
  --rattle verification/sunpost-check --out confirmed.json
```

Provide the pinned pvlib source or install that version and omit `--spa`.
For a different floating-point platform, omit `--replay` to construct new
exclusions and inspect the new matrix digest and results. The checker flag
is optional. Run with assertions enabled.
