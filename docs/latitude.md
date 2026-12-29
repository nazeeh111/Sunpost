# Three animations that travel west

[Move the stations](../Tour.html) · [Watch the tour](media/Tour.gif) · [Draw a new movie](../synchronized/Studio.html) · [Film pair](../synchronized/plate/fabrication/film-pair.pdf)

**Choose a longitude anywhere on Earth.** Under the stated model, on
the solar day of June 21, 2027 a fixed copy of the synchronized plate
plays the whale near 64.1466° N, the sailboat near 38.7223° N or the
bird near 14.7167° N. Each has a latitude allowance of ±0.0200°.
The movie follows the same 72-minute timing curve in every case.
Different longitudes require different start times.

The calculated worst absolute error from the ideal fade is bounded
by **0.0907742** of normalized direct light. This includes any binary
replacement artwork, the independent overcast bit, up to one second of
timing error and an additional rigid film shift of 0.001 mm per axis.
The plate orientation, clear sky profile, wavelengths, 1,010 hPa pressure,
15 °C temperature and other optics are fixed. There is no ongoing tracking.
These are conditional numerical bounds for the [periodic optical
model](optics.md). They do not guarantee local weather, brightness,
mounting stability, real solar position or visibility in the field.

The [ten-micrometre result](synchrony.md) and the latitude result spend
the **same** motion allowance. Do not add their tolerances together.

## What to try

Start the tour, drag the Lisbon line to the east and compare **Solar time**
with **Original UTC**. In the first mode all three sites move by the same
longitude difference. One new UTC schedule serves the three new stations
together. In the second mode the light can fall on a different part of
the rear pattern, entirely behind the plate or below the horizon.
The dots show geographic coordinates, including points at sea. Small hollow
circles mark the reference positions. The Sun symbol shows the subsolar
point when it lies within the view. A shaded region indicates geometric night.

Use the slider to compare dates. Original UTC adds civil days of 24 hours.
Solar time counts apparent solar days. The two clocks need not agree.
**Save schedule** exports 21 UTC observations for the displayed settings.
The latitude lines are much wider on the map than the calculated bands.

The animation shows three sets of **stationary** copies. First move all
longitudes 130° east of the reference locations, then use the original
positions, then stations 95° west. All nine use the same films.
The [exposure log](../synchronized/checks/tour-loop.json) preserves the time,
coordinates and screen levels for every frame.

### Find an actual timetable

```sh
sunpost tour synchronized/plate --track 2 --longitude 140 --zone Asia/Tokyo --out crossing.json
sunpost simulate synchronized/plate --site 38.7223 140 \
  --at 2027-06-21T02:28:21.149662Z --count 73 --seconds 60 -o crossing
```

At 140° east and Lisbon's latitude the second track begins around
11:28:21 local time, UTC+9. The solver moves every frame by the same
−35,798.850338 seconds. This position is a numerical example and the
clock zone is an explicit input. The print has no knowledge of time zones.

The [tour command](../src/sunpost/tour.py) works on other compiled designs
too. It checks the actual artwork at the scheduled centers at a proposed
longitude. Supply `--latitude` for a different latitude, `--days` for
an integer shift in apparent solar days, and `--offset` for a timing error
in seconds. A failed reading can indicate an angular collision, low
Sun or poor image quality. The command retains the chosen track's
atmospheric assumptions. The continuous all-artwork bound below is specific
to the synchronized design.

## Why a single time shift works

Let $\tau(t)$ be Greenwich solar hour angle in radians, unwrapped in
increasing order. Let $\lambda$ be east longitude in radians. The
observer's hour angle is $\tau(t)+\lambda$. Choose the middle of the
movie $t_*$ and a longitude change $d$. Solve

$$
\tau(t_*+\Delta)-\tau(t_*)=-d+2\pi n.
$$

Choose the representative of $-d$ in $(-\pi,\pi]$, so an exact half-turn
uses the later, westward occurrence. The integer $n$ adds extra solar
days. At the original three stations the midpoints coincide, so the
same rotation of all longitudes gives exactly the same $\Delta$.
This is the only clock adjustment.

For the [solar equations](../src/sunpost/solar.py), write $m,M$ for
lower and upper bounds on $\tau'$ and $A$ for a bound on $|\tau''|$.
Then $|\Delta|\le (|n|+1/2)2\pi/m$. At any time $|t-t_*|\le T$, the
residual difference of hour angles is an integral of
$\tau'(u+\Delta)-\tau'(u)$ between $t_*$ and $t$. Thus, for a clock error
of at most $b$ seconds,

$$
|\Delta H| \le A\,|\Delta|\,T + M b + 5\times10^{-9}.
$$

The last term is an angle tolerance for the numerical root. Here
$T=2160$ s. The bound on the central solar day's time shift is
43,215.08 s. The clock error alone can be larger than the differential
drift across the entire film.

### Derivative and declination bounds

The [calculation](../tools/latitude.py) reuses the rotation and product
bounds from the [time analysis](fades.md). Before rotation by sidereal
time, the orbital unit direction has derivative norms bounded by $v,w$.
The length of its equatorial projection is at least
$c=\cos(\max|\mathrm{obliquity}|)$. Differentiate the planar angle of
that projection. The absolute right-ascension rate and acceleration are
bounded by $v/c$ and $w/c+2(v/c)^2$. Differentiating the vertical
component gives declination acceleration at most $(w+v^2)/c$.
Add the sidereal polynomial and nutation bounds, preserving the sign of
the constant rotation rate. The resulting solar rate lies between
$7.26966\times10^{-5}$ and $7.31457\times10^{-5}$ rad/s.
The solar acceleration bound is $1.486\times10^{-13}$ rad/s².

Cover both schedules, including clock error, with a grid every 300 seconds
across the enlarged time interval. For declination and apparent radius
use the range of the grid values enlarged by twice the linear interpolation
remainder. This adds $h^2 \max|f''|/4$ to the range for each quantity.
The resulting declination spread is below 0.001129°, and radius spread
below $3.18\times10^{-7}$ radians, for the central day.
Rounding and root guards are explicit. This is a floating calculation.

## Convert a region into a light bound

On the unit sphere, changing latitude, hour angle and declination by
absolute amounts $a,b,c$ displaces a ray by at most $a+b+c$. Each
coordinate change is a rotation with path length at most the changed
angle. For observer parallax subtract the change of radial observer
vector, then normalize. If $p_{\max}$ is the maximum parallax coefficient,
a sufficient angular allowance in radians is

$$
\theta=\frac{|\Delta\phi|+|\Delta H|+|\Delta\delta|
+\sin(8.794\text{ arcsec})\,|\Delta r|/r_0}{1-p_{\max}},
\quad r_0=0.266563^\circ\text{ expressed in radians}.
$$

The numerator uses the triangle inequality on the paths. The denominator
bounds the derivative of normalization over them. At equal atmosphere,
the refraction map in this elevation range does not increase spherical
distance. Its elevation derivative is between zero and one and its
horizontal scale is $\cos(e+\mathrm{refraction})/\cos(e)\le1$.
The program checks the range with an extra degree of clearance.

If the original incidence cosine is always at least $\mu_0$, perspective
division changes the two-dimensional slope vector by a norm of at most
$u=\theta/(\mu_0-\theta)^2$. With gap $g$ and physical slip $s$ per axis
require $gu+s\le0.010$ mm. The selected case consumes at most
**0.008810 mm**. At every instant this shifted phase is already inside
the [previously tested displacement square](synchrony.md).

A change of incidence also changes the shape of the light spot. The
transfer amplitude is differentiated once with respect to slope and once
with respect to radius. For each of the two positive groups and their
union, sum the absolute coefficient times the two derivative bounds over
**all** supported harmonics. Integrate those global slopes along the
segment from the old shape parameters to the new ones. The phase can
be held at its new value because its complex factor has magnitude one.
The shape allowance is at most 0.001364 of direct power. Round the
allowances up in integer units of $10^{-7}$, subtract from the previous
lower envelopes, and check the **unchanged** common fade again.

[The numerical certificate](../synchronized/checks/latitude.json) records
the constants, per-transition costs and 6,656 Rattle comparisons. Rattle
checks the integer inequalities for these allowances. The time, geographic
and spectral reasoning and their floating evaluation remain outside the
[verified program](proof.md).

### Spending the allowance differently

The program also bisects on latitude at several registration settings.
These are sufficient half-widths rounded down, in degrees. Each column
assumes one second of clock error. A dash means that this bound
did not establish a positive interval.

| Extra solar days included | Perfect registration | 1 µm per axis | 2 µm per axis | 5 µm per axis |
|---|---:|---:|---:|---:|
| 0 | 0.0273 | 0.0239 | 0.0206 | 0.0106 |
| ±1 | 0.0183 | 0.0149 | 0.0116 | 0.0016 |
| ±2 | 0.0024 | — | — | — |

The bisection is a sensitivity analysis in Python. Only the central
example at 0.0200° latitude and 1 µm has the separate integer replay.
No latitude is unique. A coincident direction or a repeated phase can
produce another reading elsewhere.

## Independent forward checks

Use 24 rotations of the three stations, 15° apart and half a step off the
original longitudes. Alternate latitude and clock signs between the
edges of the tested interval and cycle through all four alignment corners.
Evaluate the seven appointments and six temporal midpoints at every station,
using a fourfold frequency grid. Repeat with the same print and instants
using [pvlib SPA and the limb-darkened disk](solar-shape.md).

| Forward calculation | All-word error at the worst of 936 samples | Wrong bits at 725,760 scheduled pixel readings |
|---|---:|---:|
| Uniform disk, compiler angles | 7.756% | 0 |
| SPA, measured-profile approximation | 7.625% | 0 |

The [sample log](../synchronized/checks/latitude-check.json) includes the
72 starts. The computed beam centers changed by up to 0.003697° in the
second model. This test samples the edges. It does not prove a continuous
region under the alternate physics.

The [portable map check](../synchronized/checks/tour.json) compares the
shipped JavaScript engine with Python at twelve scenarios, including a
180° rotation, calendar jumps and a control that keeps UTC fixed. The
maximum time difference was 0.448 milliseconds. The largest luminance
difference at a matched instant and threefold cutoff was below
$7.1\times10^{-9}$ cd/m². The Node test uses simulated event handlers.
It does not exercise a browser or a real download.

```sh
python tools/latitude.py synchronized/plate synchronized/checks/envelope.json \
  synchronized/checks/fade.json --out global.json
python tools/check_latitude.py synchronized/plate global.json \
  synchronized/checks/fade.json --spa /path/to/pvlib/spa.py --out global-check.json
python tools/tour_page.py synchronized/plate --out new-tour.html
python tools/tour_compare.py synchronized/plate new-tour.html --out map-test.json
node tools/tour_movie.cjs new-tour.html film-frames
python tools/tour_loop.py film-frames --out tour.gif --report tour-loop.json
```

Add `--rattle verification/sunpost-check` to the first command for the
optional integer replay. Use the [pinned solar reference](solar-shape.md)
on the second command. The animation exporter uses the optional Node
package `@napi-rs/canvas`, tested at 0.1.100. The map itself needs no
external files or online service.
