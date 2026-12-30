# A display that keeps its appointments through the seasons

**What the claim covers.** Two copies of the same horizontal film pair
can play independent five-frame binary movies at the same five **local
apparent solar hours**. In the model, those hours recur every day across
a northern latitude interval and a southern one. The angle on the sky
carries all of the information. Longitude changes the clock reading.

The geometric construction covers a continuum. A second calculation bounds
diffraction under stated optical assumptions. A third uses more complete
wave propagation at selected points. None of these is a physical test.

## How many year-round channels can there be?

Fix an apparent hour angle $H$, and suppose the solar declination can
take **any** value between $-d$ and $d$, with $d=23.5^\circ$ for this
envelope. At every site the same registered object must provide its own
bit at that hour on every such day. Include arbitrary longitude. Assume
direction-only selection, the same relative orientation to level and
true north, no other clock, state, location, spectrum or weather signal,
and the same normalized source profile available for a repeated
direction. In particular, the dark and light tests may use matching
incident radiances. Different dates can be compared.

At noon, latitude $\phi$ traces the meridian interval
$[\phi-d,\phi+d]$ in signed zenith distance. If two sites share one
direction, choose opposite bits there. The same deterministic readout
cannot get both within absolute error below one half. Disjoint intervals
of length 47° must fit in the 140° arc above 20° elevation. Three would
need 141°. **At most two independent year-round channels** can include
noon. This result still holds with $d=23.4^\circ$. It applies to a
demand over a continuum of declinations. An explicitly enumerated set of
dates is a different problem.

At any fixed hour $|H|<90^\circ$, define

$$
B=\arctan(\tan d/\cos H),\qquad R=\sqrt{1-\cos^2 d\sin^2 H}.
$$

For two latitudes with difference $\Delta$ and $|\Delta|\le 2B$,
use opposite declinations $\delta_1=-\delta_2$ with
$\tan\delta_1=\cos H\tan(\Delta/2)$, taking $\Delta=\phi_1-\phi_2$.
They have the same east component and meridian angle
$\phi_i-\arctan(\tan\delta_i/\cos H)$. This constructs a common ray.
To keep elevation at least $e$ at both seasonal extremes requires
$|\phi|\le 90^\circ-B-\arcsin(\sin e/R)$ when the right side exists and
is nonnegative. This follows by minimizing the up component over the two
endpoints. The implemented count uses the strict spacing $>2B$ and this
latitude limit. It is an upper bound, since other collisions could exist.
For 10 and 14 solar hours at $e=20^\circ$, the permitted absolute
latitude is at most 40.705° and spacing must exceed 53.320°. These are
center-time tests. At the outer 31.25° hour-angle endpoints the necessary
spacing increases again. The box calculation below covers these endpoints
and enforces the 20° elevation floor even after expanding the cone.

Amman and Blacksburg illustrate the obstruction. At local solar noon,
declinations of −2.64° and +2.64° give the same southward ray at
55.41° elevation. They can share the northern clock. They cannot be
assigned opposite year-round noon bits under this rule.

The construction below attains **two** tracks with nominal elevations
above 20° and direct error below 0.1 for every binary movie, in the
specified model. This is a sharp count of geographic channels in that
problem. It says nothing about how many frames can fit in a day, the
best possible contrast, or a maximum for the earlier dated schedules.

## One plate, five hours, ten windows

The reference bands run from **31.5° to 37.5°** on either side of the
equator. Let $H=15^\circ$ times the difference of apparent solar hours
from noon. The five centers are 10, 11, 12, 13 and 14. A five-minute
margin on **each** side means $H$ may vary by 1.25° from each center.
This gives fifty addressed solar minutes a day. No image guarantee
applies between windows. See the [US Naval Observatory on apparent
time](https://aa.usno.navy.mil/faq/eqtime).

Use a level rectangular pupil lattice, an isotropic plane-parallel slab
of thickness $z$, a binary mask on the second face, and a non-see-through
contact diffuser. In the view from below, right is east and down is
north. Let $(u,v)$ be horizontal **travel** direction cosines and $w$
the positive downward component. For geocentric sunlight

$$
u=\cos\delta\sin H,\quad
v=\sin\phi\cos\delta\cos H-\cos\phi\sin\delta,\quad
w=\cos\phi\cos\delta\cos H+\sin\phi\sin\delta.
$$

Conservation of the tangential wave vector gives the footprint center

$$
(x,y)=z(u,v)/k,\qquad k=\sqrt{n^2-1+w^2}.
$$

The Python `direct()` function takes east, north, up directions pointing
**toward** the Sun. It negates the two horizontal components to obtain
the direction of travel. At equinox noon in the northern band the spot
moves to positive $y$.

The entrance index is one. The material index $n$ is relative to air.
The limit $n=1$ gives the ordinary air gap. Simultaneously negating
latitude and declination reflects $y$ and leaves $x,w$ unchanged. This
permits two independent codes sharing one set of dividers. Under the air
projection the lines are exactly $x=\tan H(z\cos\phi+y\sin\phi)$ at fixed
latitude. Refraction bends the loci. We optimize sloping lines against
enclosures of the **refracted** rays. The substrate also limits displacement
at grazing incidence. We use both properties.

[Table 1 of Sultanova et al.](https://doi.org/10.1088/1742-6596/398/1/012030)
supplies three illustrative PMMA values at 486.1, 546.1 and 632.8 nm.
We assign luminous weights of 10%, 65% and 25%. The proof instead allows
any index from 1.480 to 1.505 and vacuum wavelength from 430 to 700 nm.
An actual sheet, coating stack and source spectrum must be measured.
Wavelengths outside this band and temperature dependence outside the
specified interval are excluded.

| Joint assumption | Allowance |
|---|---:|
| Thickness from ink to ink | 10.00 ± 0.08 mm |
| Full directional cone **radius**, including the solar disk | 0.720° |
| Relative center shift along either axis at any pixel | 45 µm |
| Error per edge of the rectangular opening | 12 µm |
| Rear edge uncertainty, as an axis-aligned erosion or dilation | 12 µm |
| Additional clearance per coordinate | 10 µm |
| Minimum nominal pupil width or horizontal span of a code window | 180 µm |

Treat the entire direction allowance as one budget for solar extent, aiming,
tilt, ephemeris, atmosphere, and any timing error beyond the interval.
The film budget assumes parallel faces. For the geometric construction the
shift covers an individual misplaced center. The diffraction bound assumes
a regular entrance lattice with one common rectangular opening and a rigid
lateral translation. Local rear-edge error must preserve the specified bit
throughout each eroded window. There are no holes from damage, dust or ink
voids. The minimum span condition is not a feature check for arbitrary
rounded corners, touching points or a raster printer.

### Enclose every setting

[The compiler](../src/sunpost/meridian.py) partitions latitude, declination
and hour angle into closed boxes at most 1° wide. Each dimension includes
its terminal endpoints. It works in millidegrees and rounds sine and cosine
outwards to billionths. On $[0,\pi/2]$ use the alternating sine series through
degrees 19 and 21, with $\pi$ truncated after twenty decimals. The argument
error is less than one unit of the enclosure. Reflect the interval for
negative inputs. The cosine bounds use sine at complementary angles,
including the maximum at zero. Multiplication takes the four endpoint
products before rounding. The Euclidean length of a chord does not exceed
its central angle in radians. Expand every direction component by that
angle and intersect the upper bound on $w$ with one.

Take square roots of the bounds for $k^2$ using integer square roots with
outward rounding. Evaluate the quotient with the correct extremum of the
positive denominator for each numerator sign. This includes **all** index
and thickness combinations. Round $x,y$ outwards to whole micrometres.
This produces 4,230 northern boxes for the five slots. The reflected
southern boxes require no new trigonometry. The smallest enclosed $w$ is
0.366683989. Independent component bounds can enclose unattainable rays,
which only costs clearance.

### Design and verify the mask

A cell has half-widths $a,b$ for its entrance hole. Expand every center
box in each coordinate by the matching half-width plus the four linear
allowances, 79 µm together. On the upper or lower half of a rear pixel,
cut between adjacent slots using $1000x=c+s|y|$, where $x,y$ are in µm
and $c$ in nm. For each candidate slope find the maximum of
$1000x-s|y|$ for the earlier slot and the minimum for the later one, before
allowing for the aperture. Subtract the vertical cost
$2|s|(b+79)$ from their gap. Half the remaining gap is available to
the horizontal half-width and its allowance. Set the boundary at the
midpoint of the admissible intercept interval. Use 401 slopes from −0.600
through +0.600. Try half-heights in 10 µm steps, keep the largest compatible
half-width on the grid, check that dividers do not cross, and select by
open fraction. This is a finite search with a specific tie rule and
divider policy. No general area optimum is claimed.

The actual result uses **0.680 × 0.620 mm** rectangular pupils, one every
**14.440 × 17.620 mm**. The proof rechecks all sides of each expanded box
against its own trapezoid. A sloped line only needs an endpoint check at
each end of the vertical interval. Rattle checks six integer inequalities
per northern box, the equality of 1,800 decoded bits with the requested
bits, and the comparison of the computed optical bound to the 10% budget.
The stream also contains ten controls with six mandatory rejections.
An unexecuted stream has `executed: false`. It records the questions and
their expected answers only. The Python code computes the enclosures
and the bound. The supplied
[Rattle checker](proof.md) verifies the integer questions presented to it.

For any upper-hemisphere incidence the horizontal travel magnitude inside
the slab is at most $z_{\max}/\sqrt{n_{\min}^2-1}$. Along each axis the pitch
exceeds this distance plus the rear half-extent and the expanded pupil
half-width. Any other cell differs by at least one pitch in at least one
axis. Thus **no direct geometric ray through a different opening can reach
this code**, even outside show time. This does not exclude light reaching
a different slot in its own code, diffracted tails, scattered light, a
secondary reflection or rays coming through registration marks. Seal the
perimeter and marks. A dark guard outside the code avoids using adjacent
pupils for otherwise inaccessible rays.

## A diffraction allowance for the whole year

The following bound is for the oblique quadratic approximation to scalar
propagation. All lengths in a formula use the same units. A single uniformly
lit, hard rectangular pupil has full widths $A_x,A_y$. For every ray,
expand the transmitted phase
$2\pi z\sqrt{n^2-| (u,v)+\lambda f |^2}/\lambda$ to second order in the
transverse spatial frequency $f$. The linear term translates the spot.
The quadratic term is $-\pi\lambda f^\mathsf{T}B f$, with

$$
q=(u,v)/k,\qquad B=(z/k)(I+qq^\mathsf{T}).
$$

We bound the power that leaves the translated geometric rectangle. Because
the whole rectangle belongs to the requested slot, this bounds the miss
for every possible binary history at this pixel. A regular lattice of mutually
incoherent pupils preserves the inequality. Integrating contributions from
neighboring holes over one pixel amounts to integrating the single translated
intensity over translated, disjoint copies of the pixel. Their sum is at most
the full single-hole power, and the intended copy already contains the
rectangle. Missing holes at a finite border can reduce unwanted light. A
bright bit retains at least the rectangle power. A dark bit transmits at
most the escaped power. This argument concerns normalized clear-pupil
transmission, before ink leakage and background.

### One-dimensional marginal

For one axis $i$ and other axis $j$, write

$$
D=\lambda B_{ii}/A_i^2,\qquad S=\lambda |B_{ij}|/(A_i A_j),\qquad
t=f_i A_i.
$$

Using the displaced-pupil overlap in [the optical derivation](optics.md)
and setting $f_j=0$ gives the intensity transform on this axis as

$$
(1-D|t|)_+\,\mathrm{sinc}\big(t(1-D|t|)_+\big)\,(1-S|t|)_+,
$$

where $\mathrm{sinc}(x)=\sin(\pi x)/(\pi x)$ and $(x)_+=\max(0,x)$.
Multiply by $\mathrm{sinc}(t)$ and integrate over $t$ to get power in the
axis strip. Removing the last factor changes strip power by at most

$$
2S\int_0^{1/D} t \min(1,1/(\pi t))^2\,dt
\le \frac{S}{\pi^2}\left(1+2\max(0,\log(\pi/D))\right).
$$

Indeed the first two factors together have magnitude at most
$\min(1,1/(\pi|t|))$, as does the strip transform.

### Bound the unskewed slit loss

Let $F=1/D$. With $S=0$ the strip power by the product of sines identity is

$$
P=\frac1{\pi^2}\int_0^F
\frac{\cos(\pi Dt^2)-\cos(2\pi t-\pi Dt^2)}{t^2}\,dt.
$$

The integrated boundary terms vanish at both ends. Integrate by parts
and change variable $v=t-Dt^2/2$ in the second sine integral. Since
$1/t=(1+\sqrt{1-2Dv})/(2v)$ and
$\int_0^\infty\sin(2\pi v)/v\,dv=\pi/2$,

$$
1-P=\frac2\pi\left[
D\int_0^F\sin(\pi Dt^2)\,dt+
\int_0^\infty f(v)\sin(2\pi v)\,dv\right],
$$

where $f(v)=D/(1+\sqrt{1-2Dv})$ up to $F/2$, and $f(v)=1/v$ thereafter.
The upward jump at $F/2$ has size $D$. It matters for the estimate.

1. The full Fresnel sine integral is $1/(2\sqrt{2D})$. On the omitted
   tail, integrate by parts twice. The first term is
   $\cos(\pi F)/(2\pi)$ and the remaining absolute error is at most
   $D/(2\pi^2)$. In detail, the first residual is an integral of
   $\cos(\pi Dt^2)/(2\pi Dt^2)$. Dividing once more by $2\pi Dt$ yields
   a decreasing amplitude starting at $D/(4\pi^2)$, so the endpoint
   and total variation together cost at most twice this.
2. Integrating the $f$ integral by parts gives
   $(D/2+D\cos(\pi F)+\int f'(v)\cos(2\pi v)\,dv)/(2\pi)$.
   Here the derivative is taken on the two open intervals. The first
   part has total variation $D/2$. The second part, with derivative
   $-1/v^2$, has oscillatory integral bounded by $4D^2/\pi$ by another
   integration by parts.
3. The cosine boundary terms cancel. The resulting bound is

$$
1-P \le \frac{\sqrt D}{\sqrt2\,\pi}+\frac{D}{\pi^2}+\frac{5D^2}{\pi^3}.
$$

Add the skew allowance and sum these two marginal bounds, since the
outside of a rectangle is a union of two strip complements. For the
square-root, linear and quadratic terms use upper bounds on $D$.
For the logarithm use a **lower** bound on $D$, and bound the shear
separately from above. The implementation uses rational arithmetic, integer
square roots and a positive series for the logarithm after reducing its
argument into $[1,2)$. It rounds terms up to billionths. The classical
integrals above follow from the sine integral and Fresnel limits in
[NIST DLMF §7.2](https://dlmf.nist.gov/7.2)
and [§6.2](https://dlmf.nist.gov/6.2).

For the 10 mm design the sum is **0.085598309**. Every admitted direction,
wavelength, index and common rectangular aperture has at least **91.44%**
of its power in the requested slot. Nonnegative normalized mixtures retain
that lower bound, including nonuniform solar disks supported within the cone.
The result need not hold for an arbitrary shaped obstruction, a coherent
array, a long distance behind the second mask or a readout of a small
part of a pixel. These limitations are why we run a separate coherent
test and specify a contact measurement.

## From normalized light to legibility

Let $b$ be the black transmission, $c$ the clear transmission,
$g=c-b$, $F$ the hole area divided by pixel area, $e$ the miss bound,
$T$ the unpolarized entrance transmission and $\mu$ the incidence cosine.
For a common collimated direct normal illuminance $D_0$, the useful
brightness terms share the factor $D_0\mu T F$. The weakest on bit
has at least $g^2(1-e)$ times that factor. A dark bit gets at most
$bc/F+g(b+ge)$ times the factor, including a spatially uniform ink leak.
Here clear and leaked light add as intensities. An incoherent diffuse
input of $L$ lux on the front contributes at most $L(bc+Fgc)$ to any
pixel for the regular, passive, one-pass model. This follows by bounding
every rear opening by $c$ and using at most all the incident flux per
period. The incident radiance **for each direction and wavelength** must
be spatially uniform over the face. Angular weights can be arbitrary.
Equal illuminance alone allows a different angular mixture at each
position and could redirect light into one pixel. In that case a separate
upper bound on the received stray flux is needed. Charge the entire extra
light to black.

To guarantee ratio $r$ with a positive net coefficient, use the smallest
allowed hole fraction, minimum incidence cosine and the lower of the two
polarization transmissions. For this interface the s transmission
$4\mu k/(\mu+k)^2$ gives that lower bound. Use the minimum $\mu$ and
largest index to minimize it. With screen transmittance $\tau$, reflectance
$\rho$ and maximum incident illuminance $V$ anywhere on the viewing side,
a sufficient condition is

$$
\frac{\rho V}{F\tau}
+L\left(\frac{bc}{F}+gc\right)
\le D_0\mu T\left(
\frac{g^2(1-e)}{r}-\frac{bc}{F}-g(b+ge)
\right).
$$

For the [reference job](../examples/meridian.json), the clear and black
power transmissions of each print are 0.88 and $10^{-4.2}$. The screen
has transmission 0.48 and reflectance 0.30. The minimum as-built fill
is 0.0015366572 and the conservative interface transmission is 0.72252179.
The nominal simulator uses 85,000 lx direct normal, 9,000 lx diffuse on
the entrance and 10 lx uniformly on the viewer side. For the stricter
calculation use the same stock and transmissions with spatially
homogeneous front radiance per direction.

In the example with 85,000 lx direct, 2,000 lx diffuse and ratio 3, the
sufficient ceiling on $V$ is 3.40 lx rounded down. It assumes the stated
transmissions, no internal ghosts, uniform direct light over the whole
plate, no side entry, an index-matched diffuser, and a Lambertian output.
At 9,000 lx diffuse this bound is inconclusive. The sampled lighting
study uses the actual patterns and a uniform sky radiance to estimate
that less pessimistic case. See the [Fresnel interface equations](https://interactivetextbooks.tudelft.nl/interactive-optics/content/Chap1_Basics/Basics_2022_01Clean.html).

These are mathematical conditions and numerical tests. Only fabrication,
photometry, contrast measurements, alignment checks and observer tests can
establish field utility.
