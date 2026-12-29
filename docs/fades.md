# Can every city follow the same fade?

**A test for the entire animation.** Choose any 21 binary frames and any
cloud image. Pick one pixel and any instant during a transition on the
[original paired plate](duplex.md). Could its direct signal stay within
0.10 of a conventional dissolve between the adjacent source pixels? Could
the same timing curve describe every other pixel, every interval and
all three cities?

For the nominal, registered June 21 geometry, the calculation says **yes**.
The best worst-case error lies between **9.9484% and 9.9702%** of full direct
transmission. The latter is a calculated upper bound, including variation
between samples. This narrow result is sensitive to the optical model and
to registration. Moving the front print 10 µm left gives a counterexample
above 10%. See the [revised print](synchrony.md) for an alternative allocation.

This test uses the complete supported intensity series of the
[periodic pupil model](optics.md), its nominal uniform solar disk, specified
wavelengths, instantaneous solar directions and an ideal contact screen.
The optical and interpolation estimates were evaluated in binary64.
They are numerical bounds for a specified model. The calculations do not
use directed rounding. No real-number formalization or physical measurement
is claimed. Diffuse light, contrast, fabrication errors and finite-screen
appearance have separate tests.

## A timing guide you can draw

Let $x$ run from zero to one in each 12-minute interval. Write $a$ for
the first frame's bit, $b$ for the next, and $f(x)$ for the desired
fraction of the next picture. The ideal signal is

$$
(1-f(x))a+f(x)b.
$$

Require $f(0)=0$, $f(1)=1$ and a continuous nondecreasing fade. In the
synchronized version **one** function works for all 18 intervals of all
possible movies. The emitted light may ripple inside the resulting error
band. The condition does not require that each physical pixel be monotone.

Here is one short solution for the original paired print. Read the
16 numbers from left to right, 48 seconds apart. Divide each by 10,000
and interpolate linearly between them.

```text
0   0   0   0   491   1544   2896   4292
5737   7089   8034   8669   8896   10000   10000   10000
```

The error budget for this simpler rule is **9.98328%**. It describes a
movie that the plate already plays. No hardware implements the rule.
The [fit and replay](../studies/fade-recipe.json) use a linear program
to search, then exact rational interpolation of these integers. Rounding
each value on the audit grid both up and down gives two enclosing curves.
Rattle accepted all 33,882 endpoint, order and error comparisons. A failed
fit for some other number of controls would not rule out a better recipe.

## Four bit pairs suffice

At every phase and for every transition form three lower envelopes $A,B,C$.
They bound the signal from below with the following two bits forced, while
the other 20 inputs remain free.

| First bit | Next bit | Signal interval | Ideal |
|---:|---:|---:|---:|
| 1 | 0 | $[A,1-B]$ | $1-f$ |
| 0 | 1 | $[B,1-A]$ | $f$ |
| 1 | 1 | $[C,1]$ | $1$ |
| 0 | 0 | $[0,1-C]$ | $0$ |

This follows from nonnegative unit mass and the fact that inverting every
input inverts every tile. Valid initial bounds are the powers on the two
positive groups and on their union. For a tighter bound include the inverted
group forced on by any zero and the smaller mass from each remaining
positive-negative pair, as in the [signed decoder](duplex.md).

The table gives three sufficient inequalities for worst absolute error $e$.

$$
C\ge 1-e,\qquad A+f\ge1-e,\qquad B+1-f\ge1-e .
$$

With the exact independent minima they are necessary as well. For a common
fade, take the lowest of each of the three envelopes across the complete
set of transitions before fitting a curve. A bound on $A+B$ can be much
worse than a bound calculated directly on the union $C$. Keep all three.

### The integer problem

The files record piecewise linear lower bounds. At a shared knot,
let $a_i,b_i,c_i$ be these three powers rounded down in units of
$1/Q$, where $Q=10^7$. They may be negative after allowing for error.
Clipping a negative endpoint to zero could raise an entire interpolated
segment above what was established.

A knot value $z_i=Q f_i$ must lie between $Q-a_i-E$ and $b_i+E$ where
$E=Qe$. To respect time order replace the left limits by their running
maxima and the right limits by their future minima. Intersect with
$[0,Q]$. Equivalently, put

$$
X_i=Q-\min_{j\le i} a_j,\quad Y_i=\min_{j\ge i}b_j.
$$

The least integer budget **for those supplied envelopes** is the maximum
of the following quantities, rounded up.

$$
0,\quad Q-\min c,\quad Q-a_0,\quad Q-b_{\rm last},\quad
-\min a,\quad-\min b,\quad \tfrac12\max_i(X_i-Y_i).
$$

Each is necessary for the interval constraints, including the endpoints.
They suffice because both ends of the surviving intervals are
nondecreasing. Use their integer midpoints, setting the first and last
values to $0,Q$. Linear interpolation preserves every inequality.
This also explains why the interior proof needs continuous lower bounds
on the light, and why merely sorting a sampled fade is insufficient.

The [checker](../tools/check_fade.py) generates a common curve and 18
individual curves. It adds a fixed offset to transport signed comparisons
through the unsigned Rattle interface. The Rattle executable sees integer
interval tests. Its contracts do not construct the optical powers, solve
the fit or validate the interpolation argument.

## The three-pixel lower bound

Use [the three explicit input words](../studies/fade-witness.json) as
different pixels of the **same** film. Each word contains the cloud bit
and every sunny bit. The [reconstruction](../tools/fade_witness.py)
builds each physical 52 × 52 tile pattern from those bits and reevaluates it
using a full 780 × 780 harmonic grid.

* At 342 seconds into the interval starting at event 9 in Lisbon, a
  white-to-black pixel has power 0.45325434. Its ideal is $1-f$.
* At the same phase of the interval starting at event 20 in Dakar,
  a black-to-white pixel has power 0.34777753. Its ideal is $f$.
* At 426 seconds into the interval starting at event 16 in Dakar, a
  white-to-white pixel receives 0.90887243. Its ideal is one.

For the first two readings, add the two individual error inequalities.
The ideal sum is one, so at least one error must be at least half the
shortfall, or 0.0994840679. This obstruction holds even for a common
timing function that can run backwards. The last pixel forces an error
of 0.0911275667 even with a separate fade for each interval.

| Timing condition | Achieved lower obstruction | Calculated sufficient error |
|---|---:|---:|
| Separate timing per interval | 0.0911275667 | 0.0946722 |
| Common timing over all three cities | 0.0994840679 | 0.0997017 |
| Specific 16-value recipe | At least the common obstruction | 0.0998328 |

These are fractions of nominal normalized direct power. An estimate at
the indicated precision is useful for replay. A practical printing
tolerance cannot be read off the final decimal places.

## Where the time bounds come from

For a fixed binary tile mask, write a term of the intensity sum as
$c_f A_f(t) Z_f(t)$, where $f$ is now a two-dimensional spatial frequency
in cycles per mm. In the following derivation it is distinct from the
fade function. The constant $c_f$ includes the mask's normalized discrete
Fourier coefficient and square-tile sinc factors. The optical amplitude
$A_f$ includes the aperture transfer and extended disk. The moving phase
factor has magnitude one.

Let $q$ be the two travel slopes, $g$ the gap, $r$ the solar radius in
radians and $t$ seconds. Bounds on $|q|,|q'|,|q''|,|r'|$ are denoted by
$\eta,V,D,R$ respectively. Constant offsets do not affect the derivatives.
For each frequency put

$$
Z_f=\exp(-2\pi i\,g f\cdot q+i\,\mathrm{constant}),\qquad
M_f=(2\pi g |f|V)^2+2\pi g |f|D.
$$

Then $|Z_f''|\le M_f$. Write $L_f$ for a Lipschitz bound on $A_f$
per second. For a time step of length $h$, the error between $A_f Z_f$ and
its linear interpolant is bounded by

$$
\frac{h L_f}{2}+
\frac{h^2 M_f}{16}\left(|A_f(t_0)|+|A_f(t_1)|+hL_f\right).
$$

To see this, fix the intermediate amplitude in both endpoint phase terms.
The difference paid to change the two endpoint amplitudes is bounded by
$2u(1-u)hL_f$, where $u$ is the fraction of the step. Linear interpolation
of the phase costs at most $h^2 M_f/8$ by the second-derivative remainder,
applied along the direction of the complex error. The intermediate
amplitude in absolute value is at most the average of the endpoint
magnitudes plus $h L_f/2$. This proof allows corners in the aperture
amplitude. It requires no second derivative of the clipped pupil shape.

### Bounding the changing shape

Let $s=\sqrt{1+\eta^2}$ and $a$ be the square aperture width.
The oblique diffraction matrix is $G=g\sqrt{1+|q|^2}(I+qq^\mathsf T)$.
Differentiation and the triangle inequality give
$\|G'\|\le3g\eta s V$. For a wavelength $\lambda$ the first dimension
contributes $w_x\operatorname{sinc}(w_x f_x)/a$ with
$w_x=(a-\lambda|(Gf)_x|)_+$. This function of $w_x$ has derivative
bounded by $1/a$ even at frequency zero. Absolute value and positive
part are both 1-Lipschitz. Each amplitude has bound
$P_i=\min(1,1/(\pi a |f_i|))$, using one at zero. The product has
rate bounded by

$$
(P_x+P_y)\,3g\eta s V |f|\,\bar\lambda/a
$$

for the specified nonnegative spectral mixture of mean wavelength
$\bar\lambda$. The solar disk transfer is $2J_1(z)/z$, with

$$
z=2\pi r g\sqrt{1+|q|^2}\sqrt{|f|^2+(q\cdot f)^2}.
$$

The two slope-dependent factors together have gradient norm at most
$2\eta |f|$ by the product rule and $|q\cdot f|\le |q||f|$.
Hence $|z'|\le2\pi g |f|(2\eta r_{\max}V+s^2R)$.
The disk amplitude is bounded by $\min(1,2/z)$ and its derivative by
$\min(4/(3\pi),2/z)$. The first derivative constant follows by averaging
the absolute horizontal coordinate of the unit disk. The other follows
from $-2J_2(z)/z$ and $|J_n|\le1$ for integral $n$ and real $z$.
See the [NIST Bessel derivative identity](https://dlmf.nist.gov/10.6.E6)
and [integral representation](https://dlmf.nist.gov/10.9.E2).
Use $z\ge 2\pi g r_{\min}|f|$ in the denominators. The product
inequality for aperture and disk now gives $L_f$.

### The path itself

[The rate calculation](../tools/path_speed.py) bounds the real-valued
solar equations in [solar.py](../src/sunpost/solar.py). It replaces
angle wrap derivatives by rotations. For a rotation with angle $\theta$
the operator norm bounds on the first two derivatives are
$|\theta'|$ and $|\theta''|+|\theta'|^2$. Products use the product rule.
The geocentric direction is a sequence of rotations by solar longitude,
obliquity and local sidereal angle, with a fixed latitude transform.
The routine subtracts vertical parallax, then normalizes the vector.
For a vector with modulus at least $m$ and derivative norms bounded by
$v,w$, the normalized vector has bounds $v/m$ and $w/m+3(v/m)^2$.
Differentiate the projection onto the tangent plane to obtain these bounds.

Before refraction, geometric elevation $e$ has speed at most the speed of the
unit direction. Its second derivative is bounded by
$(w+v^2)/\cos(e_{\max})$ for the normalized direction's bounds $v,w$,
by differentiating the vertical component $\sin e$. The horizontal unit
direction is another vector normalization. Rotate the incoming vector
toward its unit elevation tangent through the calculated refraction.
The program bounds the derivative of the cotangent and tests that the
arc avoids both refraction branches and the zenith. For direction $u$
and incidence cosine $\mu\ge m>0$, perspective division gives

$$
|q'|\le |u'|/m^2,\qquad |q''|\le |u''|/m^2+2|u'|^2/m^3.
$$

Sampled angle ranges are padded by a maximum speed times half a knot
interval. The resulting [rate limits](../studies/fade-rates.json)
are $4.38\times10^{-8}$ per second squared on the slope acceleration
and $1.61\times10^{-11}$ radians per second on radius change, below
the interpolation allowances $10^{-7}$ and $10^{-10}$. The measured
finite differences in that file are diagnostics. The bounds use constant
pressure, temperature and the stated time correction.

For each interpolation interval estimate speed by the secant velocity
plus $Dh/2$. The maximum norm of the slope is bounded by the larger
endpoint norm plus $Dh^2/8$. Radius stays between the extreme knot
values expanded by $Rh/2$. Check the displacement against the spare
pupil rows and columns. This remains a periodic calculation near the
edges. It does not bound all finite-array diffraction effects.

## Two calculations that close the gap

The [first calculation](../tools/fade_bound.py) uses only the positive
groups. It keeps the 54,000 most influential conjugate representatives per
transition from a disk containing the full spectrum. This disk is finite
because the pupil correlation vanishes once
$|f|>\sqrt 2 a/(g\lambda_{\min})$. The smallest singular value of $G$ is
at least $g$. Each omitted term is charged at its global magnitude bound,
including its mask and tile coefficients. Retained terms pay the time
allowance just derived. At each shared knot subtract the larger of the two
adjoining allowances and a numerical guard of $10^{-9}$ before rounding down.

With a six-second grid this gives
[lower envelopes](../studies/fade-bound.json) over the full 72 minutes in
each city. [The initial fit](../studies/fade-check.json) needs only
9.46722% error for individual fades. One common fade initially needs
10.39651%. The loose constraints are isolated in three transitions around
the middle of the dissolve.

The [second calculation](../tools/fade_refine.py) keeps every supported
harmonic in these intervals and forms the signed minima at each half second.
It covers seconds 294 through 396 of transitions starting at events 5, 9
and 20. A single assignment of the other bits need not minimize both ends
of an interval. The interpolation argument still works for **every fixed
assignment** when both endpoint values are replaced by their respective
minima. We need one interpolation penalty that works for every assignment.

Here the paired encoding pays off a second time. The discrete Fourier
coefficients of a binary tile pattern are normalized so that the constant
coefficient is its clear fraction $p$. By Parseval their total squared norm
is the mean square of the bits, also $p$. Removing the constant leaves
exactly $p(1-p)$. This quantity is identical for $p=722/2704$ and its
complement, independent of every frame and of the cloud image.

For any nonnegative error weights $d_f$ multiply them by the magnitude
of the tile integral. Collect all harmonics with the same two indices
modulo 52, obtaining the array $D$. Conjugate frequencies are split
equally. The constant contributes no rate error and the nonzero multiples
of a full tile grid vanish under tile integration. Cauchy–Schwarz gives

$$
\sum_{k\ne0}D_k|\widehat M_k|
\le \sqrt{p(1-p)}\,\|D_{\ne0}\|_2 ,
$$

where $M$ is the unknown printed bit pattern. Apply this to the shape
rate, the endpoint curvature costs and the rate correction in the curvature
formula. The result is an error allowance valid for any artwork. The
estimated half-second costs for shape and curvature combined are below
0.00032 for each refined transition. At three points in each patch the
full frequency folding and separate rectangular Fourier calculation agree
in total absolute power to within $4\times10^{-14}$.

Use the [refined values](../studies/fade-refine) for the two single-bit
cases on those patches. Keep the original union bound. Subdivide the other
lower envelopes on the same grid by exact linear interpolation, rounding
down. At a patch boundary take the **smaller** of the two endpoint lower
values when joining the segments. Taking a maximum and drawing a new
straight line could invalidate an interior inequality.

This gives 308 knots per transition. The [combined calculation](../studies/fade-synced.json)
uses 39,135 Rattle records to check one shared curve and 18 individual
curves. This checks integer sufficiency given the calculated lower powers.
The Python formula determines the smallest budget on these envelopes.
The lower obstruction uses direct evaluation of a specific input.
The two results leave room for a slightly better timing curve.

## Repeat the calculation

Use the [setup instructions](usage.md) and a fresh working area. The
expensive optical integrations can be skipped by using the supplied
files in `studies` as inputs to the two small timing checkers.

```sh
python tools/path_speed.py editions/duplex --out rates.json
python tools/fade_witness.py editions/duplex --divisions 120 --out three-pixels.json
python tools/fade_bound.py editions/duplex --retain 54000 --divisions 120 --out light.json
python tools/fade_refine.py editions/duplex --out fine
python tools/check_fade.py editions/duplex light.json --out first-fit.json
python tools/check_fade.py editions/duplex light.json --refine fine --out shared-fit.json
python tools/fade_recipe.py editions/duplex light.json fine --out short-curve.json
```

Pass `--replay studies/fade-recipe.json` to the last command to test the
released control points without fitting again. For the last three commands
add `--rattle verification/sunpost-check` on a compatible, trusted system to
verify the comparisons. See [the replay boundary](proof.md). Digests can
change with floating-point libraries. Recheck numerical margins as well as
the exact record streams when changing a dependency.
