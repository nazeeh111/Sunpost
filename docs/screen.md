# Two accessories and their costs

The two-mask result uses neither accessory. The third mask goes **inside**
the optical gap of [Clear Atlantic](../editions/atlantic/fabrication/BUILD.md).
The reflective cells go **after** the contact diffuser of
[Gallery](../editions/gallery/fabrication/BUILD.md). The drawings fit
different plates. Combining them would need a new optical calculation.

## Why a background picture can repeat at sea

The direction that selects an image can occur again. For a fixed UTC,
invert the plate's two lateral slopes to reconstruct a line of sight in
local east, north and up. Remove the model's atmospheric deflection by scalar
root finding, then remove solar parallax. Matching the east component of
the geocentric direction determines at most two hour angles away from the
poles. For each, rotate the north and up components back to obtain the
latitude. Longitude follows from Greenwich hour angle. Reproject the result
to reject spurious branches. [Inverse calculation](../src/sunpost/atlas.py)

Periodic pixels add more repeats. Adding $(i,j)p/z$ to the slope for
integer $i,j$ moves the spot by a whole number of pitches. The address
within the pixel stays the same. The blur and absolute light level can
change. Limit the search to the front sheet's supported angular field.
On the Atlantic plate, Lisbon at 13:01 UTC has fifteen alternative coordinates
at the same instant. Across the 21 appointments there are **318** alternate
site-time observations. This includes ocean locations and repeated
geographies. These are discrete phase matches, not a catalog of all places
where someone could recognize the image.

## A third pattern within the air gap

A gate at a fraction $f$ of the air gap sees a displacement of only
$f(i,j)p$ between phase matches. If either component fails to wrap at that
plane, the gate can discriminate. Exact input-field repeats are inseparable.
The [gate search](../src/sunpost/gate.py) tries 18 distances. For each it
solves a continuous relaxation penalizing power on repeats, rounds to
binary openings and checks the intended illumination constraints.
Recheck the minimum after rounding. Power here is the fraction incident
on an ideal transparent gate before the additional film losses.

| Field | Intended minimum over 75 samples | Repeats under 10% | Brightest repeat |
|---|---:|---:|---:|
| Nominal | 96.72% | 240 / 318 | 84.98% |
| With the stated design spread | 94.53% | 232 / 318 | 81.78% |

[Gate study and locations](../editions/filter/gate.json) ·
[Optional film and spacers](../editions/filter/BUILD.md)

The chosen gate is one quarter of the way through the 10 mm gap. Over the
75 intended samples the optical model includes the intermediate times.
The [separate wave experiment](../tools/gate_wave.py) propagates the complex
field to the gate, applies the binary amplitude pattern, then propagates
to the image plane. At the first resolution all 21 intended centers
reproduced their target bits. The largest pixel error was 0.04667.
Nine repeats were sampled across the full range of gate predictions.
A second run refined three intended and three repeat cases.
[Wave data](../studies/gate-wave.json)

The gate drawings assume an ideal zero-thickness film. A transparent
carrier changes lateral displacement, focus and mechanical spacing. Its
measured thickness and refractive index are needed before adapting this
drawing. The filter is a partial suppression experiment. Anyone who knows
the required incident field can reproduce that illumination.

## Why a plate can be readable from far away and poor up close

A bare pixel integrates power over a square pitch. Within it there can be
a tiny, bright moving spot. In one bright Lisbon pixel of Gallery, row 16
column 30 from the top left, the brightest subcell is **102.22 times**
the pixel mean. A 5.25 mm-deep square mirror well after the first Lambertian
screen, with a 3 mm opening and a second diffuser, reduces the simulated
peak to **1.16 times** the new mean. The new mean is only about half as
bright. This calculation excludes viewing-side light. The effect can be
examined in the Gallery pixel view.

The [insert](../editions/screen/BUILD.md) has 1,440 wells on 3.2 mm centers
with 0.2 mm walls. The delivered STL and DXF agree on 153.8 × 96.2 × 5.25 mm
overall. Mesh checks exercise the topology, edge pairing and volume
(9,636.69 mm³). The walls require sufficiently reflective, opaque
surfaces and accurate internal corners. A rough black printed grid would
absorb the light needed for mixing. No surface treatment has been tested.

### Computing the transport

Model each emitting subcell of the first diffuser as a uniformly bright
Lambertian patch. A point on it gives the unreflected parallel-plane
kernel at separation $h$ and transverse offset $(x,y)$

$$
F_h(x,y)=\frac{h^2}{\pi(h^2+x^2+y^2)^2}.
$$

Unfold reflections in the square walls into an infinite grid of mirror
images of the output face. Image $(i,j)$ has weight $\rho^{|i|+|j|}$
and its coordinates flip for odd reflection counts. The idea is related
to [Cheng and Chern's hollow light-pipe analysis](https://doi.org/10.1364/JOSAA.23.000427).
A useful separation identity avoids a four-dimensional area integral for
every pair of rectangles. Write

$$
F_h(x,y)=\int_0^\infty e^{-t} g_t(x)g_t(y)\,dt,\qquad
g_t(x)=\frac{\sqrt{t}}{\sqrt{\pi}h}\exp(-t x^2/h^2).
$$

It follows immediately by integrating $t e^{-ct}$ for positive $c$.
For $\beta=\sqrt{t}/h$ the second derivative of

$$
J(x)=\tfrac12\left[x\operatorname{erf}(\beta x)
+\frac{\exp(-\beta^2 x^2)}{\sqrt{\pi}\beta}\right]
$$

is $g_t(x)$. Endpoint differences of $J$ therefore integrate both the
input and output intervals on one axis. Combine the two axial maps at each
quadrature node and sum. [Transfer implementation](../src/sunpost/mixer.py)

With images kept through $\pm B$ along both axes and depth-to-width ratio
$a$, omitted power is bounded by
$\rho^{B+1}a^2/(a^2+B^2)$. Any omitted ray has at least $B+1$ reflections
and shifts at least $B$ clear widths. Integrate the radial kernel outside
that circle. The refined calculation uses $B=56$ and a nominal reflectance
of 0.92. Its image tail bound is below 0.000009. The exit diffuser transmits
0.65. The [independent ray check](../tools/screen.py) launched 1,048,576
scrambled Sobol rays from **each** of three input patches. Power discrepancies
were under 0.000006. The largest total variation distance between the
normalized output maps was 0.00663. These numerical checks say nothing about
the specularity of a fabricated coating. [Results](../studies/screen.json)

### Reject a design that blinks

A check only at scheduled centers accepted a [postcard insert](../studies/screen-postcard-center.json).
Across the intervening path it kept as little as 49.2% of peak open-field
transmission. The production export now tests the path and rejects that
[design](../studies/screen-postcard-reject.json). The regular Atlantic and
Brighter Atlantic geometries also clip the moving spot. Their minimum-to-peak
ratios are 33.56% and 18.72%. This is why the well plate has its own tilt,
spacing and front film.

The [search](../studies/well-search.json) and [refinement](../studies/well-refinement.json)
favor a path well clear of cell walls. On Gallery, the 450 samples in the
[path calculation](../studies/screen-motion.json) preserve at least 98.31%
of peak. Nominal minimum class contrast changes from 7.01 to 4.31.
The minimum of bright-class signal retained over the frames is 50.55%.
Combining the assembly draws with another uniform offset of up to 0.05 mm
on each grid axis shows how strongly the result depends on the hood.

| Viewing-side lux | 25 | 60 | 90 | 130 | 180 | 500 |
|---|---:|---:|---:|---:|---:|---:|
| Passes out of 512 simulated assemblies | 485 | 485 | 485 | 314 | 0 | 0 |

[Full stress run](../studies/screen-stress.json). All 512 cleared the binary
threshold test. The quality check also demands a 4 to 1 luminance ratio and
at most 10% worst mean class error. Treat 90 lux or less at the viewer as a
design target for this study. Measure the actual light before drawing a
conclusion about a real display.

### Reproduction

```sh
sunpost aliases editions/atlantic --event 11
sunpost gate editions/atlantic -o filter-copy
python tools/gate_wave.py editions/atlantic filter-copy --out gate-wave.json
sunpost mixer editions/gallery -o screen-copy
python tools/screen.py editions/gallery screen-copy --out rays.json
python tools/screen_motion.py editions --out paths.json
python tools/screen_stress.py editions/gallery studies/assembly/gallery.json \
  screen-copy --out wells.json
```
