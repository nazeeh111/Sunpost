# A fourth image under clouds, for any sunny movie

Can a single pair of films carry three arbitrary animations and a separate
overcast picture? For this schedule and illumination, **yes in simulation**.
The useful trick is to pair a direct bit with a copy of its inverse. Printing
a new story swaps the open region of each pair without changing its clear area.

[Edit the 22 inputs](../Studio.html) · [Read the design](../editions/duplex/report.json) ·
[Inspect the films](../editions/duplex/fabrication/BUILD.md)

## What to try

Select **Lisbon**, invert a frame and watch the other readings. Move the
pointer over one pixel. Its rear print contains 52 × 52 tiles. The amber
openings controlled by the selected frame trade places as you draw. The total
number of openings stays the same. Switch to **Overcast** and change a pixel
there. This time its area changes. The sunlight pictures leak slightly into
one another. Each input remains separately programmable within the bounds below.

The editor works locally. It can import PNG, JPEG and WebP stills in filename
order or accept hand-drawn frames. A saved draft contains all 22 images.
A print kit contains that draft, 22 binary PGM images, an input job, a signed
mapping, the registered SVG positives, support geometry and the schedule.
The printed pattern in an earlier release cannot change. A new story needs
a new rear print. The front film, spacing and mount stay fixed.

The supplied plate is 272.6 × 184.4 mm with a 13.185 mm air gap. The same
copy in Reykjavík, Lisbon and Dakar serves seven appointments per city,
at common UTC times from 12:25 to 13:37 on 21 June 2027. The overcast
prediction uses a fully diffuse sky in the same local coordinate system.
No date sensor distinguishes one cloudy day from another.

## The guarantee, with its units

At one pixel there are 22 binary inputs, so there are $2^{22}=4,194,304$
possible histories. The same design works pointwise across all 1,440 pixels,
giving 31,680 independently assignable source bits. The codebook is fixed
before selecting these bits. All claims here concern the **model**, at the
active film, without the optional gate or mixer. The 3,893,760 printed tiles
are a separate count.

| Condition | Direct white fraction, at least | White to black ratio, at least |
|---|---:|---:|
| Nominal sun, event centers | 0.95824 | 5.71 |
| Sun with the specified design spread and time averaging | 0.92963 | 4.79 |
| Fully diffuse overcast, across all positions | — | 1.98 |

These limits are rounded down. Ratios use 80,000 lx direct normal, 8,000 lx
diffuse and **15 lx** on the viewing side in sun. Overcast uses no beam,
18,000 lx incident diffuse and **10 lx** on the viewing side. This needs a
deeply shaded observer. Brightness under cloud is low. The least luminous
allowed white is about 7.43 cd/m² and the brightest black about 3.75 cd/m².
The actual lighthouse artwork has a mean ratio of 2.31, with worst white
divided by worst black about 2.06. The example's minimum direct **mean class**
ratio is 8.96. These numbers answer different questions.

Direct ratios compare the weakest possible white to the strongest possible
black in the same exposure. The sky bound uses a **single** threshold across
every location on the film, including corners. Images can be picked adversarially.
Averaging over the modeled assembly distribution does not warrant the same
rating for every physical object. Changes to the incident illumination, hood
or diffuser call for recalculation. See [photometry](optics.md).

## How to write any histories

Let $y_0$ be the overcast pixel and $y_1,\ldots,y_K$ the sunny bits. A tile
labeled $+i$ prints $y_i$ and one labeled $-i$ prints $1-y_i$. A zero prints
$y_0$. Reserve equally many tiles of each sign for a given $i$. The positive
groups contain $B=722$ tiles and the negative groups another 722. That leaves
1,260 for the overcast image. The number of clear tiles in a pixel is

$$
B+(2704-2B)y_0\in\{722,1982\}.
$$

Under a phase-uniform sky this count is all that matters. In an actual finite
field, a ray near an edge may see less sky. We still need to bound every
other bit's influence. The optimization keeps paired tiles near one another
to reduce that difference. It penalizes complements that fall on the strongest
parts of their own direct spot. This is a weighted matching problem after the
primary regions have been chosen.

### Exact extrema without enumerating movies

For **one observation**, sum the nonnegative optical weights over each group.
Call the sums $a_i$ for $+i$ and $b_i$ for $-i$. Put the sky group in $a_0$
and set $b_0=0$. For any input word the open weight is

$$
R(y)=\sum_{i=0}^K\big[b_i+(a_i-b_i)y_i\big].
$$

When the requested bit $j$ is one, the smallest attainable signal is

$$
W_j=a_j+\sum_{i\ne j}\min(a_i,b_i).
$$

Set each free bit to choose the smaller term. This attains the bound. Flipping
every input flips every tile, so the greatest signal with $y_j=0$ is total
weight minus $W_j$. This argument also works when fixing *two* adjacent bits
to white. Include both positive group weights, then minimize over the rest.
If two input movies both keep a pixel lit, the reserve for the neighboring
times prevents it from briefly displaying the cloud image.

The [compiler](../src/sunpost/duplex.py) normalizes binary64 row weights as
exact dyadic ratios. It rounds the direct hit down once in units of $2^{-30}$
before accepting an error budget. The sky computation uses real-valued
finite-array view factors at **every** pixel. Its radiometric coefficients and
ratios are floating point. The [independent evaluation](../tools/duplex_study.py)
instead constructs the affine map using the signed response of each input.
It prints a worst-case word for each row and re-evaluates the extrema. Increasing
the spatial and pupil quadrature changes the sky ratio from 1.982365 to
1.982611. [Detailed results](../studies/duplex-study.json)

The editor uses the same affine principle to update a preview after a stroke.
The intermediate frames use fresh optical samples at one-minute intervals on
this schedule. No image interpolation is used. SVG export separately constructs
each tile from its signed label, joins equal runs and mirrors the rear print.
Its downloadable inputs can be recompiled in Python. No Rattle executable
runs inside the page.

### Motion changes the answer

In [15 design trials](../studies/duplex-search.json) the optimizer varied
pitch, opening, orientation, gap, grid and how much area was kept for motion.
The first geometry without extra protection left as little as 20.86% on
the two primary groups between frames. That diagnostic concerns those groups
alone. Including all other groups, the worst attainable hit was 21.08%. The
search maximized worst sky ratio among candidates with at least 90% on the
adjacent positive groups at the sampled times and a direct ratio of at least 4
on both nominal and averaged rows.

The fourth geometry won that screen. The final fit used eight subdivisions
per interval, a 0.092 bridge error target and a finer optical cutoff. An
independent [32-subdivision scan](../studies/duplex-study.json) evaluates
594 samples including repeated endpoints. If both enclosing frames request
a white pixel it receives at least 90.885% of direct power at these samples,
whatever the other inputs. A common black gets at most 9.115%. For the
actual artwork the largest sampled loss averaged over persistent white
pixels is 7.19%. [Motion record](../studies/motion/duplex.json)

That scan is sampled. A subsequent [continuous timing study](fades.md)
bounds both steady and changing pixels for every possible film on this
code. A [second print](synchrony.md) reduces timing error under translation.
The [registration study](alignment.md) isolates displacement at the
scheduled centers.

## How much stronger could the cloud picture be?

A second limit applies to **any** encoder on these tiles with independent
single-pixel signals. It does not assume the signed construction. The
argument even allows continuously variable tile transmission.

Take the word demanding every sunny bit white and the sky bit black. Denote its
tile transmissions by $m_t\in[0,1]$. Each normalized direct row $h_i$ must
satisfy $h_i m\ge 1-e$ at tolerated error $e$. A normalized sky sensitivity
vector $c$ gives the sky transmission $c m$. Let $B_c$ be the smallest
such value. Then a dark sky pixel must sometimes pass at least $B_c$. For
the all-black direct word and a white sky pixel, complement the mask. The
same calculation shows that this white sometimes passes at most $1-B_c$.
Choose two distinct pixels for these opposite words. Independence lets the
artist demand both simultaneously.

For any nonnegative row multipliers $\lambda_i$ we have the computable bound

$$
B_c\ge (1-e)\sum_i\lambda_i-
\sum_t\max\!\left(0,\sum_i\lambda_i h_{it}-c_t\right).
$$

Multiply the direct requirements by their weights and add. Subtract the
largest possible excess over the sky cost, using $m_t\le1$ on each tile.
A linear program proposes the weights. Checking the inequality requires
no optimizer. The [replay](../tools/duplex_limit.py) rounds each direct
weight **up** in units of $2^{-32}$ and each sky cost in tile equivalents
**down**, normalizing each dyadic input row by its exact sum. The direct
requirement rounds up to the next integral unit because a binary mask gives
an integer dot product on these rounded rows. This last rounding step is
specific to binary tiles. Multipliers use units of $2^{-12}$. Integer
inequalities and real-valued light conversion remain separate.

| Direct constraints at 10% error | Necessary clear area for all-white sun, in binary tiles | Ceiling on worst sky ratio |
|---|---:|---:|
| 21 nominal and 21 averaged rows | ≥521 | 2.724 |
| The same plus 126 interior samples with stable pixels | ≥618 | 2.325 |

The count bound uses a uniform cost per tile. The ratio ceiling instead uses
the actual sky weights at column 48 row 1 and column 25 row 24, including
the viewing-side background. Adding intermediate persistence constraints is
valid because the all-white word is white throughout. The bound for the
second row and this code's 1.982 result give a finite interval for the best
worst-case ratio. This is a limit at a fixed geometry and fixed illumination.
The [center-only](../studies/duplex-limit.json) and [motion-constrained](../studies/duplex-limit-motion.json)
records supply actual dual multipliers, integer numerators and Rattle stream digests.
The displayed ceilings apply to the binary calculation. The unrounded
dual inequality also holds for gray transmission.

## Verification and reproduction

The [paired AnTT statements](../theory/paired/Lib.antt) prove the lower
bound, its attainment, complementary sum, two error bounds and area invariance
for lists of nonnegative group masses. Both standalone kernels checked the
library and its dependencies. [Kernel receipt](../studies/theory-paired.json)
The [Rattle receipt](../editions/duplex/rattle.json) covers 1,717,040 signed tile
choices on distinct source histories, 635 counts, 42 direct hit inequalities
and one conservatively rounded check of the computed sky contrast against
1.85. Python groups the weights, computes the worst words, reads the printed
pattern and packages the comparisons. See the [trust boundary](proof.md).

```sh
sunpost compile examples/duplex.json -o base
sunpost duplex base examples/frames/beacon.png --limit .084 \
  --bridge .092 --segments 8 --minimum 1.85 -o paired
sunpost studio paired -o my-studio.html
python tools/duplex_search.py editions --out search.json
python tools/duplex_study.py paired --out paired-check.json --motion moving.json
python tools/duplex_limit.py paired --replay studies/duplex-limit-motion.json \
  --out upper-check.json
python tools/check_theory.py --paired --antt "$ANTT" --lib "$ANTT_LIB" \
  --core "$ANTT_CORE" --work paired-build --report paired-kernels.json
```

Use `--rattle verification/sunpost-check` on supported systems with
`sunpost verify paired` or `tools/duplex_limit.py` for an executable replay.
A kit downloaded from the editor includes a `README.txt` with the exact
commands to compile its edited source. Use the edited paired output for
printing. The intermediate base lacks the weather image.
