# What Rattle verified

The [proof program](../proof/src/main.rt) is a small integer decision engine.
The algebraic and I/O contracts are in [specs](../proof/specs/Lib.antt).
It was compiled through the [Rattle](https://github.com/anthropics/rattle)
theorem and verdict stages for x86-64 Linux. The [first build](../studies/rattle-build.json)
and a [clean rebuild](../studies/rattle-rebuild.json) produced identical
executables. The digest of the included `verification/sunpost-check` is

```text
ca1d30377054e86ba14fa13fbd3c4a9e08189f0009a58aef005a8b30ecb44259
```

The optical equations, light levels, weather, choice of geometry, Python,
JavaScript, proof-input builder, linear programs and physical fabrication
are outside this result. There is a chain of independently checkable tests
between them. The film pair remains unbuilt.

## Protocol and contracts

Input consists of 16-byte records. Four unsigned 32-bit integers in little
endian order represent an operation, $a,b,c$. Each answer uses eight little
endian bytes. All arithmetic in the contracts concerns natural numbers.

| Operation | Answer 1 exactly when | Main uses |
|---|---|---|
| 0 | $a>b+c$ | Choose transparent, reject excess pair overlap, or detect a cheaper exchange |
| 1 | $a\le b\le a+c$ | Accept a quota, owner mass or direct response |
| Other | Never | Return 2 for an unknown operation |

A valid operation that fails its test returns 0. Ties in the open-tile rule
therefore choose opaque. A failed inequality is a valid reply. Process status
is separate. For a returning execution the verified log contract distinguishes
success (0), read failure with no output (2), a trailing fragment of one to
fifteen bytes with no output (3), and an incomplete output write (4). Status 0
implies alignment and the full specified output on the bytes read. The process
buffers the stream. The contract makes no finite-time promise about blocking
I/O, exhaustion of system resources or events outside the machine model.

## From a drawing to a verified comparison

1. Decode the two SVG positives, including the single reflection of the rear
   sheet. Convert the rear openings back to a binary raster. A repeated history
   with the same quota must print the same word at every position. This is a
   Python check on all copies of that history.
2. Apportion each training row to an integer total $Q$ by largest remainders.
   Build the two possible costs by summing integer slices of the response
   matrix. The encoder uses a different summation. Both implementations share
   the input quantizer. Each normal binary word asks Rattle for one decision
   per tile and compares the answers with printed bits.
3. For a fixed clear count, compute the largest excluded benefit and smallest
   included benefit in Python. Ask Rattle to check the count and whether a
   strictly better exchange exists. A common offset keeps both unsigned. Empty
   and full selections have a vacuous exchange check. This compresses a long
   word to two records. It trusts calculation of the extrema and quotas.
4. Test every pairwise overlap, the maximum-likelihood ownership construction
   and each distinct supplied history at each appointment. For a bit, success
   mass is $Q$ minus the absolute difference between actual and requested mass.
   The tolerated error is rounded down. These are training-row tests. They
   neither test each time inside a hold nor guarantee each individual build.
5. Compare every output byte. The [Python transport](../src/sunpost/decisions.py)
   records input, expected and received digests. `verified_records` counts
   agreements, including any negative decisions. Use `response_passes`,
   `partition_passes` and `pair_obstructions` to see which bounds were met.

| Film | Physical rear tiles | Comparator records | Training responses within budget |
|---|---:|---:|---:|
| [Sun and cloud](../editions/letter/rattle.json) | 1,474,560 | 14,675 | 13,188 / 13,188 |
| [Six stops](../editions/relay/rattle.json) | 1,024,000 | 548,145 | 10,080 / 10,080 |
| [Atlantic](../editions/atlantic/rattle.json) | 1,474,560 | 607,376 | 12,201 / 12,201 |
| [Brighter Atlantic](../editions/bright/rattle.json) | 1,474,560 | 607,376 | 12,201 / 12,201 |
| [Gallery](../editions/gallery/rattle.json) | 1,474,560 | 607,376 | 12,201 / 12,201 |
| [Postmarks](../editions/postmarks/rattle.json) | 1,474,560 | 182,201 | 4,671 / 4,671 |
| [Air and water](../editions/postcard/rattle.json) | 76,800 | 13,825 | 204 / 204 |
| [Seasons](../editions/calendar/rattle.json) | 491,520 | 18,561 | 108 / 108 |

For the exclusive Postmarks code each tile record tests the desired bit of
its assigned event against zero. The expected reply is the bit read from the
printed raster. Owner masses are checked using the supplied partition. In
addition, [the exact grid certificate](grid-proof.md) involves 14,688 comparator
records when replayed across three frequency cutoffs. Its path enumeration
and integer loss sums are outside the verified executable.

Each listed film uses $Q=2^{26}$. The largest measured row change on
quantizing any of these matrices is under 0.0000033 in total variation.
Grayscale inversion uses a different, heuristic objective. Its run has no
Rattle receipt. Straight threshold decisions also check [the cadence
witnesses](../studies/capacity-check.json) after a separate rational
approximation. The Python script constructs the witness sums.

### Paired code and alternate source models

A ninth binary run uses the [complementary code](duplex.md). Its
[receipt](../editions/duplex/rattle.json) records 1,717,718 questions over
3,893,760 physical rear tiles. These differ from the preceding table.
For each distinct history, direct copies ask whether the input bit is
greater than zero. Inverted copies ask whether the input is between zero
and zero inclusive. Each expected answer is recovered from a printed tile.
The additional records check 635 area counts, 42 worst-word direct hits
and one sky contrast inequality, after conservative rounding by Python.
The printed direct bound uses units of $2^{-30}$. The separate paired
[replay routine](../src/sunpost/duplex.py) generates these questions.

The nine binary designs together used **4,317,253** comparison records.
This count excludes separate proof experiments, malformed-record tests
and the edited Studio kit. The [new solar-profile proof](solar-shape.md)
adds 10,800 comparisons across two new matrices. The two [weather
bounds](duplex.md) each use twelve comparisons on rounded integer witnesses.
They are outside the design total. The Rattle program certifies the
integer operations on the submitted bytes. Python remains responsible for
extracting masses, calculating signed groups, sizing all integer fields and
converting units.

The [synchronized rear print](../synchronized/plate/rattle.json) has
1,717,718 additional decisions. Its [edited kit](../synchronized/checks/studio.json)
has 2,880,868. The [time envelopes](fades.md) and [revised print](synchrony.md)
use the existing interval contract to compare monotonicity, endpoints
and four bit-pair cases represented by three independent inequalities.
The original shared timing study has 39,135 records in its refined fit.
The revised translation-square fit uses 15,386. Another 6,656 check the
same curve with a [geographic allowance](latitude.md). None of these
figures is part of the nine-design total above. The endpoint bounds and
model parameters enter from numerical calculations outside the program.

## Mathematical layer

Separate [AnTT theorems](../theory/src/Lib.antt) use arbitrary finite lists
of natural-number masses. `overlap` and `impossible` prove the two-frame
obstruction. `arbitrary` proves the decoder construction for any requested
bits. `pointwise-optimal` proves the per-tile decision cannot be improved
under the separable binary loss. `quota-optimal` proves optimality against
any equal-count alternative **assuming** a common adjustment ranks all selected
and unselected tiles. A cut between the two extrema supplies such an adjustment.
These statements and Rattle's byte contract were checked separately. There is
no mechanized proof of the composition via the Python bridge.

The [checker record](../studies/theory.json) identifies the exact source and
binaries. AnTT checked 36 local declarations with no holes. The new and proved
standalone kernels checked 37 modules including dependencies, 3,745 items in
all. The native natural-number extension was enabled. This extension and the
checker are trusted.

The [paired theorem library](../theory/paired/Lib.antt) separately proves
a lower bound and its attainment for sums of complementary groups,
the exact complementary sum, bounds on both binary errors and constant
area under equal group sizes. Its [second receipt](../studies/theory-paired.json)
covers thirteen local declarations with no holes. Both standalone kernels
checked 37 modules with 3,663 items. This statement is about group masses.
Construction of the groups from the actual numerical fields is external.
Use the same checker command with `--paired` and a fresh work directory.

## Replay

Use a trusted build, or review this source and rebuild. On x86-64 Linux,
verify the executable digest, set its executable bit if the archive discarded
it, then run from the project root.

```sh
sha256sum verification/sunpost-check
chmod +x verification/sunpost-check
python tools/check_rattle.py verification/sunpost-check
sunpost verify editions/letter --rattle verification/sunpost-check
sunpost verify editions/relay --rattle verification/sunpost-check
python tools/check_capacity.py editions/atlantic studies/joint.json \
  --rattle verification/sunpost-check --out checked-cadence.json
```

The [differential test](../studies/rattle-tests.json) checked 2,916 boundary
and small questions, 10,000 seeded random questions, empty input and every
nonzero fragment length. The normal `sunpost verify` command without the
flag reconstructs the questions and model. It does **not** execute Rattle.
Other hosts can supply `--runner PATH`, a trusted launcher taking the Linux
executable as its first argument. Python never downloads a checker.

## Rebuild

The [pinned inputs](../verification/toolchain.lock.json) specify an upstream
checkout, a community compiler and a checked-library archive. These are
external trusted inputs. Review provenance before obtaining them. Use the
root containing both `rattle/` and `x86-model/`. The script checks the
compiler and archive digests, imported logic layout and x86 model sources,
restores 3,176 upstream objects, generates interfaces for seven libraries
and runs the local theorem and verdict stages in a fresh work directory.
It does not reprove the cached upstream logic. The compiler's `--untracked`
theorem option leaves out dependency tracking. Proof checking remains on.

```sh
python verification/rebuild.py --source "$UPSTREAM" --rattle "$RATTLE" \
  --archive "$CHECKED_TAR_GZ" --work ./proof-build
python tools/check_theory.py --antt "$ANTT" --lib "$ANTT_LIB" \
  --core "$ANTT_CORE" --work ./theory-build --report theory-run.json
```

Both verdict builds here used a Linux runner on a Mac and reported insufficient
address space for the library's O3 tables. Each emitted the same verified,
less optimized binary. A machine with more room may optimize differently.
The rebuild script reports a byte mismatch for investigation even after a
successful verdict. The proof digest in a receipt is traceability evidence.
Digest agreement alone cannot establish a toolchain's soundness.

Rattle describes itself as a research system. Review its [security
considerations](https://github.com/anthropics/rattle#security-considerations).
The optional executable has separate licensing in [verification](../verification/NOTICE)
and the proof directory carries its own [notice](../proof/NOTICE).


## Calendar displays

The [annual clock and calibrated witness proofs](../theory/annual/Lib.antt)
cover the stated conditional counting and propagation of measurement error.
The [reference runs](verification-02.md) describe the numerical input,
negative controls and direct replay of Route and Meridian integer checks.
