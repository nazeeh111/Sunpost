# Sunpost

**Compile sunlight into a movie.** Put identical copies of a passive display
in Amman and Blacksburg. At local solar noon a heart pulses in one city and
a boat crosses the other. The Sun selects the picture. There is no motor,
battery, electronics or connection between the copies.

**[Download the complete kit](https://github.com/nazeeh111/Sunpost/archive/refs/tags/v0.2.0.zip)** ·
[Offline Fieldbook](Fieldbook.html) · [How to design a plate](docs/planning.md) ·
[Evidence and limitations](docs/verification-02.md)

![Simulated Daylight screens in Amman and Blacksburg with two moving light paths inside one cell](docs/media/Daylight.gif)

The loop compresses 54 solar minutes into seconds. Both screens use a
fixed exposure. The center shows where the two beams land in one cell.
The labels above each display are civil times. [Source and light readings](routes/checks/loop.json)

**Simulation only.** The print files have been checked digitally.
No physical prototype has been measured. Direct sunlight, accurate
alignment and a shaded diffuser are essential. The same light can recur
elsewhere. The design cannot authenticate a location.

## Try it in a minute

Extract the kit and open **Fieldbook.html** in a browser. The compiler,
example movies, simulator and downloads are in that file. No account,
Python installation or network connection is needed. On GitHub, use
**Download raw file** to save an individual HTML file before opening it.

1. Move the time slider. Switch to **Inside a pixel** to see both
   geographic addresses on the same print.
2. Choose **What collides at noon?** Two different year-round messages
   would need the same incoming ray. Inspect the suggested timing change.
3. Choose **Daylight** and **Find dates**. Try Austin in 2027. The
   unchanged plate supports two six-day runs of the Amman film under
   the specified conditions. To design for another site, edit a movie
   and use **Find the longest season**.
4. Download a print kit. It contains the films, a reusable project,
   a timetable and any stop templates. The [Python replay](#compile-your-first-plate)
   compares the masks with a separate implementation and generates a PDF.

## What the compiler decides

| Need | Example and result | Inspect |
|---|---|---|
| Keep the same solar times in two nearby latitude bands | **Daylight** supports June 6–July 6, 2027 in Amman and Blacksburg, with three ±2 minute windows at 11:33, 12:00 and 12:27. Geometric protection uses a fin array. | [Build](routes/daylight/BUILD.md) · [A4 films](routes/daylight/film-pair.pdf) · [Checks](routes/checks/daylight.json) |
| Fit three films through the year | **Crossing** searches 26 stock options and stepped time changes. A second optimizer agrees on a maximum shift of 60 minutes and 175 minutes total. Other appearances are possible. | [Schedule](routes/crossing/schedule.csv) · [Independent optimization](routes/checks/crossing-milp.json) |
| Keep exact times across the date line and high latitudes | **Voyage** fits nine dated appointments in Reykjavík, Kiritimati and Ushuaia with no retiming. | [Inputs](examples/voyage.json) · [Films](routes/voyage/film-pair.pdf) |
| Play a clock every day | **Meridian** supports two independent five-frame films at 31.5°–37.5° north and south. The physical illumination still has to be adequate. | [Annual clock](docs/meridian.md) · [Why two is sharp at noon](docs/meridian-theory.md) |
| Diagnose a reading | **Observatory** uses a reference row to estimate ten optical contributions from a single capture and can abstain when the measurements disagree. | [Try the damaged image](docs/witness.md) · [Results](meridian/readback/readback.json) |

[How the solver works](docs/planning.md) distinguishes a physical
contradiction, a rejected manufacturing option and a missing measurement.
The sample plates encode original, changeable images. They have no
hard-coded city selector.

## More ways to use sunlight

The [illustrated field guide](Sunpost.pdf) covers the earlier air-gap
collection. Open [Tour](Tour.html) to compare a three-city program,
[Studio](synchronized/Studio.html) to edit it, or the
[simulator](Sunpost.html) to inspect all ten air-gap editions.

![Computed screen readings in three cities as the light changes](docs/media/Lighthouse.gif)

A whale dives in Reykjavík, a sailboat crosses Lisbon and a bird returns to
Dakar. A controlled mix of direct and diffuse light can change all three
pictures to a shared lighthouse. The loop compresses 72 minutes into seconds.
The changing white point is labeled. Real clouds and haze vary by site.

## Watch the same print go around the world

[The westward tour](Tour.html) is a one-file simulator. Drag the dots to
move the three sites together. Press **Play** and compare **Solar time** with
**Original UTC**. A time shift changes the directions that illuminate the
stationary copies. You can download the new schedule.

![Three sets of stationary copies, starting east and ending west](docs/media/Tour.gif)

In the June solstice calculation the whole movie can travel to any longitude
within ±0.02° of each design latitude. Each copy uses one new start time.
The [latitude analysis](docs/latitude.md) includes one second of clock error,
one micrometre of additional registration error, constant atmosphere and
an idealized uniform disk. It bounds normalized direct power.

The [synchronized print](docs/synchrony.md) has a second useful operating
point. At the original sites it follows a common fade with at most 8.95%
calculated error for arbitrary replacement movies and up to 10 µm of
rigid displacement per axis. Moving the site and moving the films share
one error budget. Start with its [film pair](synchronized/plate/fabrication/film-pair.pdf),
[alignment version](synchronized/alignment/BUILD.md) and [bench shade](hood/BUILD.md)
for this experiment. The original paired film performed better at the exact frame
times under combined assembly errors. Of 256 simulated builds, 248 passed
after one alignment step, versus 227 with the synchronized print.
[Matched comparison](docs/synchrony.md#which-film-to-build)
The more compact [postcard](editions/postcard/fabrication/BUILD.md)
is the easier first physical test.

## Start with the artwork

Open [the synchronized editor](synchronized/Studio.html) or [the first
paired editor](Studio.html) in a local browser. Choose a city or Overcast and draw on
the left. Import original PNG, JPEG or WebP stills, copy a frame or invert it.
The predicted light on the right updates from the optical model. Use **Save
draft** to keep an editable copy and **Export print kit** for the paired
SVGs, inputs, registration marks, support drawings and schedule. An edited
story changes only the rear print. Each location uses the same physical design.

Studio fixes a well-tested schedule and geometry. Use the Python compiler to
change dates, cities, spacing, images and optical assumptions. The separate
`Sunpost.html` viewer lets you move the two masks, try another location, vary
light or inspect the actual tile pattern in one pixel. Both pages work offline.
The colors encode predicted monochrome light.

## Three experiments worth opening

| Design | What it tests | Files |
|---|---|---|
| The lighthouse | 21 independent movie frames plus a shared still under cloud. Any binary artwork can replace the 22 inputs at the specified lighting. | [Editor](Studio.html) · [Theory and tests](docs/duplex.md) · [Print pair](editions/duplex/fabrication/film-pair.pdf) |
| Six stops | A level plate plays five frames each in Osaka, Hanoi, Amman, Accra, Rio de Janeiro and Blacksburg on March 20, 2027. | [Film loop](docs/media/Six-stops.gif) · [Viewer](editions/relay/viewer.html) · [Build](editions/relay/fabrication/BUILD.md) |
| Postmarks | The same Atlantic front sheet selects nine independent local clock readings at each of three cities. | [Schedule](editions/postmarks/schedule.csv) · [Proof](docs/grid-proof.md) · [Viewer](editions/postmarks/viewer.html) |

For the least demanding first build use [Air and water](editions/postcard/fabrication/BUILD.md).
Its two films are 88 × 72 mm. Read the [bench protocol](calibration/PROTOCOL.md).
Keep a fixed non-see-through diffusing screen in place. Inspect only screen
light. Never look or aim a camera through the masks at the Sun. Read
[NASA's viewing precautions](https://science.nasa.gov/eclipses/safety/).

## Compile your first plate

Python 3.11 or later, NumPy, SciPy, Pillow, ReportLab and time-zone data
are required. From the extracted source directory, using a new virtual
environment, run the following in a POSIX shell.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install downloads/sunpost_optics-0.2.0-py3-none-any.whl
python -m pip install "pytest>=8" "pypdf>=4" "pypdfium2>=4"
sunpost plan examples/daylight.json -o my-design
sunpost check-plan my-design --job examples/daylight.json
sunpost scan-plan my-design --track 1 --date 2027-06-21 -o first-day
sunpost check examples/postcard.json
sunpost compile examples/postcard.json -o first
sunpost verify first
sunpost simulate first --track 1 --count 49 --seconds 60 -o playback
sunpost tour synchronized/plate --track 2 --longitude 140 --zone Asia/Tokyo
python -m pytest -q
```

The second install adds test tools. To develop from source, use
`python -m pip install ".[test]"` in place of both installs. The JavaScript
pages and guide can be used without Python.

To import a Fieldbook download instead, run
`sunpost plan Sunpost-film-kit.zip -o my-import`. The program compares
the actual SVGs, recomputes the appointment times and makes a PDF.
Use `sunpost best-season examples/daylight.json --year 2027 -o year`
to search for the longest continuous run of the same solar hours.
The [reproduction commands](docs/verification-02.md) include the
optional Rattle replay.

The folder `first` contains the matched film positives in PDF and SVG, an
STL and DXF spacer, seat coordinates, a base template, the schedule, a
portable viewer, response matrices and a file manifest. `playback` contains
the sampled light levels, a CSV and frames with a common exposure. Choose
new output names on repeat runs.

[Input format and commands](docs/usage.md) explain animated GIFs, image lists,
UTC and local times, weather, grayscale, schedule conflicts, simulation,
manufacturing trials and alternate masks. The [verification guide](docs/proof.md)
explains how to replay Rattle separately. Do not execute a prebuilt binary
without checking its origin. Python can verify the examples without it.

## What we found

* **The original calculation works at the equinox.** An independent
  integration of the reference file's actual SVG windows reproduced all
  9,216 target bits. With two degrees of declination shift, four of its
  sixteen frames developed errors. [Reference audit](docs/original.md)
* **The Sun limits how fast independent pictures can change.** With a
  uniform 0.533° disk and 10% allowed direct error, opposite binary readings
  need at least 0.366° separation, about 1.46 apparent solar minutes at the
  equinox. A realistic dimmer rim changes that estimate.
  [Capacity](docs/capacity.md) · [Solar profile comparison](docs/solar-shape.md)
* **One discrete problem has an exact answer.** On a specified Atlantic
  geometry, 27 of 219 one-minute candidate positions can be independently
  programmed within 10% direct error. This is a limit on a fixed matrix,
  binary tiles and schedule. Another plate supports 30 scheduled frames.
  [Construction and upper bound](docs/grid-proof.md)
* **The viewing environment can decide the result.** The paired plate
  assumes 15 lx on the viewer side in sun and 10 lx under cloud. A light
  leak can erase the second picture. Other films trade information density
  for brightness, easier mounting or less demanding shade.
  [Model](docs/optics.md) · [Results](docs/validation.md)
* **Alignment is measurable in principle.** A separate film adds sixteen
  split windows in the border. It leaves all 3,893,760 active tiles unchanged.
  Use the [alignment study](docs/alignment.md) and [alternative drawing](alignment/BUILD.md)
  to see the effect of very small translations.
* **The proof boundary matters.** The Rattle-built checker evaluates integer
  decisions. Separate AnTT proofs establish finite-mass inequalities and
  decoder properties. Python generates optical matrices and assembles the
  finite certificates. A second diffraction solver tests those predictions.
  No proof covers a fabricated display. [Trust and reproduction](docs/proof.md)

## Where to look next

| Path | Contents |
|---|---|
| [src/sunpost](src/sunpost) | Compiler, optical models, physical simulation, offline viewer and Studio |
| [examples](examples) | Original artwork, drawing programs, input jobs and an intentional collision |
| [routes](routes) · [meridian](meridian) | Fixed and repeating film pairs, source requests, measurement examples, calendars, print and optical checks |
| [editions](editions) | Ten print runs and two optional accessories |
| [synchronized](synchronized) · [hood](hood) | Alternative timing print, editor, evidence and viewing shade |
| [docs](docs) | Assumptions, equations, diagrams, reference links and operating limits |
| [tools](tools) · [studies](studies) | Reproducible numerical experiments, adverse cases and machine-readable results |
| [proof](proof) · [theory](theory) · [verification](verification) | Rattle source, AnTT theorems, local replay binary and build inputs |
| [tests](tests) · [reviews](reviews) | Regression tests and responses to independent technical review |

[Release and reproduction](docs/reproduction.md) covers the archive, wheel,
third-party tools, validation and operating limits. The [technical review
record](reviews/dispositions.md) tracks findings and corrections.

The historical reference HTML stays separate. Its artwork, the external SPA
implementation and the full proof toolchain are excluded. Original Sunpost
code and artwork are [MIT licensed](LICENSE). See [notices](NOTICE.md)
for the proof program, verification files, fonts and geographic data.
