# Meridian | A clock that repeats through the year

An installer in Cape Town and an installer in Amman can use the same
two films. Both keep the plate horizontal and put its marked edge toward
true north. Both read the screen from underneath. In the model they see
different five-frame movies at the same solar hours in every season.
A copy in Blacksburg plays the Amman track. To give those two northern
cities different images, use [a dated program](planning.md).

## Which file should I open?

| Task | Starting point |
|---|---|
| Change the date or coordinates, switch between wall and solar time, draw a film or try a strip reading | [Fieldbook](../Fieldbook.html) → Annual clock |
| Print two positives on A4 | [Standard clock PDF](../meridian/plate/film-pair.pdf) · [Registration instructions](../meridian/plate/BUILD.md) |
| Add a row that can diagnose a reading | [Observatory PDF](../meridian/observatory/film-pair.pdf) · [Reference strip](witness.md) |
| Check a position or mark a board | [Amman](../meridian/paper/Amman/field.pdf) · [Cape Town](../meridian/paper/CapeTown/field.pdf) · [Blacksburg](../meridian/paper/Blacksburg/field.pdf) |
| Change commercial stock, timing or tolerance | [Example job](../examples/meridian.json) · [Parameter definitions](../src/sunpost/meridian.py) |
| Understand the operating claim | [Construction, upper bound and diffraction derivation](meridian-theory.md) |

The standard device has 18 columns and 10 rows. The instrumented
version has an eleventh row. Its larger print **exceeds A4** at actual
size. Both take nominal 10 mm stock. The openings themselves are
0.680 × 0.620 mm. A sheet that looks dark on a desk may leak too much
light for the screen. Check the clear transmission and density, the
thickness, the index and the actual position of both films. The optical
planes must remain registered across the whole rectangle. A casual
stack of transparencies separated by air changes the projection.

### The calendar contract

At absolute latitudes **31.5° to 37.5°**, the five solar readings are
10:00, 11:00, 12:00, 13:00 and 14:00 with five minutes allowed on
either side. These are 50 addressed minutes in a day. A longer usable
interval can occur. No promise applies between those intervals. The
north and south programs are independent. There is no physical detector
for a country, a city name or a date. A different plate is required to
change the artwork.

The Sun’s hour angle provides the time coordinate. Civil clocks also
encode longitude, time-zone policy and summer time. The equation of time
moves the calendar labels during the year. See the
[US Naval Observatory](https://aa.usno.navy.mil/faq/eqtime).
For June 21, 2027 the transit in Amman is about 12:38 local. In Blacksburg
it is about 13:23. The installer should check the actual schedule for
the selected date.

### Recompile, verify and simulate

```sh
sunpost annual compile examples/observatory.json -o build/clock
sunpost annual check build/clock --job examples/observatory.json
sunpost annual app build/clock -o MyFieldbook.html
sunpost annual simulate build/clock --site 31.95 35.93 --zone Asia/Amman \
  --at 2027-06-21T12:38:00+03:00 -o build/reading
sunpost annual read build/clock --image build/reading/linear.png \
  --linear --epsilon 0.00001
sunpost annual collision 31.95 37.23
```

In a custom job use `north` and `south` lists of relative image names,
or one animated image per track. Every decoded frame takes one entry
in `config.minutes`, in minutes relative to apparent noon. Give all
dimensions in the indicated units. The default mode thresholds a
linear luminance at half scale. `"mode": "dither"` uses error diffusion.
`"strip": true` needs five frames per track and 18 columns.

The optimizer encloses rays before placing sloping dividers. A custom job
can produce an exploratory film whose conservative diffraction budget
exceeds 10%. Check `ten_percent` and the light assumptions separately.
The geometric simulator can also predict an off-band exposure. A bright
off-band image has no schedule guarantee.

The [Rattle](proof.md) option uses a trusted local executable. A check
without it regenerates the expected integer questions but does not
claim a new execution. The included receipts record 27,191 comparisons
on the standard design and 27,371 on the instrumented design. Each run
includes positive and negative controls. The checked items are the
half-plane inequalities, printed bits and an optical threshold comparison.
External calculations supply the ray enclosures and optical bounds. Two
AnTT kernels separately checked the stated finite counting and propagation
of error lemmas. Neither checker simulates physical sunlight.

## What happened in a full year of simulations?

The [reference calculation](../tools/meridian_study.py) used the pinned
SPA implementation independently of the scheduling code. It evaluated
each end and center of every appointment in 2027 at Amman, Blacksburg,
Los Angeles, Tokyo, Cape Town, Sydney, Santiago and Buenos Aires.

| Quantity | Result on the standard plate |
|---|---:|
| Days across the eight sites | 2,920 |
| Appointments | 14,600 |
| Simulated exposures | 43,800 |
| Binary pixel decisions | 7,884,000 |
| Wrong geometric decisions | 0 |
| Lowest modeled white-to-black ratio within a frame | 3.248 |
| Samples below 3∶1 with 200 lux on the viewer side | 43,800 |
| Civil labels that fell in their solar window | 758 of 14,600 |
| Same civil labels with ≥90% direct power in a different slot | 6,187 |

The nominal light case used 85,000 direct normal lux, a uniform sky
contributing 9,000 diffuse lux and 10 viewer-side lux. The geometric
comparison is for the supplied movies. The more conservative inequality
for all binary programs and arbitrary angular sky mixtures at the
declared tolerance limits is much stricter. With 85,000 direct normal
lux and 2,000 diffuse lux it permits only about **3.4 viewer lux** for
3∶1. That is a reason to measure the shade before ordering the full film.

[Calendar and geometry record](../meridian/checks/calendar.json) ·
[Independent PDF readback](../meridian/checks/print-plate.json) ·
[Instrumented readback](../meridian/checks/print-observatory.json)

The [separate coherent simulation](../tools/meridian_wave.py) propagates
a periodic lattice with a square-root phase. Its lowest final tested
edge fraction was 0.996835 and the largest change on the final refinement
was 0.000676. This sample uses the supplied slot boundaries and selected
stress conditions. It complements the [uniform analytical bound](meridian-theory.md)
of 0.085598309 on missed power under the different, incoherent-pupil
quadratic model. [Wave samples](../meridian/checks/wave.json)

### Which days might have enough light?

```sh
sunpost annual climate meridian/plate local-weather.epw --viewer 10 --contrast 3
```

Use hourly [EnergyPlus weather files](https://energyplus.net/assets/nrel_custom/pdfs/pdfs_v24.2.0/AuxiliaryPrograms.pdf#page=62)
with usable direct normal and diffuse horizontal **illuminance**, fields
N17 and N18, in lux. The compiler does not infer lux from watts. It
requires 8,760 different hourly records in one non-leap-year layout.
It pairs a synthetic solar year with local standard time and compares
hourly values with interpolation between hourly midpoints.
These [illumination estimates](https://energyplus.net/assets/nrel_custom/pdfs/pdfs_v23.1.0/TipsAndTricksUsingEnergyPlus.pdf#page=11)
do not establish the conditions during a particular ten-minute window.

| Weather station | Hourly windows passing out of 1,825 | Days passing all five out of 365 | Windows passing after interpolation |
|---|---:|---:|---:|
| Fayetteville | 745 | 78 | 730 |
| Phoenix | 1,315 | 208 | 1,313 |
| Charlotte | 796 | 86 | 792 |
| Las Vegas | 1,267 | 180 | 1,246 |
| Oklahoma City | 902 | 121 | 892 |
| Dallas–Fort Worth | 899 | 110 | 883 |
| Cape Town | 970 | 143 | 969 |

These are scenario counts on the supplied art at 10 viewer-side lux.
Terrain, nearby buildings, directional sky brightness and real cloud timing
can dominate. [Weather source and file versions](https://github.com/NatLabRockies/OpenStudio-HPXML/tree/dd85e55afcd06d0fa6b9365547a9e18bc7ec84a9/weather)
· [Calculation and checksums](../meridian/checks/climate.json)

## Put true north on the board

```sh
sunpost field --site 31.95 35.93 --zone Asia/Amman --date 2027-06-21 \
  --days 14 --plate meridian/observatory -o build/field
sunpost survey examples/shadows.json
```

A paper kit contains a clock and a blank grid. The 50 mm scale bar checks
the printer. Install a straight vertical post at the origin on a level
board. Measure height from the paper. Use positive $x$ to the right and
positive $y$ toward the top of the page. Observe only the shadow.
An in-band clock includes CSV and calendar windows. Other latitudes get
the paper instrument without invented appointments.

**Known place and time.** Measure a single tip. Run
`sunpost aim --site LAT LON --zone ZONE --at TIMESTAMP --tip X Y --height H`
with a timestamp including its offset. The result is the clockwise angle
from the top of the board to north and an angular allowance. Compare
expected and actual shadow lengths. A very short shadow has poor bearing
precision. The tool rejects a tip inside its uncertainty circle.

**Unknown place.** Mark the tip at least three times in order on the same
fixed board, preferably spanning several hours. Times, date and location
are unnecessary. The supplied [example marks](../examples/shadows.json)
are simulated. Replace them before trying to orient a physical device.
Three-shadow recovery has a long history. See
[J. G. Freeman’s 1993 paper](https://sundialsoc.org.uk/bulletin_pdf/1993-3.pdf#page=25).
This implementation adds bounded uncertainty and rejection for an
inadequate arc.

For post height $h$, normalize $(-x,-y,h)$ at each tip to obtain the
direction of the Sun on the board. The dot product with the local
celestial pole is nearly constant during the day. Fit the plane through
the directions by the smallest singular vector of their centered matrix.
Time order chooses a sign when the turning direction is resolved.
The pole’s elevation is latitude and its horizontal bearing gives
north. Projected directions around that pole give apparent solar times.

For the conditional bounds, account for tip radius, height error, angular
perturbations and daily declination drift. Each pair limits the dot
product of the direction difference with the true pole. Intersect
the resulting bands in the tangent plane, bound the unobserved normal
component and refine. The full calculation is in
[shadows.py](../src/sunpost/shadows.py). It requires ordered observations,
positive time progress of less than half a rotation per step and a fixed
post. A fitted number alone does not establish a valid orientation.
Do not rely on a recovered bearing outside the total angular budget of
a plate.

In [3,840 independent simulated trials](../meridian/checks/survey.json),
the 40 mm post and one-hour arc produced 1,190 unresolved orientations
and 90 rejections. None qualified. All 1,280 six-hour trials with the
same post resolved. Median errors were 0.315° latitude, 0.095° north
and 0.59 apparent minutes. Only 963 complete six-hour traces fit on the
sheet. With a 100 mm post the corresponding number fell to 237. Extend
the board before increasing the height.

## From simulation to a bench test

Start with a camera on a tripod, manual exposure, linearized readings
and the [reference strip](witness.md). Record film dimensions and optical
density, substrate thickness and index, the viewing hood, the actual
solar vector and both sides’ light levels. Repeat at center times,
at interval ends and well outside the interval. Include a dark cap,
a uniform clear control, an intentionally shifted mask and a bright-room
trial. Hold one run out of any calibration. Use the
[measurement protocol](../calibration/PROTOCOL.md) as a starting point.
Do not label the plate validated from a synthetic readback.
