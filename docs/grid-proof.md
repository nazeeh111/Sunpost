# Exactly 27 independent frames on a 219-address grid

## The claim

Keep the geometry of [the Atlantic plate](../editions/atlantic/plan.json),
including its registration offset. Take one candidate per UTC minute from
12:25 through 13:37 on 21 June 2027, inclusive, at Reykjavík, Lisbon and
Dakar. Use the three-wavelength direct model with solar disk, the specified
tangent-plane assembly spread and **no hold window**. Each pixel has a
32 × 32 binary tile word. For every candidate normalize its 1,024 optical
weights to sum to one.

The largest subset on which **all** binary histories can be prescribed
within **10% absolute direct-channel error at every chosen instant** has
size **27**. The result holds separately for each of the three computed
matrices, with Fourier cutoffs 3, 4 and 6 times the grid along each axis.
The sums and inequalities below refer to those matrices. They do not certify
the accuracy of the physical optics. These are separate tests of the *same*
problem at three numerical resolutions.

An arbitrary movie can be much longer when neighboring frames are correlated.
This theorem limits independence on these sites and minutes. It does not
limit the number of samples of a fade, count distinct geographic locations,
or rule out stronger codes using another plate. In particular the six-city
example uses a different geometry. Counts exclude ambient, diffuser losses
and threshold uncertainty. No assertion concerns every physical build.

## The lower bound is a mask generator

Take every ninth minute at all three sites. For each rear tile choose an
owner from these 27 events. Let $h_{it}$ be the normalized power in tile
$t$ at event $i$, and let $b_i$ be any requested bit for this pixel.
Open tile $t$ if the bit of its owner is 1. The response at $i$ can err
by at most $1-\sum_{t:\operatorname{owner}(t)=i}h_{it}$. This finite
inequality is formalized in [the arbitrary theorem](../theory/src/Lib.antt).

[The ownership file](../examples/owners.json) has 1,024 zero-based owner
indices, row-major from screen top left. A linear program suggested balancing
weights. Discrete moves improved the lowest hit. The verifier only needs the
labels. At all three cutoffs even the **downward-rounded** minimum hit exceeds
0.90141. This is enough for all $2^{27}$ binary words per pixel. On the
48 × 30 grid that makes 38,880 independently specifiable source bits, with a
fixed physical pattern of 1,474,560 rear tiles. The same ownership map is
reused in every pixel. Once printed, the bits cannot be updated.

The [clock edition](../editions/postmarks/schedule.csv) implements the
construction. The front film, mount and spacer match the clear-sun Atlantic
edition. The rear film changes. All copies of the clock use the same film pair.
Only the nine local readings per city are calibrated. Between instants a
number can blend with its neighbor.

## The upper bound needs only one hard word per subset

If 28 positions were independent, at least one of the three sites could
independently show ten positions. Restricting an independent set to any
subset preserves independence. So fix a site, take any ten times in increasing
order, and demand **0, 1, 0, 1, 0, 1, 0, 1, 0, 1** at one pixel. We will rule
out this word for every ten-set at every site. The argument permits any
binary film, including encoders with overlapping addresses.

### Round against the claim

For the upper bound, use integer unit $Q=2^{32}$. Round each normalized
probability **down** to $X_{it}=\lfloor Q h_{it}\rfloor$. Round the budget
**up** to $C=\lceil Q/10\rceil=429496730$. Each stored binary64 row is treated
as an exact list of dyadic rationals and divided by its exact sum before
rounding. The integer rows may sum to less than $Q$. Compute error directly
by adding the masses of mismatching tiles. A feasible film on the original
matrix would stay feasible on this relaxed instance. Ruling out the latter
is sufficient. For the lower bound use a different check, comparing the
downward-rounded mass of owned tiles with $9Q/10$.

### Discard neighbors that are too close

A conflict between events $i$ and $j$ demanding opposite bits costs at
least $\sum_t\min(X_{it},X_{jt})$ in total error. Every pair less than
seven minutes apart on the same track exceeds $2C$. This test concerns
consecutive elements of a candidate sequence. They have opposite bits.
There are 417 such pair comparisons per site.

For ordered times $0\le t_0<\cdots<t_9\le72$, remove a staircase of
six minutes per index. The transformed integers $t_k-6k$ are strictly
increasing between 0 and 18 precisely when the original gaps are at least
seven. This reduces $\binom{73}{10}=621,324,937,376$ subsets per site to
$\binom{19}{10}=92,378$ each. The verifier enumerates all 92,378.

### Carry a lower bound on error along the path

In every row divide its tiles into disjoint left and right sets. Assign each
tile to the side with the larger weight among potential neighbors on that
side. The sets can actually be chosen arbitrarily. The stored split only
affects the strength of the necessary test. Let $L_i,R_i$ denote the two
nonnegative error sums. A feasible word would satisfy $L_i+R_i\le C$.

For a consecutive chosen pair and positive integers $a,b$, define

$$
F_{ij}(a,b)=\sum_t\min\{a X_{it}\mathbf1_{t\in\mathrm{right}(i)},
                        b X_{jt}\mathbf1_{t\in\mathrm{left}(j)}\}.
$$

Each tile must disagree with one of the two targets. Thus
$aR_i+bL_j\ge F_{ij}$. If $L_i\ge d_i$ is already forced, $R_i\le C-d_i$.
Carry forward the bound

$$
d_j=\max\left(0,\max_{a,b}
\left\lfloor\frac{F_{ij}(a,b)-a(C-d_i)}{b}\right\rfloor\right).
$$

Start with $d_0=0$. Use 19 rational slopes, each term from 1 through 8.
Rounding down weakens the test. Discard a sequence once any $d_j>C$.
For the general [chain bound](../src/sunpost/chains.py), the recurrence is
monotone in $d_i$, so among paths of the same length ending at $i$ the
smallest forced value suffices for a safe upper bound. The exhaustive verifier
instead carries a separate number on every surviving path.

### Close the remaining cases with weighted inequalities

Assign a nonnegative integer weight $w_i$ to each of the ten demands. For an
opaque tile the weighted error is the sum of $w_iX_{it}$ over desired ones.
For a clear tile sum over desired zeros. Add the cheaper of those two costs
over all tiles. If the sum exceeds $C\sum_i w_i$, even the best independent
tile choices fail. This test also permits fractional transmission. The
weights can be proposed by a linear program and checked by integer arithmetic.

Sometimes fractional tiles escape this test. Choose one tile and consider
the cases opaque and clear separately. In each branch charge the specified
cost at every fixed tile, using the cheaper cost elsewhere. Each branch
may use different weights. A tree rules out every binary film if both choices
are covered at every split and all leaves exceed budget. The deepest supplied
tree fixes only two tiles per branch.

| Site | After spacing | After error recurrence | Require branching | Leaf inequalities |
|---|---:|---:|---:|---:|
| Reykjavík | 92,378 | 212 | 7 | 221 |
| Lisbon | 92,378 | 0 | 0 | 0 |
| Dakar | 92,378 | 132 | 1 | 133 |

The weakest decisive leaf has a weighted error fraction just above 0.100054.
A model change of that order could matter. The narrowness makes this a useful
test case for an optical compiler. It would be a poor manufacturing tolerance.

## Reproduction and trust

[The search](../tools/frontier.py) generates [the finite certificate](../studies/frontier.json).
[A separate verifier](../tools/check_frontier.py) builds fresh rows from UTC
instants, reconstructs the spacing enumeration independently, propagates
the edge inequalities, checks every binary branch and confirms all 27 owner
masses. It never calls a linear or mixed-integer solver. Every case must be
covered. Throwing away an unfavorable record invalidates the check.

The [replay](../studies/frontier-check.json) counts 4,896 strict inequalities
over all three resolutions. Each is a 64-bit comparison, split into high-word
greater, high-word equal and low-word greater. [Rattle](proof.md) executed
14,688 comparison records. Python evaluates the logical combination and
constructs the sums, path set and branch trees. The comparison program does
not establish the optical model, completeness of enumeration or the Python
implementation. The proof above explains why these checks suffice. The
bitwise source match is expected only at the original 3× cutoff. The checker
records each regenerated matrix digest, the executable digest when used and
the specific clock films. It compares the owner list in the design and in
the compiler input with the checked labels. It also compares all 27 dated
site entries in the plan and printed schedule with the selected UTC grid.

From an installed checkout, on x86-64 Linux with the trusted checker, run

```sh
python tools/check_frontier.py editions/atlantic studies/frontier.json \
  studies/joint.json --require-source-match --rattle verification/sunpost-check --out grid-check.json
sunpost compile examples/postmarks.json --plate editions/atlantic \
  --independent --owners examples/owners.json -o clocks
```

To inspect arithmetic on a different numerical platform, omit
`--require-source-match` and examine any matrix hash changes.
Other systems may omit the `--rattle` argument to inspect the certificate
with Python. Supply `--runner` for a compatible Linux launcher. To repeat the
optimization itself, use `python tools/frontier.py editions/atlantic --out fresh.json`.
Different verified cuts are possible. The original proof inputs remain in
the project. Run Python with assertions enabled.
