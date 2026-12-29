# How dark must the viewing side be?

[Panel layout](../hood/parts.svg) · [Assembly guide](../hood/BUILD.md) · [DXF](../hood/panels.dxf) · [SVG](../hood/panels.svg) · [Materials and dimensions](../hood/parts.csv)

**This is a bench enclosure.** The box has a 295 × 290 × 530 mm clear
cavity, about 45.34 litres. An observer or sensor is close to a 10 mm
inspection port. The arrangement trades convenient viewing for isolation
from light on the back of the screen. Both Lighthouse films fit.
There are no measured materials or physical trials.

Keep a fixed, non-see-through diffusing screen in place and cover every
edge and opening outside the image. Never look or aim a camera at the
Sun through the films. No aperture in this housing provides eye protection.
See [NASA's viewing guidance](https://science.nasa.gov/eclipses/safety/).

## A uniform background can overstate contrast

A claimed 10 lux at the viewer side could be evenly spread or concentrated
on only the darkest pixels. Let $W$ and $B$ be the weakest white and
strongest black luminances at zero viewer-side illumination, respectively.
Write $\rho_s=0.30$ for the assumed diffuse reflectance of the screen.
For a requested white-to-black ratio $R$, a sufficient upper bound on
nonuniform incident illuminance at every point is

$$
E\le \frac{\pi}{\rho_s}\left(\frac{W}{R}-B\right).
$$

Give the white point no extra light and add the entire allowed reflected
component to black. The [uniform version](optics.md) adds a pedestal to
both readings and has a different denominator. Applying the stricter
test at every exposure, then taking the smaller allowance of the two
film versions, gives the following limits.

| Test | Pointwise limit | Design target | Estimated maximum with the shade |
|---|---:|---:|---:|
| Sunny, nominal, 4 to 1 | 41.92 lx | 15 lx | 10.67 lx |
| Sunny, averaged, 4 to 1 | 25.63 lx | 15 lx | 10.67 lx |
| Overcast, 1.85 to 1 | 7.40 lx | 7.40 lx | 6.97 lx |

These targets refer to light reaching the **viewing side**. The film side
still receives the specified direct and diffuse illumination. The assumed
exterior field at the inspection port has no direct sun or bright reflections
and satisfies $\pi L\le40000$ lux for **every** arriving direction. A uniform
field of that luminance would give 40,000 lux on an exposed plane. A single
lux measurement cannot verify an angular upper bound for a nonuniform field.

## An upper estimate including repeated reflections

The [search](../tools/hood.py) bounds flux exchange between ideal diffuse
surfaces. The [differential view factor](https://docs.cemosis.fr/ibat/latest/models/heat/radiative-heat-transfer/viewfactor.html)
from one point to an area element is the product of the two incidence
cosines times area, divided by $\pi$ times squared distance. Denote the
exterior bound by $J$, maximum port radius by $a$, least screen-to-port
depth by $d$ and smallest port-edge to side-wall clearance by $s$.
The screen directly receives at most $P=Ja^2/d^2$. For perpendicular walls
the cosine product is at most one half. The port illuminates the most
exposed opaque surface by at most
$G=\max(P,Ja^2/(2s^2))$. The inner cap is coplanar with the opening.
Treat the aperture radiance constraint as applying at the **inner mouth**,
including whatever light arrives from its edges.

The screen also illuminates the walls. The maximum average luminous
exitance $M$ per image pixel is bounded by an all-clear rear film at
normal incidence. With clear transmission $t$, black transmission $b$,
front fill $F$, screen transmission $\tau$ and total nominal incident
illuminance $I$, use

$$
M \le \tau t [b+F(t-b)] I.
$$

A full image pixel spans one pupil period. Under the ideal periodic model
the average entrance transmission is independent of the direction. Under
the geometric sky integral a finite sheet with opaque surroundings can
only remove contributions compared with the infinite periodic array.
The bounds are 161.19 and 32.98 lm/m² in sun and cloud. The screen is
assumed Lambertian. It can have small bright spots inside each pixel.

For side-wall distance at least $m$ from the active image, the geometric
kernel varies across a pixel of pitch $p$ by at most
$(1+p/m)(1+\sqrt2 p/m)^4$. The numerator is proportional to distance
from the side and the denominator is the fourth power of range. The wall
sees the screen in at most half its weighted hemisphere. For a parallel
end cap use $(1+\sqrt2 p/d)^4$ without the one-half factor. Let $K$ be the
larger of these two bounds with the factors included. For the chosen box
$K\approx1.4041$. This protects against concentrating the per-pixel
exitance on the part that illuminates a wall most strongly.

If the largest diffuse exitance of the walls is $U$, and every opaque
surface reflects at most $\rho_w$, then

$$
E \le P+U,\qquad U\le \rho_w(G+KM+\rho_s E+U).
$$

The screen and wall view factors are each bounded by one in this estimate.
Overcounting is conservative. Solving these inequalities gives

$$
E \le P + \frac{\rho_w(G+KM+\rho_s P)}
                     {1-\rho_w(1+\rho_s)}.
$$

For the selected shade at $\rho_w=0.02$, the overcast calculation gives
3.94 lx directly through the opening, up to 2.08 lx more from exterior
light scattered back, and 0.96 lx or less from the screen's own light.
Use unrounded numbers when summing. A 3% wall reflectance at the same
port radiance misses the conservative overcast requirement. The model
excludes pinhole leaks, glossy paths, unbounded hot spots at the port,
vignetting from the frame, obscured sky, material aging and mechanical sag.

## Sizing the enclosure

The [design table](../studies/hood.json) records 2,284,100 size and port
combinations across widths 295–360 mm, heights 210–330 mm, depths
380–630 mm and vertical offsets −125 through +125 mm. The steps are
5, 5, 10 and 1 mm respectively. Of these, 38,002 passed the constraints,
including a 5% light reserve. Choose the smallest internal volume within
this finite family, then the smaller fractional light load. The cavity
has ±1 mm dimensional allowances, ±1 mm per axis on centering, and ±0.25 mm
on port radius. The corner field angle is below 19.67° in this model.

The port is 64 mm above center. As a geometric check the program bounds the
vertical positions of straight, unscattered rays across the full nominal
program, including disk radius and 0.25° of angular allowance. Their
projected vertical envelope misses the opening by at least 8.05 mm under
the stated dimensions. A different date, faulty screen or different
optical assembly changes this result. Use the screen precautions regardless.

## Independent enclosure calculation

The [second program](../tools/hood_check.py) first parses the actual SVG and
DXF separately. It checks all six outside contours, the two inside cuts,
the plate collar, stock clearance, units, dimensions, port orientation
and the panel list. The recovered geometry defines a rectangular enclosure.

For each surface patch the program computes the projected solid angle at
the center of every other noncoplanar patch. For ordered unit directions to
the vertices, add the edge angles multiplied by the corresponding unit
cross-product normals. Half this vector dotted into the receiver normal,
in magnitude and divided by $\pi$, gives the view factor. See
[Arvo's polygonal vector irradiance construction](https://www.cs.cornell.edu/courses/cs667/2005sp/readings/ArvoThesis.pdf#page=51).
The circular port uses independent radial Gauss quadrature and periodic
azimuths. Subtract its contribution from the enclosing opaque patch.

The solver iterates $E=E_{\rm port}+F(M+\rho E)$ with a uniform
maximum-emission screen, a dark screen control and spatially varying wall
illumination. It holds outgoing light constant over each patch. In the finest
grid each screen pixel is one patch. The largest closure error before
removing the port was $2.23\times10^{-16}$ at that resolution.

| Screen grid | Peak in overcast mode |
|---|---:|
| 12 × 6 | 3.6597 lx |
| 24 × 15 | 3.6611 lx |
| 48 × 30 | 3.6620 lx |

The final 2,285-patch calculation gave 3.8688 lx in sun and 3.6089 lx for
the dark screen. These estimates at nominal dimensions fall below the
conservative limits. The [comparison](../studies/hood-check.json) tests
the calculation. A measured screen, actual room and material samples
are still needed to validate a physical shade.

```sh
python tools/hood.py editions/duplex synchronized/plate --out shade-model.json
python tools/hood_cad.py shade-model.json --out shade-parts
python tools/hood_check.py shade-parts shade-model.json --out shade-check.json
```
