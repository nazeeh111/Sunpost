# Find a plate that keeps its appointments

**Start with [Fieldbook](../Fieldbook.html).** Download the file, open it
locally and move the solar time slider. Each screen integrates the light
through the same pair of masks. The two clocks are local. Choose a site to
draw or import a film. Choose **Adjust** to change the allowed time shifts,
sheet size, daylight requirements and viewing interval.

The hard decision is whether to promise an image. A requested frame can be
unavailable for many reasons. The Sun may be too low, the room too bright,
a time may repeat at a clock change, or two stations may need opposite
outputs for the very same direction. A failure with a particular printer
has a different meaning from that last contradiction.

## Try three questions

| Question | Example | What to inspect |
|---|---|---|
| Can close latitudes get different images at the same hours? | [Daylight](../routes/daylight/report.json) | Select noon. Look inside a pixel and compare where the white apertures land. |
| What would have to move to keep three movies all year? | [Crossing](../routes/crossing/report.json) | Expand the assigned times. Scan Amman on March 20 to find other appearances. |
| Can one print span high latitudes and the date line? | [Voyage](../routes/voyage/report.json) | Reykjavík in June, Kiritimati in March and Ushuaia in December. Switch the pair and download the schedule. |

The screen view shows cell averages. Raw spots are a schematic size and
position view before diffusion. They cannot reproduce the scattering or
appearance of a real diffuser. The angular map colors every available
address in one cell. A particular printed pixel passes only the subset
whose source bit is one.

### Make your own

1. Select **New project** or adapt an example. A lower resolution can make
   a smaller sample practical. Editing a pixel does not change the geometry
   unless you explicitly allow identical frames to share addresses.
2. Give latitude in degrees north, longitude in degrees east, and an IANA
   time zone. For a continuous season, use apparent solar time. Noon means
   upper transit. Try **Find dates** before deciding to print another plate.
3. Decide whether you need just the appointments, protection through
   specified hours, or a geometric cutoff for the rest of the day. The
   last option adds physical walls. Set the maximum time change to zero for
   fixed times.
4. Inspect the result and the local timetable. An automatically tested
   alternative has its own settings. Applying it is a separate action.
5. Save the JSON project. **Print kit** creates SVG positives, any wall
   templates, a CSV, a calendar and a portable job. All operations are
   local. Closing the page discards unsaved changes. The kit includes your
   images as bits and your locations. Treat it as private if either matters.
6. Use the Python commands below to verify the browser geometry and make
   the two-page print PDF. Check actual dimensions before committing to
   stock. Inspect a coupon before attempting a full build.

## Command line

[Installation](usage.md#install-the-compiler) uses the included Python
wheel. Use a different output directory for each run. No command overwrites
an existing build. These commands run from an extracted kit.

```sh
sunpost plan examples/daylight.json -o build/daylight
sunpost check-plan build/daylight --job examples/daylight.json
sunpost scan-plan build/daylight --track 1 --date 2027-06-06 -o build/scan
sunpost find-dates build/daylight --site 30.2672 -97.7431 \
  --zone America/Chicago --year 2027 -o build/austin
```

To check an offline edit, pass either the original browser ZIP or the
portable `request.json` inside it. The ZIP reader never extracts files.
It accepts only the exact file list of the stored Fieldbook export. It
compares the selected assignment and every SVG with the Python rebuild.
Calendar and instruction files are regenerated. They are not authenticated
by the SVG comparison. The bundled checker is for Linux x86-64. Use it
only after verifying its [origin and checksum](proof.md).

```sh
sunpost plan Sunpost-film-kit.zip -o build/checked --rattle verification/sunpost-check
sunpost check-plan build/checked --rattle verification/sunpost-check
```

Exit code 3 from `plan` means the request was blocked. Read `report.json`.
The directory contains no fabrication files. When a tested alternative is
available, it has a separate `proposal.json` file. Inspect any change of
dates, lighting or other assumptions before compiling it. Exit code 2
indicates an input, execution or search-limit error. A search stopped at
its limit cannot establish infeasibility.

### A complete small request

Save as `screening.json` and run `sunpost plan screening.json -o build/news`.
Each text frame contains the rows of a 5 × 5 image, top to bottom. White
means one.

```json
{
  "title": "Two directions",
  "size": [5, 5],
  "hold": 2,
  "move": 30,
  "step": 5,
  "tracks": [
    {
      "name": "Quito",
      "lat": -0.1807,
      "lon": -78.4678,
      "zone": "America/Guayaquil",
      "date": "2028-03-20",
      "start": "11:30",
      "every": 60,
      "frames": ["0010001110111110010000100", "0010000100111110111000100"]
    },
    {
      "name": "Osaka",
      "lat": 34.69,
      "lon": 135.5,
      "zone": "Asia/Tokyo",
      "date": "2028-03-20",
      "times": ["11:30", "12:30"],
      "frames": ["0010001000111110100000100", "0010000010111110001000100"]
    }
  ]
}
```

A list of relative PNG, JPEG, PGM or other supported picture paths, one
animated GIF, or a mix of input sequences also works. Image files must
be inside the job directory tree. Use images you have the right to use.
The compiler expands every frame in order. You set screening times, so
the milliseconds between GIF frames are ignored. Python decodes sRGB to
linear light, composites over black, fits without stretching, then uses
a half-light threshold or error diffusion with `"mode": "dither"`.
The editor lets you set a threshold when importing and uses the browser's
resampler. Compare the exported bits when resampling matters. Use Python
for animated input if the browser lacks a compatible decoder.

### The request contract

| Field | Meaning |
|---|---|
| `size` | Required width and height in pixels. 1–128 each. At most 64 frames and 150,000 source bits per request. |
| `hold` | Solar minutes on **each** side of a center, from 1 to 10. Default 3. Local-clock tracks use civil minutes. |
| `move`, `step` | Permitted changes are signed multiples of `step` up to `move`. Defaults 0 and 10 minutes. Up to 60 steps each way. |
| `family` | `isolated` uses one entrance per output cell. `periodic` uses an enlarged entrance array. |
| `stock_mm` | Optional subset of the family’s stock thicknesses. [Full catalogue](../src/sunpost/envelope.py). |
| `max_mm` | Width and height including the 10 mm border on all sides. The PDF adds at least 6 mm per side. No automatic page rotation. |
| `light` | `hood`, `booth`, `outdoor`, `optics` or a CLI list of integer direct normal, diffuse and viewer-side lux, then integer contrast. |
| `guard` | Optional [start, end] solar hours as two HH:MM strings between 06:00 and 18:00. Every window must fit inside. Every site must avoid all other tracks’ assigned tiles throughout the interval. Unguarded solar times can cover the full day, including high-latitude summer daylight. |
| `fins` | Optional all-day geometric stop. Requires a symmetric guard with half-width 10–180 min, and absolute latitude at most 45°. |
| `season`, `extend` | Minimum and maximum **radius** in calendar days about each selected local transit date. 0 through 183. The same radius applies to every dated track. A skipped or doubled transit day caps the contiguous radius. A missing date in the mandatory minimum is an error. |
| `sample_date` | One reference date for annual calendars, default 2027-03-20. The annual optical program covers the stated continuous declination interval. |
| `share` | If true, identical complete frames can use common tiles. This sacrifices independent rewriting. Protected tracks still avoid each other. |
| `tracks[].name, lat, lon, zone` | Name and latitude required. Default longitude 0°, zone UTC. Use the actual longitude and zone for the timetable. |
| `radius` in a track | Latitude half-width from 0° to 5°. Timing labels apply at each site’s own apparent hour. |
| `date`, `clock` in a track | `annual` or YYYY-MM-DD from 1902 through 2098. `solar` by default. A single dated program can instead use `local` with explicit longitude and zone. No ambiguous or skipped wall-time windows. |
| `frames` and times | One HH:MM per decoded frame in `times` or `start` and integer cadence `every`. Use increasing times in one day. |
| `move`, `rigid` in a track | Override the global time limit. `rigid: true` forces a common shift, preserving all frame spacings. |

A local date denotes the date of solar transit for a solar request.
Unusual time-zone boundaries can place an appointment on a different
civil date. CSV and iCalendar times use the calculated instant. A clock
can change after a file is exported. Regenerate the calendar if local
rules change.

## What is verified

The geometry, illumination envelope and combinatorial search are three
different calculations. The [annual derivation](meridian-theory.md)
gives the ray projection, optical assumptions and slit bounds. The
following changes support general programs.

### Cover whole intervals

Use twentieths of a degree for angular endpoints, millionths for direction
cosines and micrometres for lengths. Solar hour angle is 15 degrees per
hour relative to noon. Enclose the latitude range and both ends of each
window. Annual declinations range continuously from −23.5° to +23.5°.
A single date uses the center declination expanded by 0.10° before
rounding. A protected or extended season instead uses the minimum and
maximum of all selected transit declinations with 0.15° extra on each
side, covering a continuous band. Local-clock windows have a further
0.05° allowance in hour angle. Their offset must remain consistent.

These are explicit angular contracts. The calendar model predicts when
they should hold. Check the solar ephemeris, unexpected refraction, clock
error and mounting at the installation. The 0.72° cone includes the
solar disk, pointing and every remaining angular deviation together.
It is **not** 0.72° of free mounting error. The full beam must clear
20° elevation. Some narrower apertures require an even higher Sun.

For each closed box, enclose the refracted slopes using positive interval
division and outward rounding. Multiply by the thickness interval and
expand by the two aperture half-widths. Add 79 µm in both axes, comprising
45 µm of registration, 12 µm at each mask edge and 10 µm of reserve.
Cover every touched 200 µm tile, including both sides of an exact seam.
The isolated family takes the horizontal hull in each occupied row.
The periodic family retains the union after folding into one period.

### Recover space with a larger entrance array

A long propagation distance improves angular discrimination but enlarges
a conventional pixel. Here the entrance array extends beyond the active
image. A shifted aperture may serve a pixel several columns away. Every
source opening is the same, so the set of available positions within an
output pixel is periodic.

Let $P$ be pitch, $R$ the maximum displacement through the stock from
any direction in the upper hemisphere, $a$ the larger entrance half-size
including its phase offset, and $k$ the number of extra aperture rows on
each edge. Require

$$
(k+1/2)P > R+a+79\,\mu\mathrm m + \lVert s\rVert_\infty+200\,\mu\mathrm m.
$$

Here $s$ is a rigid displacement of the active image area. In each axis
the compiler looks for a shared seam with an unused tile on **both**
sides across all appointments. It chooses the closest such seam and
checks the translated mask again. This puts every expanded scheduled
footprint wholly inside a single translated detector cell, including at
the finite border. The printed fiducials stay fixed. Do not “correct” the
intentional shift.

For a protected interval, all tiles reachable at a destination are
reserved against other stories, including off-slot rays that cross a
period boundary. This is a bound on **geometric access to the code**.
There may be other appearances of the local movie or partially lit frames.
Diffraction tails and ink leakage are separate.

### Choose the times

A variable represents a frame. Each choice has a time, an angular
enclosure and an occupied tile set. Remove choices outside the Sun, light,
guard and wall constraints. For two different variables, delete a pair
if their guard tiles collide, their order or holds conflict, or their
shifts disagree under a rigid cadence. Use explicit sharing only when the
complete binary frames agree.

The solver removes choices without a partner in another frame, then
branches on the smallest remaining domain. It tests the shared seam
constraint on fixed assignments. Every extension preserves occupied tiles,
so a failed seam cannot be recovered by adding another frame. The sum of
the cheapest available moves is a lower bound on the remaining cost.
Pruning by that bound and exhaustive branching preserve the optimum.

1. Maximize the common season radius within `season` and `extend`.
2. Minimize the largest absolute time change.
3. Minimize the sum of absolute time changes.
4. Choose the highest minimum useful opening fraction in catalogue order,
   proportional to $(a-12)(b-12)(1-e)/P^2$ for aperture half-sizes $a,b$
   in µm and direct spill bound $e$. This last measure ignores incidence
   differences. It ranks apertures after the light constraints are met.

The season search can bisect because it uses a fixed one-degree
declination partition. As the radius grows, each existing subinterval
persists or expands. The masks can only grow and the lower incidence
bound can only fall. The wall height needed for the outer cutoff is
constant for one geometry. The admission test for this height only gets
stricter. Likewise a larger allowed time displacement cannot remove a
candidate. The final search at the best radius minimizes the sum.

The result is exact for this finite catalogue, stepped moves, quantized
enclosures, placement rule and seam convention. A different topology,
finer tiles, nonuniform pitches or more precise aiming could change it.
A blocked plan with available stock reports a deletion-minimal set of
frames. Each omission has a feasible witness for the rest of that set.
The site protections remain in force, including at a site whose frames
are omitted. There can be several such subsets.

### A limit independent of printing

A separate lower bound asks what an ideal angular selector would have
to do. It applies to annual solar windows in a latitude strip narrower
than 47°, with fixed orientation, a normalized uniform spherical source
of radius at least 0.26° and at most 10% error for opposite bits. Use
the same radius for the pair and the same directional transfer function
in $[0,1]$. This is the [total variation model](capacity.md).

Write $h$ for the requested half-duration in minutes. Two centers must
be more than $2h+1$ minutes apart. Overlapping windows share a ray by
the opposed-declination construction in the [channel proof](meridian-theory.md).
For a gap between their nearest endpoints of at most one minute, use
that same construction at the midpoint of the gap. Move each center ray
to its own endpoint at constant declination. A rotation about the Earth’s
axis cannot move the ray farther than the rotation angle. The two directions
are now at most 0.25° apart. If either endpoint violates the elevation
contract the request has already failed.

The intersection contains a cap centered at the midpoint with radius
$\rho-0.125^\circ$. The area of a spherical cap is proportional to the
squared sine of half its radius. Concavity of sine gives a shared fraction
at least $(1-0.125/0.26)^2>0.26$. The total variation distance is then
below 0.74, too small for the required output difference of 0.8.

For $n$ independent appointments in a requested span of $L$ minutes,
a maximum shift $B$ gives a new span at most $L+2B$. Necessarily

$$
L+2B>(n-1)(2h+1).
$$

The report checks latitude and time subsets and rounds onto the stated
grid where possible. In Crossing the continuous lower bound is strictly
above 3.5 minutes. Five minutes is necessary on its grid. The actual
catalogue requires 60. That gap measures room for better optics and
packing, not proof that the general physical minimum is one hour.

### Light and wall budgets

All films assume a parallel plate with refractive index 1.480 to 1.505,
vacuum wavelengths 430–700 nm, thickness within 80 µm, optical density
at least 4.2, clear transmission 0.88 and a contact diffuser of
transmission 0.48 and reflectance 0.30. The compiler uses the conservative
black transmission bound 0.000064. For an incidence cosine lower bound
$m$ and lower index $n$, each squared refracted slope is bounded by

$$
r^2=(1-m^2)/(n^2-1+m^2), \qquad |q_xq_y|\le r^2/2.
$$

These bounds feed the [quadratic phase loss calculation](meridian-theory.md).
Every accepted stock has a modeled direct miss of at most 10% under
uniform illumination, regular mutually incoherent pupils and a contact
measurement. See that derivation for the separate worst-case contrast
test. It needs the same directional radiance over the whole sheet.
Reflections, a second air gap, scatter and pupil-size variation can
invalidate it. Fins are treated as geometric occluders. The aperture
bound presumes an undisturbed incident field at a scheduled opening.

| Setting | Direct normal lux | Diffuse lux | Viewer lux | Required ratio |
|---|---:|---:|---:|---:|
| Dark hood | 85,000 | 2,000 | 1 | 3 |
| Shaded booth | 85,000 | 6,000 | 5 | 3 |
| Open air | 85,000 | 9,000 | 200 | 3 |
| Optics only | 85,000 | 9,000 | 10 | No ratio required, preview only |

For the solar stop, divide the top of the entrance array into bays with
vertical north–south walls. Close the north and south ends. Let $G$ be
the half-angle of the guard, $Z$ the wall height in µm, and $a$ the
half-width of the entrance. Outside the guard through absolute hour angle
135°, the magnitude of the eastward travel component is at least
$\sin G\cos 24^\circ-0.012567$. The downward cosine is at most one.
Beyond 135°, with latitude within ±45° and declination within ±24°, the
maximum downward cosine before angular expansion is at most
$-\cos45^\circ\cos24^\circ/\sqrt2+\sin45^\circ\sin24^\circ<-0.16$.
Even the expanded cone is below the horizon.

Cover all four sides of the substrate continuously with opaque film.
Light entering an exposed side can bypass the entrance mask and the fins.
Use the two edge cut templates and test for leakage with the entrance
covered. The proof excludes side entry, internal reflections and scatter.

The shortest wall must therefore satisfy

$$
(Z-100)(\sin G\cos24^\circ-0.012567)\ge P/2+a+412.
$$

The 412 µm includes a 400 µm envelope for wall position relative to
the entrance lattice and 12 µm of pupil edge displacement. The condition
blocks any geometric path that would otherwise reach an opening, provided
the walls are opaque and continuously sealed. At each requested window,
upper-bound both lateral displacements at height $Z+100$ using the
enclosed extreme direction components and minimum downward cosine.
Require another 200 µm of clear space after tolerances. Check end walls
at the outermost entrance rows as well. Increasing height improves cutoff
and worsens clearance monotonically. Pick the 0.1 mm height step near
their crossing with the largest smaller margin.

## What the examples establish

* **Daylight** uses one 230.8 × 193.6 × 40 mm plate per location, 18
  ribs and two end caps at 35.4 mm height. Its three frames at 11:33,
  12:00 and 12:27 each have ±2 minutes. Both Amman and Blacksburg
  keep the entire run June 6 through July 6, 2027. The 31 days are the
  longest symmetric run around June 21 in the specified search. The
  full 11:04–12:56 interval excludes foreign geometric code access.
  The walls reject the remaining direct day in this model. The smallest
  remaining wall margin is 89 µm beyond the specified allowances.
* **Solstice** drops the fins. A 224 × 188 × 35 mm plate runs the same
  two locations on the same dates at 11:20, noon and 12:40 with ±3
  minutes. Its protection ends outside 11:14–12:46. Other images can
  then appear.
* **Crossing** tests three annual sites and nine independent slots. The
  [independent dense mixed-integer model](../tools/route_milp.py) uses
  one binary variable per time choice, a maximum-displacement variable
  and one inequality per distinct tile occupancy. It uses the same
  angular enclosures and different mask construction and solver. The
  [HiGHS run](../routes/checks/crossing-milp.json) agrees on 60 minutes
  maximum, 175 minutes total and stock profile 23 among 26 profiles.
  This is numerical corroboration. It has no off-slot protection.
* **Voyage** uses nine fixed appointments on three different dates. The
  16 mm stock gives 372 × 276 mm masks. The locations include a UTC+14
  time zone, a leap year and both signs of latitude.

[Independent PDF and SPA checks](../tools/route_study.py) read every
printed clear polygon, compare the SVG coordinates, snap within 0.25 µm
and reconstruct the complete grid. They predict the time of each integer
solar minute from the SPA equation of time. At each nominal station they
expand the spherical disk by 0.35° for aiming and propagate interval
limits for index, thickness and placement. On Daylight, all **7,006**
guard samples passed, including 930 scheduled ones. The largest center
time difference was under 1.4 seconds. A separate [wall calculation](../tools/stop_study.py)
used 89,280 minutes, including 46,752 outside-guard samples with a
potentially visible Sun. No sampled outside beam cleared the wall.
See the [plate](../routes/checks/daylight.json) and [stop](../routes/checks/stop.json)
records. These are sampled cross-checks of the continuous geometry.

The [wave probe](../tools/route_wave.py) uses a single isolated clear
slit at the roof, free-space angular spectrum propagation to the pupil,
and coherent repetition of that field in the substrate. It factors out
entry transmission. It ignores wall reflections, finite ends and
scattering. The seven lit probes include extreme wavelength and alignment
cases. The smallest intended slot power at the final tested resolutions
was 0.99093 relative to uniform clear-aperture illumination. The two
blocked probes received at most 0.000154 of that reference at the pupil.
The blocked field contains fine fringes beyond the retained slab modes.
Its downstream numbers are underresolved. Interpret only the input power
for those probes. [All numerical orders and samples](../routes/checks/wave.json)
are supplied. No hardware or weather availability follows from these tests.

## Choose the dates or reuse the print

These are different questions. Replacing a plate lets the optimizer place
its code boundaries differently. A date that works for a new film may fail
on one already installed.

### Longest common season with a new print

```sh
sunpost best-season examples/daylight.json --year 2027 -o build/season
sunpost check-plan build/season/plate --job build/season/selected.json
```

This command uses the supplied movies, coordinates, solar labels, holds,
light budget and manufacturing constraints. **It replaces the dates and
locks movement at zero** for all tracks. The result is the longest
consecutive sequence of transit dates within the selected year with a
single common print. Use `--from-date` and `--through` to constrain the
search, for example to the dates of an exhibition. The earliest start wins
a tie before stock priority. No design crosses the boundary of the search.
The output preserves the old request and the selected job separately.
A fixed job uses `run_days` with each track date as its **first** date.
It admits even as well as odd lengths. Set both symmetric season controls
to zero for this form.

Consider a candidate duration $L$ and possible starts $i$ through $j$.
Every such run contains the intersection $[j,i+L-1]$ when it is nonempty.
A failed intersection rejects the entire group. Otherwise split it and
search the left half first. No single point sampled in time can establish
a positive result. Each successful decision encloses every date in the
interval and the full hold around all solar times. The same fixed
declination grid and monotone containment rule apply at every length,
including one day. Therefore a film accepting $L$ days would also be
acceptable on any subinterval. Bisection on $L$ finds the maximum.

The report records a covering list of failed subintervals for all
possible starts one day beyond the optimum. The verifier checks the
cover has no gaps, tests each failed intersection through the ordinary
planner and checks the winning construction. It proves the duration
within the finite model, conditional on the shared interval arithmetic
and the solver. A separate exhaustive test covers all 28 contiguous
subintervals of a selected week. The calendar algorithm itself is checked
on every family closed under taking subintervals through six dates.

| Pair, 2027 | Longest common run | Intervals tested out of 66,795 |
|---|---|---:|
| Amman and Blacksburg | June 6–July 6, 31 days | 122 |
| Coquimbo and Valdivia | November 29–December 31, 33 days | 107 |
| Fukuoka and Incheon | None in these 41 size-compatible catalogue options | 579 |

The examples use the same A4-size constraint, images, fin requirement
and solar clock settings. [Reports, including the failed intervals](../routes/checks/seasons.json)
· [Search code](../src/sunpost/calendar_fit.py)
· [Replay](../tools/season_study.py)

### At a new site with the existing print

```sh
sunpost find-dates routes/daylight --site 30.2672 -97.7431 \
  --zone America/Chicago --year 2027 -o build/visit
```

The inverse test uses the actual physical offset and fixed fin height.
For each day it checks every appointment, the incident light threshold
and the protected interval for the entire track, with a transit-based
declination allowance of 0.15° before rounding. A dated local clock
program transfers at its nearest whole apparent solar minutes.
`--radius` extends the latitude tolerance. `--hold` can explicitly request
a shorter viewing window. A skipped date is listed as unavailable.

A failed test establishes no certified full-film window under that rule.
The original single-day unguarded planner can use a different, 0.10°
center-based declination allowance. One frame or a shorter period could
remain visible. This tool makes no forecast of clear skies.

| Station | 2027 qualifying days | Track |
|---|---:|---|
| Amman | 31 | Heart |
| Blacksburg | 31 | Boat |
| Austin | 12 | Heart |
| Kathmandu | 8 | Heart |
| Casablanca | 6 | Boat |
| Osaka | 10 | Boat |
| Tucson | 26 | Heart |
| Cairo | 10 | Heart |
| Singapore and Mexico City | 0 each | No listed run |

[Independent transfer checks](../tools/transfer_study.py) cover the 134
claimed site-days. The PDF, SPA and full geometric cap check passed all
15,142 protected solar minutes, including 2,010 scheduled minutes. A
separate wall calculation examined 192,960 full-day minutes, including
99,169 potentially lit samples outside the guard. The minimum scheduled
pupil clearance was 300 µm. Under the prescribed booth light, the
smallest independently computed contrast lower bound was over 4.36∶1
using the 10% optical budget. This is model agreement at the sampled
conditions. Doubling wall height clipped 1,340 scheduled samples.
Quarter-height walls admitted 32,659 unwanted paths in the cutoff test.
Raising viewer-side illumination to 200 lux lost the sufficient contrast
at all 2,010 scheduled samples. [Per-site record](../routes/checks/transfer.json)

## Prior work and limits

Multi-image shadow design has substantial prior art. See the
[parallel-mask digital sundial](https://www.digitalsundial.com/patent.html),
[Mitra and Pauly’s Shadow Art](https://www.research-collection.ethz.ch/entities/publication/70439a4e-6c81-481d-8714-a378a42c1ff3),
[Baran and colleagues’ layered attenuators](https://cs.dartmouth.edu/~wjarosz/publications/baran12manufacturing.html)
and [ShadowPix](https://cdfg.mit.edu/pdf/journal/2012-bermano-shadowpix-multiple-images-from-self-shadowing.pdf).
The engineering contribution here is a joint scheduling and fabrication
workflow with explicit geographic collisions, seasonal tolerances,
digital readback of the print files and changeable artwork. No priority claim is made.

Different sites can see the same direction. Even a protected plate can
show a complete movie elsewhere at another time of year. It cannot verify
someone’s location. Always use a contact diffuser and read from below.
Never look at the Sun through a mask. See [NASA solar viewing safety](https://science.nasa.gov/eclipses/safety/).
