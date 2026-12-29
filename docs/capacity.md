# How many pictures can sunlight select?

A display has at least three different limits. How many independently chosen
pictures can a mask store? How close can their solar directions be? Can a
viewer tell bright from dark in the surrounding light? A city count by itself
answers none of these questions.

The results below concern a static, memoryless display, a specified viewing
configuration, equalized direct illumination and bounded linear intensity
transmission. A clock, tracking device, chemical memory or a local environmental
cue would change the problem. There is no universal finite bit count for an
unspecified object of unbounded size, precision, exposure and collection area.

## 1. A direction is an address

Let $s$ denote a direction and $t(s)$ the normalized direct power delivered to
one output pixel by that direction. Normalize so $0\le t\le1$. An extended Sun
with angular probability density $f_i$ produces $y_i=\int t(s) f_i(s)\,ds$.
For two appointments,

$$
|y_i-y_j|\le \int (f_i-f_j)_+ = \tfrac12\int|f_i-f_j|
=\operatorname{TV}(f_i,f_j).
$$

TV, or total variation distance, is the largest fraction of light that a
selector can distinguish. The inequality follows by integrating only where
the difference is positive and setting transmission there to at most one.
Equality for this pair is attained by an ideal selector of that set.
Common downstream stochastic blur cannot increase TV. If the desired pixel
values differ by $d$, the larger of the two absolute errors is at least
$\max(0,d-\mathrm{TV})/2$. Equal light fields demanding opposite binary values
force at least 50% error at one appointment. The theorem does not prevent a
change in absolute brightness if incoming power changes.

For two uniform disks of equal angular radius $\rho$, small separation $D$
and $u=D/(2\rho)$, the normalized intersection of two circles gives

$$
\mathrm{TV}=\frac2\pi\big(\arcsin u+u\sqrt{1-u^2}\big)
\quad(0\le u\le1).
$$

It is one for disjoint disks. The code also evaluates the unequal-radius
circle intersection. This is a tangent-plane model with no limb darkening.
The general TV inequality applies to any normalized radiance distribution.

At a single site neglect declination drift, parallax and differential
refraction over a short interval. A change $\Delta H$ in hour angle gives
$\sin(D/2)=\cos\delta\,|\sin(\Delta H/2)|$. The solar clock turns through
one degree per four apparent solar minutes. At 0.533° diameter, the minimum
separation for a binary change with tolerated error $\epsilon$ solves
$\mathrm{TV}=1-2\epsilon$.

| Error allowed at each end | Angle at least | Equinox minutes | Solstice minutes |
|---:|---:|---:|---:|
| 0% | 0.533° | 2.13 | 2.32 |
| 5% | 0.429° | 1.72 | 1.87 |
| 10% | 0.366° | 1.46 | 1.60 |
| 20% | 0.262° | 1.05 | 1.14 |

These are **necessary** spacings for independently specified opposite values
under the stated response bound. A clock with a gradual fade can be sampled
as often as desired. Increasing its sampling rate does not create new
independent pictures. A path of length $S$ on the sky supports at most
$1+\lfloor S/D_{\min}\rfloor$ such consecutive changes counted as samples
including the first. On a sphere, disks of radius $D_{\min}/2$ about pairwise
separated centers have disjoint interiors. Divide the area of the accessible
region enlarged by that radius by $2\pi(1-\cos(D_{\min}/2))$ for a packing
upper bound, with angles in radians. This bound ignores the mask, viewing
noise and finite light.

## 2. The actual printed channel

Use $K$ for the number of appointments and $n=M^2$ for the number of
printable tiles per image pixel. Row $h_i$ of the $K\times n$ matrix $H$
contains nonnegative fractions of incident direct power summing to one. Its
entries come from the [optical calculation](optics.md). For one image pixel
the mask word $b$ gives the response $Hb$. Different pixels have different
words and share $H$. At tolerance $\epsilon<1/2$, call a chosen subset
independent when **every binary target word** on that subset has a printable
word with every absolute error at most $\epsilon$.

A fixed animation can be much easier. Two identical frames may share one
address. The compiler checks the supplied artwork and separately estimates
the capacity for arbitrary replacements.

### Constructive lower bound

Assign every tile to one event. For that event, the sum of its probabilities
on the tiles it owns is its hit rate. If every hit rate is at least
$1-\epsilon$, print at each tile the desired bit of its owner. The error at
event $i$ is at most the mass it does not own, regardless of all other bits.
This is a simultaneous certificate for all $2^K$ target histories, without
listing them. It applies to the matrix tested, including a specified averaged
matrix when used. It does not imply any worst-case assembly guarantee.

`capacity.py` first tries maximum-probability ownership and greedy subsets.
`joint.py` also tests weighted ownership and local exchanges. For any
nonnegative weights $p_i$ summing to one, the worst hit rate of **any**
exclusive assignment is at most $\sum_t\max_i p_i h_{it}$. Indeed, the
minimum is at most the weighted average and each tile contributes at most
one maximizing term. A linear program searches for useful weights. Its
answer is checked directly. This last upper bound applies to exclusive
decoders only.

### Necessary bounds on arbitrary independent binary frames

* **Storage.** A printed word has $n$ bits. Two target histories cannot use
  the same word when $\epsilon<1/2$, so $K\le n$. With $P$ image pixels the
  rear film stores at most $Pn$ bits for a fixed geometry. The $PK$ independently
  selectable image bits are a different count. If a readout only identifies
  which appointment was selected, its entropy is at most $\log_2 K$ bits per
  observation, even when the picture itself has thousands of pixels.
* **Linear dimension.** With $\gamma=1-2\epsilon>0$, center both the masks
  and the targets at zero. If a nonzero vector $u$ satisfies $H^T u=0$,
  choose target signs to match it. Their weighted signed margin would be
  positive, while $u^THx=0$ for every centered word. Hence $K\le\mathrm{rank}(H)$
  on the selected rows. Numerical rank is reported for diagnosis. It is not
  used as a rigorous bound at a machine-dependent singular-value cutoff.
* **Pairs.** Confusable rows satisfy $\frac12\lVert h_i-h_j\rVert_1<\gamma$.
  No independent subset contains both. Partitioning the rows into cliques
  of that conflict graph gives an upper bound of one selected row per clique.
  A greedy partition suffices. An optimal cover could give a stronger bound.
* **All signs at once.** Every signed vector $u$ must satisfy
  $\lVert H^T u\rVert_1\ge\gamma\lVert u\rVert_1$. Choose the desired signs
  to match $u$ and use $|x_t|\le1$ for the centered transmission
  $x=2b-1$. A violating $u$ identifies a specific difficult word. For
  continuous gray masks this condition is also sufficient. The support
  function of the image of the cube $[-1,1]^n$ under $H$ is
  $\lVert H^T u\rVert_1$. Dominating the support function of the smaller
  cube $\gamma[-1,1]^K$ in every direction is exactly containment of that
  cube. A printed binary mask has the extra integrality constraint.
* **A computable global bound.** Choose independent random signs in that
  necessary inequality. The expected absolute value of each column sum is
  bounded by its root mean square, giving

$$
K\gamma\le\sum_{t=1}^n\sqrt{\sum_i h_{it}^2}.
$$

For a subset of rows the right side can only shrink. Thus the full matrix
bounds all subsets. Applying Cauchy–Schwarz again yields

$$
K\le\frac{n\max_i\sum_t h_{it}^2}{\gamma^2}.
$$

The squared row norm measures concentration. Replacing a tile by many
finer cells does not produce unbounded resolution at fixed physical blur.
For a continuous normalized density $h$ on one period, each tile of area
$p^2/n$ has squared mass at most $(p^2/n)\int_{\rm tile} h^2$. The previous
bound becomes $p^2\max_i\int h_i^2/\gamma^2$. For an ideal geometric square
pupil occupying fraction $F$ of a period, the right side is
$1/(F\gamma^2)$ before any further common blur. That last substitution is
specific to the geometric pupil. Near-field diffraction can produce fringes
and is included in the numerical matrix.

### A joint obstruction that pairs miss

Take three rows $[1,1,0]/2$, $[0,1,1]/2$ and $[1,0,1]/2$. Each pair permits
opposite values at 25% error with gray masks. The target $[1,1,0]$ and
$u=[1,1,-1]/3$ give $\lVert H^T u\rVert_1=1/3$. The worst error must be at
least one third. The gray word $[1/3,1,1/3]$ attains it. This is a regression
test in [test_joint.py](../tests/test_joint.py).

### A numerical study on the Atlantic geometry

The [cadence study](../studies/capacity.json) keeps the three start times,
72-minute span and the *same* 3.2 mm lattice, 0.32 mm aperture and 10 mm gap.
It asks how many **new** binary frames could be programmed at these times.
It uses the marginal assembly model at the specified instants with no
additional hold window. The selected film is not claimed to contain a
different number of frames. The error budget is 10%.

| Minutes apart | Requests | What the computation certifies |
|---:|---:|---|
| 12 | 21 | All 21 by exclusive ownership |
| 9 | 27 | All 27 by rebalancing ownership, minimum hit 90.14% |
| 8 | 30 | Every pair clears the pairwise test. One alternating word needs at least 12.75% error |
| 6 | 39 | Exactly 21. Every other instant gives the twelve-minute construction |
| 3 | 75 | Exactly 27. Every third instant gives the nine-minute construction |
| 1 | 219 | Exactly 27 by the [exhaustive certificate](grid-proof.md) |

The original greedy estimates remain in the raw table. They are 19–21 at six
minutes, 22–27 at three and 21–34 at one. The [nested-grid test](../studies/nested.json)
recomputes the shared rows and verifies their assignments. For the one-minute
grid we additionally rule out all ten-frame subsets per site. This gives a
sharp upper bound of 27. The [clock design](../editions/postmarks/plan.json)
realizes the matching lower bound on the same front film. With
`--independent` a compiler can reserve tile owners for arbitrary input bits.
On this sample the [owner list](../examples/owners.json) is provided to avoid
requiring a solver to rediscover the same assignment.

The [joint witnesses](../studies/joint.json) contain tile owners and signed
weights. The nine-minute margin is narrow. It is a result for a discretized
model, not a recommended tolerance for production. Finer cadences do not
form nested sample sets in general. Spatial aliasing can make their bounds
non-monotone. A different plate, such as the level six-city edition, defines
a different matrix.

### Checking the witnesses without rerunning an optimizer

[An independent replay](../tools/check_capacity.py) evaluates the stored
owners and signed weights at five Fourier cutoffs from three to ten times
the tile count per axis. It rebuilds each row with 524,288 integer quanta
and represents the signed vector with 4,096 absolute units. For a fixed
decoder any hit changes by at most the maximum row total variation. For the
signed test the triangle inequality bounds the change in the one-norm by
twice that same maximum, because the weights have unit absolute sum.
Dividing the deficit by two again makes the same correction sufficient.

At every tested cutoff the corrected ownership hit exceeds 90.11% at nine
minutes. At eight minutes the corrected lower bound on one word's error
exceeds 12.71%. [The full replay](../studies/capacity-check.json) includes
295 integer comparisons executed by the [Rattle program](proof.md). They
test raw ownership against 90% and the signed error floor against 10%.
Python separately checks the corrected 90.11% and 12.71% inequalities.
Truncation of the wave model itself is a separate uncertainty.

The library normalizes stored binary64 weights as exact dyadic ratios when
checking a retained owner assignment or a pair conflict. It converts each
input double to an integer over a common power of two and divides by the
integer row sum. The column-norm upper bound uses upward rounding with
integer square roots. Search heuristics can still miss feasible subsets.
The [threshold tests](../tests/test_capacity.py) distinguish one representable
number below 7/8 from equality at a 1/8 error allowance.

## 3. Why the tile compiler is exact for binary frames

For a desired bit $y_i$ the loss $|(Hb)_i-y_i|$ equals the fraction of
mass delivered by tiles carrying the wrong bit. Exchanging the order of
the finite sums makes the whole loss additive over tiles. At tile $t$, let
$A_t=\sum_{i:y_i=1}h_{it}$ and $B_t=\sum_{i:y_i=0}h_{it}$.

* Opaque costs $A_t$.
* Clear costs $B_t+c$, including a nonnegative price $c$ for unused clear area.

Open the tile exactly when $A_t>B_t+c$. Ties close. This is a global minimum
for the stated separable objective at fixed geometry. It does not optimize
the optics, luminance ratio or worst individual frame by itself. The actual
compiler apportions each row to an integer total $Q$ by largest remainders.
Typical $Q$ is $2^{26}$. The number decreases to keep aggregate questions
inside 32 bits. Each tile error is less than one quantum up to numerical
roundoff. Half the row's absolute sum of differences bounds the change in
transmission for *any* mask. Each Rattle receipt reports the actual largest
such difference.

The diffuse variant requires exactly $k$ clear tiles at a pixel. Sort the
benefits $A_t-B_t$ in descending order and take a prefix of length $k$.
Exchanging any selected tile with an unselected one cannot improve the
objective. The constant fee cancels. As $k$ increases every direct response
is nondecreasing. Each wanted white bit imposes a lower bound on $k$ and
each black bit an upper bound. Intersect these intervals across nominal and
training channels, then clip the requested sky count to the interval.
An empty interval only disproves feasibility **within this order**.

For real-valued source images the optional tone solver relaxes binary
transmissions, rounds them and improves squared error by bit flips. Its
solution is heuristic. The [verified program](proof.md) covers the binary
optimizer and fixed-area comparisons. The accompanying AnTT theorems prove
the finite counting arguments for overlap, ownership, additive loss and
fixed area.

## 4. Light, noise and use

For a fixed direct signal and the same passive background, a finite
brightness ratio bounds usable contrast as in the [radiometry model](optics.md).
A positive receiver noise floor reduces the useful margin further. For example,
if a normalized observer can err by at most $\eta$ at each endpoint and total
error must stay below $\epsilon$, use $\epsilon-\eta$ in the direct test.
That example assumes calibrated direct fractions and a worst-case additive
error. Real photon statistics, spectral response, exposure time and eye
adaptation were not measured. No universal bits-per-second or human
perception claim follows from this study.

## 5. Joint sky and count limits

A scheduled beam and a broad diffuse sky are two different angular inputs.
[Complementary tile pairs](duplex.md) provide a constructive code for 21
independent sunny frames plus one common still. A weighted-area argument
bounds how much contrast any alternative mask could give the still. The
[mixture interval](weather.md) treats partially directional illumination.
The [counting model](noise.md) supplies separate photon-limited bounds on
readable bits under a specified detector model. For the effect of a
nonuniform solar disk on the input-only limit, see [the measured limb
profile comparison](solar-shape.md).
