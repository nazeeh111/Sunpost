# Which plate should I try?

**Start with the postcard for fabrication, the lighthouse for editing and
the six-stop plate to show the geographic effect.** The prints described
here are virtual prototypes. The calculations use clear air gaps, calibrated
opaque ink and a shaded contact screen. A real build is the next experiment.

The [synchronized version](synchrony.md) uses the same front hardware as
The lighthouse. Its different rear film improves tracking between frames
under small translations. Its measurements, including a separate
[wave calculation](../synchronized/checks/coherent.json), are reported
outside the ten-design survey and its pixel total. Use the
[geographic simulator](../Tour.html) for this version.

## The ten designs

Each link opens a local simulator for one film pair. All copies in one row
are identical. Across rows, a different geometry, rear print or both may
be required. Screen sizes below are image pixels. Counts are scheduled
exposures. The two extra weather images are separate.

| Plate | Pixels | Exposures | Minimum ratio | Worst class error | Primary question |
|---|---:|---:|---:|---:|---|
| [The lighthouse](../editions/duplex/viewer.html) | 48 × 30 | 21 | 8.96 | 2.91% | Can arbitrary original art share the plate with an independently chosen overcast still? |
| [Six stops](../editions/relay/viewer.html) | 32 × 20 | 30 | 5.11 | 1.01% | Can six places share a level card? |
| [Postmarks](../editions/postmarks/viewer.html) | 48 × 30 | 27 | 6.95 | 2.03% | Can the independent-frame bound be reached? |
| [Sun and cloud](../editions/letter/viewer.html) | 48 × 30 | 21 | 5.29 | 2.49% | Can this specific movie carry a paper plane on cloudy days? |
| [Clear Atlantic](../editions/atlantic/viewer.html) | 48 × 30 | 21 | 6.79 | 2.09% | What happens on the same film geometry without a cloudy-day message? |
| [Brighter Atlantic](../editions/bright/viewer.html) | 48 × 30 | 21 | 7.98 | 2.09% | What if the tilt, roll, opening and gap change together? |
| [Gallery](../editions/gallery/viewer.html) | 48 × 30 | 21 | 7.01 | 2.83% | Can we spread the dot inside a pixel? |
| [Air and water](../editions/postcard/viewer.html) | 16 × 12 | 6 | 14.21 | 0.39% | Can a coarser print work in the starting two cities? |
| [Seasons](../editions/calendar/viewer.html) | 24 × 20 | 6 | 24.04 | 0.99% | Can Lisbon see snow in December and flowers in June? |
| [Waxing crescent](../editions/tonal/viewer.html) | 12 × 8 | 3 | 12.59 | 1.42% | What does a binary mask do with grayscale inputs? |

These are nominal **class means** of the actual artwork at scheduled
centers. For the grayscale study the error column is the largest frame mean
absolute error. Direct signal is measured relative to a fully transmitting
rear pattern, without ambient. The ratio compares mean screen luminance
of bright and dark target classes, including ambient. The rows assume
different print and lighting conditions. In particular, The lighthouse
uses a much darker hood than the clear Atlantic trial. The Gallery numbers
above exclude its optional reflective cells.

The [six-stop schedule](../editions/relay/schedule.csv) follows local solar
noon at each site. Each copy stays level with the same north mark.
The [Atlantic schedule](../editions/letter/schedule.csv) instead uses the
same seven UTC instants at its three sites. Watch [the Atlantic film](media/Sunpost.gif)
and [the six-stop film](media/Six-stops.gif) to compare these two ways of
writing a story.

## Independent evidence

1. [The reference audit](original.md) starts with the historical film
   geometry. The nominal 16 frames can be recovered without using the
   original's aperture-to-frame lookup. The exact artwork stays in the
   source HTML. The [date sweep](../studies/season.json) holds ten dates
   out of the new seven-date fit.
2. [The solar test](../studies/solar.json) covers 8,165 daylight samples.
   The [additional test](solar-shape.md) propagates SPA directions and
   disk radii through every new edition and varies solar radiance across
   the disk. [The capacity proof](grid-proof.md) was checked on five
   numerical matrices in total, including the two additional solar inputs.
3. [A coherent wave solver](../tools/wave_reference.py) uses the periodic
   pupil field, full propagation phase, spherical-cap rays and intensity
   integration. It does not use the compiler's analytic intensity transfer.
   The same masks and shared wavelength choices are deliberate controls.
4. [The file audit](../tools/check_artifacts.py) recovers 12,883,456 rear
   tiles across ten designs from the print files. It replays the Rattle
   decisions on the binary designs, checks dimensions, orientation, assembly
   geometry, the PDF rectangle cover and watertight spacers, and compares
   every embedded print-kit file with its on-disk source.
   [Machine-readable audit](../studies/artifact-checks.json)
5. [The viewer engine check](../tools/engine_check.cjs) runs the delivered
   JavaScript numerically under Node. At matching optical cutoff the largest
   difference in the ordinary screen readings was below $2\times10^{-12}$
   cd/m². The optional zoom uses lower-precision data and is checked
   separately. A browser rendering and end-to-end visual interaction test
   could not run in the development environment. The optional
   [browser test](../tools/check_viewer.cjs) is supplied for a compatible
   environment. No browser screenshot serves as numerical evidence.
6. [Studio tests](../studies/studio-check.json) compile the original 22
   images and a deterministic 7,455-bit edit. The unedited SVGs match both
   reference files byte for byte. Reimporting the edited job in Python
   recovers the edited SVG and the 917,628 changed tiles. The independent
   readout comparison covers 21 scheduled centers, 18 midpoints and the
   finite overcast picture, with errors below $10^{-12}$ cd/m² for both
   movies. The [event tests](../studies/editor-controls.json) simulate
   pointers, keyboard, draft, import, timeline and ZIP interactions using
   mocked elements. Real file dialogs, browser layout, fonts and device
   rendering remain untested.

## How much do the wave calculations differ?

The survey evaluates every event at ten samples per printable tile edge,
36 directions per wavelength and three wavelengths. It chooses **one**
event per design, the largest initial absolute change in response on its
actual rear patterns. At that address it first increases the ray count
to 64, then doubles spatial resolution, then increases to 100 rays per
wavelength. The refined column applies only to those selected cases.
Values are fractions of the incident aperture signal.

| Design | First pass, maximum | Selected event | Refined at that event |
|---|---:|---:|---:|
| [Lighthouse](../studies/coherent/duplex.json) | 0.01005 | 21 | 0.00501 |
| [Six stops](../studies/coherent/relay.json) | 0.00941 | 30 | 0.00553 |
| [Postmarks](../studies/coherent/postmarks.json) | 0.01149 | 1 | 0.00598 |
| [Sun and cloud](../studies/coherent/letter.json) | 0.01051 | 20 | 0.00582 |
| [Clear Atlantic](../studies/coherent/atlantic.json) | 0.01119 | 21 | 0.00610 |
| [Brighter Atlantic](../studies/coherent/bright.json) | 0.01007 | 20 | 0.00538 |
| [Gallery](../studies/coherent/gallery.json) | 0.01061 | 15 | 0.00606 |
| [Postcard](../studies/coherent/postcard.json) | 0.00403 | 5 | 0.00306 |
| [Seasons](../studies/coherent/calendar.json) | 0.00481 | 3 | 0.00260 |
| [Grayscale](../studies/coherent/tonal.json) | 0.01086 | 3 | 0.00662 |

The first pass made **zero threshold errors on 213,312 binary pixel
readings** at 174 appointments. The threshold is one half of the normalized
direct signal. Three more appointments used gray targets.
All ten outputs met their own nominal image criteria. The initial Fourier
series captured at least 98.45% of the analytic aperture energy before
normalization. In the ten selected high-resolution cases it captured at
least 99.24%. Finite series truncation accounts for part of the change.
The largest change in total variation at the last angular refinement was
under 0.00028. Absolute agreement here cannot bound the gap between a
manufactured display and either ideal solver.

## Motion matters

Compare the light at every sampled intermediate time to the two adjacent
targets. Stable white pixels ought to remain lit. Stable black pixels ought
to stay dark. The [time audit](../tools/motion_audit.py) splits each
interval into 32 pieces, including both endpoints of each interval.
On the level card a 90-second half-window could lose about 59.5% of
persistent white light at the worst transition. A 225-second half-window
reduced this sampled mean loss to 1.74%. The [final sweep](../studies/motion/relay.json)
and [390 one-minute observations](../studies/relay-playback.json) use the
selected film. In the latter test each closest target belonged to the
intended city and visited its frames in order.

The [paired plate](duplex.md) makes a stronger claim over **all** binary
histories. The separate [weather experiment](weather.md) gives
contrast intervals for a mixture of directional and diffuse illumination. Those tests are distinct from
both a hold-time average and a statement about continuous misalignment.

## Whole-assembly trials

Each sample draws a physical build once and holds its errors fixed throughout
the sequence. Opening width, gap, two pointing components, common roll and two
translations use independent normal draws clipped to three standard
deviations. Rear edge offset, differential scale and layer twist use uniform
draws over the specified symmetric intervals. The default widths are 12 µm,
60 µm, 0.10° per axis, 0.055° and 35 µm per axis. The uniform half-ranges are
8 µm, 120 parts per million and 0.015°. The postcard has coarser settings
in [its plan](../editions/postcard/plan.json).

The draw seed is 71603. The same seed allows paired comparisons when trial
counts and geometry permit. Independent counts across different designs
should not be added into a production yield. The evaluation recomputes
the shifted wave response using threefold Fourier sampling, a 3 × 3 grid of
position-dependent shifts, bilinear interpolation and tile area changes from
edge growth or erosion. The nominal overcast field is scaled with pupil area
for the weather examples. It does not fully resolve sky occlusion or
subtile intensity gradients in a distorted assembly.

| Film | Nominal pass criterion | Class targets met | All binary pixels correct |
|---|---|---:|---:|
| [Lighthouse](../studies/assembly/duplex.json) | 10%, 4× | 209 / 256 | 256 / 256 |
| [Six stops](../studies/assembly/relay.json) | 10%, 4× | 255 / 256 | 256 / 256 |
| [Postmarks](../studies/assembly/postmarks.json) | 10%, 4× | 249 / 256 | 256 / 256 |
| [Sun and cloud](../studies/assembly/letter.json) | 10%, 4× | 477 / 512 | 511 / 512 |
| [Clear Atlantic](../studies/assembly/atlantic.json) | 10%, 4× | 490 / 512 | 512 / 512 |
| [Brighter Atlantic](../studies/assembly/bright.json) | 10%, 4× | 500 / 512 | 512 / 512 |
| [Gallery](../studies/assembly/gallery.json) | 10%, 4× | 485 / 512 | 512 / 512 |
| [Postcard](../studies/assembly/postcard.json) | 12%, 3× | 255 / 256 | 256 / 256 |
| [Seasons](../studies/assembly/calendar.json) | 12%, 3× | 256 / 256 | 256 / 256 |

A pass requires the class means to meet the specified direct error and
contrast limits at every center. The last column applies only the threshold
to individual direct pixel values. One Sun and cloud build, trial 313, missed
one bit. An image can pass a threshold while being difficult to see.
The reported Wilson intervals quantify sampling variability under the assumed
distribution. They exclude errors in the model itself. The independent
[registration study](alignment.md) distinguishes a displacement that works
for every word from one that fails for a particular word.

## What to measure first

Use the [postcard calibration kit](../calibration/PROTOCOL.md) on a future
physical trial. It supplies two control rear films, a table for 1,152 pixel
measurements and a fixed protocol. Start with the two-mask geometry and the
contact diffuser. Compare a matched black and clear reference.

For each code, black and clear reading subtract the shaded measurement
from the sunlit measurement. Let those three differences be $M,B,C$.
Set $R=(M-B)/(C-B)$. This removes the screen background and subtracts
leakage through black regions. A finite-opacity pupil mask still admits
a weak background modulated by rear clear fraction $A$. If $b$ is black
transmission, $d$ the difference between clear and black transmission and
$F$ the front opening fraction, the remaining correction is

$$
T=R+\frac{b}{Fd}(R-A).
$$

Use linear, registered measurements at matching gain. Reject clipping,
unmatched exposures and poorly separated controls. The [synthetic replay](../studies/calibration-control.json)
recovers the prescribed direct signal to below $3\times10^{-16}$ in a
noiseless control. Cycling the frames introduces 342 wrong pixels.
Those data prove only that the reducer and synthetic model agree.
Use the [photon count analysis](noise.md) to explore how few counts could
undermine thresholding even for perfectly made optics.

## Reproduce the main checks

See [setup](usage.md), [the reference audit](original.md) and
[the integer verifier](proof.md) for external inputs. Run these in a clean
directory within a source checkout with the test dependencies installed.
Use new destinations. Building the full series of optical comparisons can
take hours.

```sh
python -m pytest -q
python tools/editions.py rebuilt --viewer combined.html
python tools/check_artifacts.py --root rebuilt --viewer combined.html --out checked.json
python tools/holdouts.py editions --out draws
python tools/motion_audit.py editions --out motion-check
python tools/wave_survey.py editions --cache fields --out propagated
python tools/receiver.py editions --out receiver-check.json
python tools/tolerance_check.py editions --out tolerance-check.json
python tools/check_studio.py editions/duplex Studio.html --work studio-test --out studio-check.json
node tools/editor_controls.cjs Studio.html studio-test/original.zip
python tools/bench_control.py editions/postcard --work synthetic --out control.json
python tools/paper.py --out guide.pdf
```

The optional filter has its own build command in [the accessory guide](screen.md).
The integrated file audit includes it when the filter directory is present.
To reproduce proof receipts, supply the pinned checker via `--rattle` at
build time and during the audit. Node is needed for the offline page tests.
Only run the script checks on locally generated, trusted files. Keep Python
assertions enabled during research checks.
