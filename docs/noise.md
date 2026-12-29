# A passive display also has a photon budget

A tile can be mathematically independent and still be too dim to read. Here
we put a deliberately simple **counter** behind each screen pixel. This lets
us state a conditional information limit. It cannot predict perception,
camera performance, exposure time or solar weather by itself.

## What is being counted

Let $L$ be the model's average luminance in cd/m². For one exposure assume
the collected count has distribution $Y\sim\operatorname{Poisson}(gL+d)$.
The conversion $g$ is the mean number of collected photoelectrons per
cd/m² per pixel exposure. It lumps together collection area, solid angle,
spectrum, efficiency and integration time. The dark count $d$ is an
independent nonnegative pedestal. The model ignores clipping, read noise,
stray light beyond the specified terms, temporal blur, correlations in
illumination and spectral differences between inks.

The [discrete-time Poisson channel](https://arxiv.org/abs/0810.3564) is a
standard idealization for optical counts. The following is a short bound
for this display under fixed endpoints. It needs no choice of distribution
on allowed intensities.

## A limit for any encoding of the rear film

Fix the entrance plate and one reading. Suppose its achievable mean lies
between $a$ and $b$, including detector background. The most opaque and
most transparent possible rear films give such endpoints because the
optical weights are nonnegative. Treat the entire printed message as $X$.
For any reference count distribution $Q$, expansion of log ratios gives

$$
I(X;Y) + D(P_Y\Vert Q)
 = \mathbb{E}_X D(P_{Y|X}\Vert Q).
$$

The notation $D$ means relative entropy in natural logarithms here.
Drop the nonnegative second term on the left. Choose $Q$ Poisson with
mean $q>0$. For fixed $\lambda$ its divergence from the readout law,
in the indicated order, is

$$
D(P_\lambda\Vert P_q)=\lambda\log(\lambda/q)+q-\lambda .
$$

This is convex in $\lambda$, so a maximum over $[a,b]$ occurs at an
endpoint. Choose $q$ to equalize the two endpoint divergences,

$$
q=\exp\left(\frac{b\log b-a\log a}{b-a}-1\right).
$$

Use $0\log 0=0$. If $a=b$, no information can be extracted. At $a=0$
the bound reduces to $b/(e\log 2)$ bits, with $e$ Euler's number.
Divide a divergence by $\log 2$ to get bits. A second upper bound follows
by comparing $P_Y$ to the geometric law of mean $b$ on the nonnegative
integers. Its cross entropy increases with the actual mean and thus the
entropy in bits is at most $[(1+b)\log(1+b)-b\log b]/\log 2$. Take the
smaller bound. For nearly equal positive means the implementation can
instead use $D(P_\lambda\Vert P_q)\le(\lambda-q)^2/q$ with the midpoint
$q$ to avoid numerical cancellation.

For a fixed collection of exposures and detector pixels with **conditionally
independent counts given the film**, the bounds add. For $B$ independent,
equiprobable bits recovered with each bit error at most $p<1/2$,

$$
B[1-h_2(p)]\le I(X;Y_1,\ldots,Y_m)\le\sum_i C_i .
$$

Here $h_2$ is binary entropy. Given all counts and the decoded bit, the error
indicator determines that bit. Each bit's remaining uncertainty is at most
$h_2(p)$. On the other side conditional independence splits the conditional
entropy while joint output entropy can only decrease from the sum.
$C_i$ is the count bound above. Also enforce the [physical storage
bound](capacity.md) from the binary rear pattern. These upper bounds can
be loose. They cannot certify that a decoder exists.

## What an ideal threshold reader would need

Use the [paired design's extrema](duplex.md), not the average image.
Let $L_0$ be the highest allowable black luminance and $L_1$ the lowest
white. A reader calls a pixel white when $Y\ge k$. With equal priors the
likelihood ratio for these endpoints increases with the count. Its crossing
is at $(\lambda_1-\lambda_0)/\log(\lambda_1/\lambda_0)$ when $\lambda_0>0$.
Round up to an integer threshold. The worst endpoint errors are the two
Poisson tails. This is an endpoint discrimination test. The two hardest
luminances can occur at different locations.

For a separate design target require **both** tails to be at most $p$.
Write $P(k,x)$ and $Q(k,x)$ for the lower and upper regularized incomplete
gamma functions. The false-white tail is $P(k,gL_0+d)$. The false-black
tail is $Q(k,gL_1+d)$. Thus the admissible gain interval at threshold $k$
is described by

$$
gL_0+d\le P^{-1}(k,p),\qquad
gL_1+d\ge Q^{-1}(k,p).
$$

The inverse is in the second argument. The lower endpoint of the gain
interval increases with $k$, so the first positive integer threshold with
a feasible nonnegative gain attains the smallest gain for this criterion.
The [counter solver](../src/sunpost/noise.py) checks both tails at the
computed endpoint. Each exposure may select its own threshold and gain.

### Example with zero dark count

Take one exposure per scheduled event and one overcast exposure, reading
all 1,440 image pixels each time. The total is 31,680 binary decisions.
Allocate an error budget of $0.05/31680$ to each. The union bound then
keeps the probability of one or more wrong decisions at most 5% under
the stated model. The allocation is sufficient, and other allocations are
possible. No independence assumption is needed for this union bound.

| Reading | Black / white cd/m² | Limiting gain | Threshold | Mean black / white electrons at that gain |
|---|---:|---:|---:|---:|
| Most demanding sunlight event | 7.22 / 41.27 | 1.55 | 31 | 11.22 / 64.14 |
| Diffuse image | 3.75 / 7.43 | 34.84 | 188 | 130.62 / 258.94 |

Values are rounded for reading. Use the unrounded [per-exposure values](../studies/photons.json)
for calculations. At equal conversion gain of one, the largest endpoint
average error in sun is about 0.00774%. Under cloud it is about 21.3%.
The common image needs about **22.4 times** the collection gain of the
most demanding sun exposure for this particular reliability target. A long
exposure also risks temporal blur in a moving sequence. No physical count
to seconds calibration has been performed.

```sh
sunpost photons editions/duplex --gain 1 --dark 0 --failure .05 --out counts.json
python tools/photon_budget.py editions/duplex --out count-sweep.json
```

[The gain sweep](../studies/photon-budget.json) separates the information
upper bound, the effect of few counts and errors of the specific threshold
reader. At gain 0.01 the upper bound allows at most **6,577** independent
bits at the per-bit target $0.05/31680$. Even a joint decoder cannot
recover all 31,680 independent inputs that reliably in those exposures.
At gain 0.05 the bound rises above 32,886 bits and ceases to exclude the
full message. That does not imply successful reading. A physical exposure
estimate needs an actual detector calibration.
