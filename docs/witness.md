# Which frame is actually lit?

An installation can look plausible while displaying the wrong frame.
**Observatory** adds an 18-cell reference row below the artwork of the
[annual clock](meridian.md). A single measurement can identify a
well-separated frame, test the predicted contrast and detect disagreement
with the rest of the screen. The reader needs neither a timestamp nor
the location. It does need a calibrated, unsaturated response and an
absolute measurement-error allowance.

[Instrumented print](../meridian/observatory/film-pair.pdf) ·
[Reader code](../src/sunpost/witness.py) ·
[Experiment record](../meridian/readback/readback.json)

## Try a damaged instrument

![Synthetic perspective photograph of a simulated plate with a damaged reference cell](../meridian/readback/one_bad_cell.png)

This is synthetic data. The print is eighteen cells across and eleven down.
One probe has been replaced. Use **Read a plate** in
[Fieldbook](../Fieldbook.html). Choose **Photograph** and open
[the image](../meridian/readback/one_bad_cell.png). Mark the active
corners in clockwise order beginning at the top left. Include the strip.
For a repeatable test use the four pixel-edge positions below.

```sh
sunpost annual read meridian/observatory \
  --image meridian/readback/one_bad_cell.png --epsilon 0.02 \
  --corners 44 40 951 67 908 665 69 610
```

Expect **separated, slot 3**, the northern noon frame. Run the identical
command on these other synthetic inputs.

| File | Expected outcome |
|---|---|
| [Intact](../meridian/readback/intact.png) | Slot 3, lower contrast ratio above 3.30 |
| [One bad reference cell](../meridian/readback/one_bad_cell.png) | Slot 3, lower ratio above 3.65 |
| [Artwork changed](../meridian/readback/held_out_mismatch.png) | Spatial mismatch, at least nine inconsistent pixels |
| [Direct light removed](../meridian/readback/no_sun.png) | Unresolved |
| [Clipping](../meridian/readback/clipped.png) | Clipping risk |

The floor can rise after damage. A conspicuous outlier can eliminate
several bad-cell explanations. That changes the uncertainty interval,
even though the underlying light has not improved.

### Measure a real print

1. Use a non-see-through contact diffuser. Aim a camera at the diffuser
   only. Shield the edges. Never aim it through the plate at the Sun.
2. Use a fixed exposure, a stable camera and no automatic tone mapping.
   Include the entire active area. Use at least eight image pixels per
   cell edge. Check for clipping and for a linear response with independent
   dark and uniform-light controls. Determine the worst plausible error of
   a cell mean from repeats. A standard deviation is not a hard bound.
3. For opaque 8-bit sRGB, the reader inverts the sRGB transfer curve and
   combines the channels. For linear image values use `--linear`. Use
   the CLI for 16-bit grayscale. A projective map rectifies the quadrilateral,
   then a 48 × 48 quadrature samples each cell including its margins.
   A missing corner list assumes a perfectly cropped active area.
4. Alternatively supply a JSON array of 18 linear readings with
   `--readings values.json --epsilon E`, in the same units as the
   measurements. Image errors are relative to a full digital scale of one.
   Treat a camera’s unknown processing, flare and quantization as potential
   contributions. Include an allowance for integration error. Check
   independently that the common-response assumption is credible.

If a result is unresolved, retain the capture and inspect a dark control
and a uniform exposure. Do not lower the declared error just to obtain a
frame. An inconsistent capture may reject a model. A consistent capture
cannot establish that all its assumptions hold.

## How a row predicts any possible image

Write a pixel’s binary history as ten bits $z_j$, one for each frame.
Suppose every cell shares the linear response

$$
L(z)=b+\sum_{j=1}^{10}w_jz_j,
\qquad b\ge0,\quad w_j\ge0.
$$

At one exposure, the weights include cross-talk and background paths
that repeat across cells. If the same mask is unevenly lit, or if local
spots spill between pixels in ways that depend on the neighboring image,
the model can fail. All 180 artwork pixels are reserved for a separate
consistency test.

The first printed cell has history all zero and the last all one. The
16 others carry a signed code. Let $P$ contain the 16 sign vectors of
length five with positive coordinate product. Form $X$ from the ten
different pairwise column products of $P$, flipping fixed signs as in
[the generator](../src/sunpost/witness.py). A probe prints $(1+X_{ij})/2$
for frame $j$. Every code has weight eight. Each pair differs at exactly
eight positions. This is also a compact fault-tolerant ID.

### The discrete reading

Two codewords cannot both lie within three hard bit errors of a reading,
since their distance would then be at most six. Four flips can give a
tie. This test assumes a reliable hard threshold. The two untrusted end
cells can spoil a naive midpoint threshold, so the reported binary
nearest neighbor is diagnostic. The final decision uses the analog test.

Sixteen is the shortest length for ten **balanced** binary words at
distance at least eight. Summing all 45 pair distances gives at least
360. Each binary coordinate splits ten words into groups of sizes $r$
and $10-r$, contributing $r(10-r)\le25$. Hence at least 15 positions
are necessary, and balance requires even length. This lower bound
counts only the ID probes, excluding the two brightness controls.

### One arbitrarily wrong reading

At most one of all eighteen measurements can be arbitrarily wrong.
Every remaining reading is within $\epsilon$ of its true value. The
algorithm enumerates the possible erasures. Put $A=[1,X]$ and write
the interior observations as $A\theta$ plus error, where
$\theta=(b+\frac12\sum w_j,w_1/2,\ldots,w_{10}/2)$.
Orthogonal sign characters give $A^\top A=16I$ and $P^\top A=0$.

If row $i$ is the bad interior probe, use

$$
M_i=5A^\top-A_{i,:}^\top P_{i,:}P^\top.
$$

Its column $i$ vanishes, since $P_{i,:}P_{i,:}^\top=5$, and
$M_iA=80I$. With an endpoint discarded use $5A^\top$ instead.
Every coefficient row has absolute sum 80. Thus under the correct
erasure, $M_i y/80$ has component error at most $\epsilon$.
Each recovered gain has error at most $2\epsilon$. Every one of the
1,024 binary histories is checked by multiplying $(1,2z-1)$ into the
inverse. The largest resulting absolute sum is 400, for a prediction
allowance of $5\epsilon$. These are bounds conditional on the correct
erasure. The union across surviving hypotheses can be wider.

Five parity sums, endpoint intervals and nonnegative response tests
reject impossible explanations. For a candidate frame $j$, the dimmest
possible white history has only bit $j$ on. The brightest dark history
has all bits except $j$ on. Require strict separation of the lower
white and upper dark across every retained explanation. If supplied,
the artwork must also be compatible with at least one **common**
erasure choice. The filters are necessary tests. They can abstain when
a more expensive constrained fit would resolve the case.

## Evidence

* All 6,970 codeword and flip-set combinations through three flips
  decoded correctly. The four-flip tie is included.
* The analog trial covered 720 noisy single-fault scenarios with zero
  wrong slot returns, and all ten equal-channel controls were refused.
* The five synthetic perspective images exercise the independent
  calibration and held-out tests. Both the Python and canvas readers
  reproduced the stated outcomes.
* The [finite Rattle comparisons](../tools/strip_study.py) cover balance,
  distance, parity, the inverse identity, absolute sums, all histories
  and rejection controls. The receipt contains 19,785 records.
  The [AnTT source](../theory/annual/Lib.antt) separately checks
  conditional counting, bounded-error and decoding implications.
  [Two-kernel result](../meridian/checks/counts.json)

These checks establish algorithmic behavior on the stated data and
models. No photograph of a physical prototype is included.
