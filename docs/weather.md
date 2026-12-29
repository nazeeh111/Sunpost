# What happens when a cloud passes?

[Play the one-minute samples](media/Lighthouse.gif) · [Vary the light in Studio](../Studio.html)

At one extreme the Sun selects a different movie in each city. At the
other, the same lighthouse appears in all three. Between those extremes
both signals can be visible. The film has no shutter. Under a changing sky
the second image can bleed through the first.

## An experiment with two light fields

Let $u$ be the weight of the clear-sun preset. Zero is fully overcast and
one is clear. The experiment superposes two specified light fields. It
does not predict how actual clouds scatter light or how often the displays
will work at each site.

| Illuminance in lux | Cloud, $u=0$ | Sun, $u=1$ | Intermediate |
|---|---:|---:|---:|
| Direct normal | 0 | 80,000 | $80000u$ |
| Diffuse on the film | 18,000 | 8,000 | $18000-10000u$ |
| On the viewer's side | 10 | 15 | $10+5u$ |

The clear model includes a phase-averaged diffuse component. The overcast
model integrates the finite sky at each position. The full intensity
distribution of each endpoint is scaled by the table's weights. A uniform
sky of intermediate brightness need not give that distribution.

The average screen luminance is

$$
L(y,u)=(1-u)L_{\rm cloud}(y)+u L_{\rm sun}(y).
$$

Both terms are affine functions of the 22 source bits $y$ on
[the paired plate](duplex.md). This expression acts on **linear light**
before amber tone mapping or exposure changes. In the loop, all three
locations experience the same artificial illumination change over the
72-minute sequence. A common white point for the three views follows the
change and is labeled in cd/m². In Studio the fourth tile shows the pure
diffuse reference. The light slider changes the other three previews
without altering the exported film.

## When can the wrong picture dominate?

For each source bit under test, set that bit to one and choose all
others to minimize the result. This gives the weakest possible white.
Do the opposite for the brightest possible black. Take the minimum
white and maximum black over all screen positions within each exposure.
For a requested contrast $R$, a sufficient common threshold exists if

$$
F_j(u)=\min_{x,y:\ y_q=1}L_{j,x}(y,u)
       - R\max_{x,y:\ y_q=0}L_{j,x}(y,u)\ge0
$$

when evaluated separately for a fixed exposure $j$ and desired bit $q$.
Here $q$ is that exposure's selected sun bit, or the overcast bit in the
second test. The implementation takes the worst **within-exposure** result
over the whole schedule. For ratio one, strict positivity is required
to separate the two classes.

A minimum of affine functions is concave, as is the negative of a maximum.
Thus the weights satisfying the contrast requirement form an interval.
If the requested endpoint passes and the opposite endpoint fails we
can bisect from the passing side. The [program](../src/sunpost/mixture.py)
uses 22 steps. It reports the connected interval adjoining the requested
endpoint. This is an all-artwork bound. Particular movies can remain
recognizable well past these thresholds.

| Condition, for all binary artwork at the scheduled centers | Clear-sun weight sufficient |
|---|---:|
| Lighthouse at 1.85 to 1 or better | Up to 0.60% |
| Lighthouse white strictly brighter than black | Below 8.14% |
| Movie white strictly brighter than black | Above 13.49% |
| Movie at 4 to 1 or better | At least 71.57% |

A residual direct component of roughly 481 lx is enough to reach
the worst-case lighthouse limit at 1.85 to 1. The intervening region
is where the artist can choose whether the two images fight or
blend. The data do not certify the weather at any location.
[Envelope and sampled ratios](../studies/mixture.json) ·
[Film and exposure trace](../studies/mixture-playback.json)

```sh
sunpost weather editions/duplex --steps 50 --out light-mix.json
python tools/mixture_movie.py Studio.html editions/duplex \
  --out cloud-passage.gif --report exposure.json
```

Use `--sun-ratio` or `--sky-ratio` on the first command to change a target.
The angular response matrices, incoming directions and mounting angles
stay fixed in this experiment.
