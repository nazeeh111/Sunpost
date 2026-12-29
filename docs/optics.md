# From sky to screen

## What this object can sense

Consider identical copies on rigid mounts. Each mount has the same azimuth,
elevation and roll **in its own local east, north, up frame**. The only changes
are the illumination and the observer. During a clear day the beam sweeps a
curve in the space of directions. Printing a movie means writing its frames
along that curve. Several curves can share a plate.

The Sun carries no city label. At a given time, the same directional radiance
distribution, spectrum and environment give the same readout. Cloud, terrain,
viewing direction and local shading can change the observations. The compiler
never relies on those changes to separate two otherwise identical requests.

## Starting point and prior work

`Sunpost.html` uses Amman and Blacksburg. It is the reference case in the
[independent audit](original.md). The new design exchanges the two optical
roles. It puts a regular lattice of square pupils on the sunward sheet, then
a binary image film and a fixed diffusing screen behind it. This choice lets us
compute diffraction from a known entrance aperture before applying the
arbitrary pattern. At an optical contact screen we need the intensity at the
pattern. A long propagation after the pattern would require a second wave
calculation.

Two-mask angular multiplexing has prior art. [Scharstein, Krotz-Vogel and Scharstein's
digital sundial](https://patents.google.com/patent/US5590093A/en) describes
a stationary slit mask and an interleaved image mask. [Baran and colleagues
(2012)](https://cgl.ethz.ch/publications/papers/paperBar12.php) computed
layered attenuators and demonstrated prescribed images with sunlight. Related
work includes [Shadow Art](https://www.graphics.stanford.edu/~niloy/research/shadowArt/shadowArt_sigA_09.html)
and [Tensor Displays](https://www.computationalimaging.org/publications/tensor-displays-siggraph-2012/).
Sunpost combines dated geographic scheduling, periodic two-dimensional ray
transport, exact discrete tile choices, an additional diffuse image and a
test for unwanted repeats. This is an engineering contribution. No claim of
patent novelty or freedom to operate is made.

## Solar direction

The input is a location, a UTC instant and optional pressure and temperature.
Civil timestamps without offsets are interpreted in the site's IANA time zone.
A repeated or skipped clock time needs an explicit offset. Interval tracks
advance in elapsed time, including through clock changes.

Let $\phi$ denote latitude, $\delta$ solar declination and $H$ the local solar
hour angle, positive in the afternoon. In east, north and up components the
geocentric direction toward the Sun is

$$
s=(-\cos\delta\sin H,\quad
\cos\phi\sin\delta-\sin\phi\cos\delta\cos H,\quad
\sin\phi\sin\delta+\cos\phi\cos\delta\cos H).
$$

`solar.py` evaluates low-order Meeus solar longitude and obliquity, aberration,
nutation, apparent right ascension, sidereal rotation, spherical parallax and
a near-horizon refraction correction. It approximates UT1 by UTC and uses a
fixed 69 seconds for TT minus UT1 unless a different value is passed to the
Python function. It omits station height, terrain, local weather forecasts,
solar limb darkening, flattening by differential refraction and variation
during an individual exposure. Default designs reject elevations under 10°.
The solar radius varies approximately as $0.266563°/R$ for Earth–Sun distance
$R$ in astronomical units. See the [US Naval Observatory's solar coordinates](https://aa.usno.navy.mil/faq/sun_approx)
and [NOAA's calculation notes](https://gmd-prod.cmdl.noaa.gov/grad/solcalc/calcdetails.html).

**External check.** [pvlib's independent NREL SPA implementation](https://github.com/pvlib/pvlib-python/blob/v0.13.1/pvlib/spa.py)
and the [published test values](https://github.com/pvlib/pvlib-python/blob/v0.13.1/tests/test_solarposition.py)
provide the comparison. On the Colorado example at 2003-10-17 12:30:30 UTC−07,
the angular separation was 0.00437°. On 8,165 daylight samples at 12 sites in
six years from 1901 to 2099, the median was 0.00247° and the maximum was
0.00697°. The two models share the supplied time correction and weather
assumptions. This tests agreement under those assumptions, not knowledge of
future weather or Earth rotation. The [raw example checks](../studies/solar.json)
include 93 scheduled records over six source jobs, 84 distinct site-instants.
The maximum separation on the scheduled records is 0.00430°.

## Coordinates on the film

$R_s,D_s,N$ are orthonormal. They point to screen right, screen down and
out of the front, respectively, as seen from behind the diffuser. They satisfy
$R_s\times D_s=N$. For azimuth $A$ clockwise from true north and elevation $E$,

$$
N=(\sin A\cos E,\cos A\cos E,\sin E),\quad
R_0=(\cos A,-\sin A,0),\quad D_0=N\times R_0.
$$

Clockwise roll rotates $R_0$ toward $D_0$. A positive rightward direction to
the Sun moves the projected spot to the left. A ray crossing an air gap $z$
travels with slope $q$ and reaches phase $c$ on the rear, measured from the
upper-left corner of a pitch-$p$ pixel.

$$
\mu=s\cdot N,\qquad q=-\frac{(s\cdot R_s,s\cdot D_s)}{\mu},\qquad
c=\big[(p/2,p/2)+o+zq\big]\bmod p .
$$

Here $o$ is the offset of the front lattice. The componentwise remainder is
intentional. The ray can come from a pupil several pixels away. The front sheet
extends past the active region by one spare row or column beyond the largest
integer displacement on each axis. The viewer withholds predictions where the
finite field or supported angles run out. The spare border reduces edge errors,
but an exactly periodic wave field still neglects tails from distant missing
pupils.

## A finite-distance pupil model

For each event we need a vector $h$ of nonnegative fractions over the
$M^2$ printable rear tiles in one pixel. Their sum is one. We use a scalar
Fresnel expansion about the actual oblique ray. This retains the different
radial and tangential scales at oblique incidence. The derivation starts from
the [angular-spectrum expansion](https://interactivetextbooks.tudelft.nl/interactive-optics/content/Chap6_Diffraction/DiffractiveOptics_2022_01Clean.html)
and the square aperture case of [Fresnel diffraction](https://www.nist.gov/publications/algorithms-fresnel-diffraction-rectangular-and-circular-apertures).
All lengths below are in mm, all spatial frequencies in cycles per mm.

For carrier direction cosine $u=\mu q$ and transverse frequency $f$, free
propagation has phase $2\pi z\sqrt{1-|u+\lambda f|^2}/\lambda$. Its linear
term displaces the spot by $zq$. The quadratic term is
$-\pi\lambda f^\mathsf{T}Bf$, with

$$
B=\frac{z}{\mu}(I+qq^\mathsf{T}).
$$

The intensity transfer at frequency $f$ is the product of the propagated
field with its conjugate, integrated over a frequency offset. Substituting
the quadratic phase converts it to the Fourier transform of two copies of
the pupil displaced relative to one another by $\lambda Bf$. For a square
opening of side $a$, their overlap is a rectangle. Its normalized transform is

$$
w_i=\max(0,a-|(\lambda Bf)_i|),\qquad
T_\lambda(f)=\prod_{i=1}^2\frac{w_i}{a}\operatorname{sinc}(w_i f_i),
\qquad \operatorname{sinc}(x)=\frac{\sin(\pi x)}{\pi x}.
$$

At zero frequency the expression is one. At zero wavelength it becomes the
geometric square. At finite wavelength, a smaller pupil can broaden the spot.
The code uses an illustrative, photopically weighted mixture at 460, 550 and
620 nm with weights 0.08, 0.67 and 0.25. A measured spectrum can replace these
weights in the Python API.

A small angular disk of radius $\rho$ radians maps to an ellipse by the
linearized perspective projection. Its shape matrix is
$G=(z/\mu)^2(I+qq^\mathsf{T})$. The Fourier multiplier for a uniform disk is

$$
x=2\pi\rho\sqrt{f^\mathsf{T}Gf},\qquad T_\odot(f)=2J_1(x)/x.
$$

$J_1$ is the first-order Bessel function. The value at zero is one. This
averages intensities across mutually incoherent source directions. In the
fast model the aperture's transfer function is held fixed across the solar
disk and contributions from different entrance pupils add as intensities.
The independent check below retains their interference.

For independent zero-mean normal errors, multiply by
$\exp(-2\pi^2 f^\mathsf{T}\Sigma f)$. First-order propagation gives

$$
\Sigma=\sigma_r^2 I + \sigma_\theta^2 G+\sigma_z^2 qq^\mathsf{T}
+z^2\sigma_\psi^2(Jq)(Jq)^\mathsf{T}.
$$

$J$ rotates by a quarter turn. The four standard deviations represent lateral
registration, pointing, spacing and common roll. Angular deviations here are
radians. Width bias, rear edge bias, scale and layer twist are tested separately.
Here the pointing error is isotropic in the tangent plane **of the ray**.
A second calculation, selected by `aim_model="mount"` in Python, linearizes
rotations about the two **plate axes**. These are the axes perturbed in
the full assembly trials. For that model the pointing term uses

$$
G_{\mathrm{mount}}=z^2(I+qq^\mathsf{T})^2.
$$

To derive it, rotate the incoming vector by small angles around right and
down, then differentiate its first two components divided by the third.
The Jacobian is $z(I+qq^\mathsf{T})$ times an orthogonal quarter turn.
The two models have identical radial variance. The default design spread
has $1+|q|^2$ times the transverse pointing variance. Keeping this broader
component penalizes tangential crowding. It gives no guaranteed ordering of
image errors. The [rotation test](../tools/tolerance_check.py) perturbs both
axes independently. Its [record](../studies/tolerance-check.json) compares
the resulting covariance and both marginal predictions. For these films
the largest difference between corresponding tile-word transmissions was
under 0.00101. Whole-build tests still use full rigid-body rotations.
An average over damaged builds cannot predict what any single build shows.

The compiler samples harmonics $f=(k,l)/p$, multiplies by the square tile's
sinc factors, shifts to the tile centers, sums harmonics congruent modulo $M$,
then takes an inverse discrete Fourier transform. This is an area integral,
not a point test. A finite cutoff can produce tiny negative masses. They are
recorded, clipped and normalized. Finalists use four times the tile frequency
grid per axis. The browser uses three. Check convergence for new geometries.

## Independent wave and geometry checks

[The second solver](../tools/wave_reference.py) starts from the Fourier series
of the entire coherent periodic aperture sheet and propagates the **complex
field** with the square-root phase. It repeats the calculation for each
direction of a spherical cap, includes the projected-area factor, squares
magnitudes and then sums wavelengths and angular samples. It shares the design
geometry and spectral assumptions, but does not use the overlap transform,
the disk multiplier or the quadratic phase. It also integrates the exact
geometrical area swept by square openings as a separate limit.

On Atlantic events 1, 9 and 21 the finest run used 768 × 768 samples per
period, 100 directions and three wavelengths. Before normalizing it recovered
99.47% of the analytic pupil energy. The largest change after jointly refining spatial
and angular resolution was 0.00267 in total variation. The largest discrepancy
between the finest wave solver and the compiler was 0.00517 in total variation,
and 0.00510 in light fraction on any tested rear pattern. Those are numerical
comparisons on three cases. [Numbers for all refinements](../studies/wave-trial.json)
are retained. For [the wider test](validation.md) the independent solver propagated
all 177 scheduled exposures, including 174 binary frames, then refined
one case for each design. It made no binary threshold errors. Spatial
and angular refinement are recorded separately in that survey. A
[solar profile study](solar-shape.md) also replaces the Sun's ephemeris
and the uniform-disk assumption at all ten plates. A second [two-stage propagation](../studies/gate-wave.json)
checks the filtered design at every intended center.

## Radiometry

Lux is incident illuminance. cd/m² is outgoing luminance. Let $D$ be direct
normal illuminance, $S$ diffuse illuminance incident on the plate and $V$
illumination of the viewing side. Let $b=10^{-\mathrm{OD}}$ be the black
transmission, $d$ the difference between clear and black transmission and
$F=(a/p)^2$ the fraction of open front area. For a rear pixel with binary
tile word $m$, let $A$ be its mean open fraction and $T=h\cdot m$.
The fast model uses

$$
L=\frac{\rho_v V+\tau\{D\mu[b(b+dA)+Fd(b+dT)]
+S(b+Fd)(b+dA)\}}{\pi}.
$$

The diffuser transmits $\tau$ and reflects $\rho_v$, both Lambertian.
The diffuse term assumes uniformly sampled phases. Leakage through nominally
opaque film is treated as an incoherent pedestal. When everything is clear
the equation reduces to the product of the sheet transmissions and the
illumination. Without a direct beam the time-dependent channel disappears.
Viewer light adds a constant that reduces contrast.

For mean bright and dark luminances $L_1,L_0$ evaluated at zero viewer light,
a requested ratio $R_c>1$ gives an explicit upper budget for ambient light

$$
V_{\max}=\frac{\pi(L_1-R_cL_0)}{(R_c-1)\rho_v}.
$$

Take the smallest budget across the requested frames. A negative result
means that shading the viewer alone cannot meet the target. This calculation
assumes fixed front illumination. It does not predict the weather.

## Programming an overcast sky

For diffuse light, the angular average of the mask is itself an image.
The [fixed-area encoder](capacity.md) uses the number of clear tiles per pixel
to draw the same letter everywhere. It clips those counts first to keep both
the nominal and training direct responses in tolerance.

The overcast simulator goes beyond the uniform approximation. Each front
surface element at transverse separation $r$ from a rear tile contributes a
view factor $z^2\,dA/[\pi(z^2+r^2)^2]$. The integral covers all printed front
pupils. It uses a relative sky radiance proportional to $1+2\sin e$ above the
horizon and zero below it, with $e$ the elevation of a sky direction. This
is the [traditional overcast distribution](https://escholarship.org/content/qt6gj4h932/qt6gj4h932_noSplash_e61a79ad1ee125120bc5d13071159b6a.pdf).
It is normalized to the input diffuse illuminance on the plane. Square
openings are integrated by tensor quadrature, the finite array by linear
convolution and the tile centers by interpolation. Changing from five to
nine spatial samples per pitch and from two to four pupil quadrature nodes
per axis changed the brightest absolute pixel difference by 0.001033 cd/m²
on the letter example at 18,000 lx diffuse and 25 lx at the viewer.
[Reproduce the numerical check](../tools/tolerance_check.py) with
`python tools/tolerance_check.py editions --out refined.json`. That is discretization evidence only.

The sky image is sensitive to a shaded portion of the sky, reflections from
nearby buildings and the observer's hood. The demonstration assumes an open
sky and only 25 lx at the viewer. Its overcast preset uses this calculated
field. The regular playback uses the fast phase average for the sky.

## The receiver is part of the geometry

All nominal image predictions integrate at the rear patterned plane. Place
the first scattering surface there. A clear backing between the two planes
allows extra propagation. For thickness $u$ and refractive index $n$,
Snell's law applied to the transverse direction cosines gives an additional
chief-ray displacement

$$
\Delta c=\frac{u q}{\sqrt{n^2+(n^2-1)|q|^2}}.
$$

The [parallax test](../tools/receiver.py) first computes the incident light
on a finer grid, clips it with the binary film, then moves the transmitted
power across the **actual** neighboring pixel boundaries. It omits additional
diffraction after the rear film, internal reflection, lateral diffuser blur
and changes to the diffuse background. At $n=1.5$ the Sun and cloud example
loses or gains up to 0.616 of a direct pixel signal with 1 mm of backing.
With a 0.025 mm support the largest change there is 0.00801. Across all ten
films at the finer quadrature, the worst value is 0.0185 on Postmarks.
The paired lighthouse is less sensitive at 0.000069. These are
[center-sample sensitivity tests](../studies/receiver.json).
The gallery geometry is less sensitive than the brighter clear-sun plate.
Use a direct coating if possible and measure the actual separation and blur
on a sample. A [mirror-cell insert](screen.md) addresses the separate problem
of light distribution *after* the first diffuser.

## What remains outside this model

* Weather changes, nongray inks, angular transmission, polarization, reflections,
  film curl, a substantial solid gap, grain and dirt can all change the result.
* A diffuser in contact will show moving bright subpixel spots. All principal
  image metrics integrate one pitch at a time. They do not measure visual
  acuity or predict an observer's contrast sensitivity.
* White-on-black diagrams are film positives. The simulator displays an amber
  false color. The physical code is monochrome.
* A refractive sheet in the gap changes transverse travel and diffraction.
  Keep coatings facing an air gap, or rederive the transfer with Snell's law.
  The optional third layer is a zero-thickness research drawing.

Only view an attached diffusing screen. Never look at the Sun through an
aperture or transparency. See [NASA's projection safety guidance](https://science.nasa.gov/eclipses/safety/).
