# Making a film pair

Use [Fieldbook](../Fieldbook.html) for design, scheduling and field tools.
Read [planning and season search](planning.md) for the solid-substrate
compiler or [Meridian](meridian.md) for a repeating clock. This guide
also covers the ten air-gap designs.

## Read one first

Open [Sunpost.html](../Sunpost.html). Select an edition and compare the cities
at the same instant or the same point in each reel. A shared fraction of
playback can correspond to different civil times. Try the overcast preset,
move the date or the two sheets, and inspect one pixel. The world map probes
other sites. Points with a repeated address can also be at sea. Watch the
light readings as well as the amber pictures. A separately exposed image
can look clear on screen while delivering very little light.

The viewer is a local file. It contains the masks, embedded font, map and
fabrication downloads. At each direct exposure it projects the Sun, solves for
the light on the printed tiles and reads the resulting pattern. Scheduled
target images are unnecessary for this calculation. Overcast mode uses a
precomputed finite-sky integral for the stationary, aligned display. The
other controls use a faster diffuse average. The [model](optics.md) explains
both calculations.

## Install the compiler

Use Python 3.11 or newer with the system IANA time-zone database or the
Python `tzdata` package. In the extracted release kit, from the directory with
`pyproject.toml`, run the following. The commands use a POSIX shell.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install downloads/sunpost_optics-0.2.0-py3-none-any.whl
python -m pip install "pytest>=8" "pypdf>=4" "pypdfium2>=4"
sunpost --help
sunpost verify editions/postcard
```

The first install uses the wheel in the release. The second adds optional
test tools. To work directly from source use `python -m pip install ".[test]"`
in place of both, or `python -m pip install .` for the compiler alone. The
installer resolves NumPy, SciPy, Pillow, ReportLab and Windows time-zone data.
Keep the dependencies available locally if installing without a network.
The installed compiler and prebuilt viewers work offline. The Rattle checker is an
optional Linux program with a [separate trust boundary](proof.md).

Read-only commands such as `simulate` compare the bundle to its local file
hashes. Run `sunpost verify` for a deeper reconstruction of the artwork and
optical predictions. Neither check establishes the origin of an untrusted file.

Each write requires a **fresh** destination. An interrupted directory may
contain partial results. Keep its inputs, check it with `sunpost verify`
and pick a new output name before trying a fresh build.

## Move the same print

Open [the tour](../Tour.html) to see the synchronized plate at other
longitudes. For an arbitrary edition, choose a one-based track and give
the destination longitude. East is positive. The signed movement in the
map is relative to the original coordinates, while the following command
takes an **absolute** longitude.

```sh
sunpost tour synchronized/plate --track 2 --longitude 140 --zone Asia/Tokyo
sunpost tour editions/relay --track 3 --longitude 35.93 --latitude 31.95 \
  --zone Asia/Amman --days 1 --offset 10 --out visit.json
```

The solver matches the apparent solar hour angle at the midpoint of the
track. It preserves elapsed frame times and recomputes the selected
artwork's actual signal at every center. A 180° tie uses the later
occurrence. The optional day shift is measured in apparent solar days
and the final offset in seconds. Unsupported exposures produce a status
and a failed center summary. Passing that summary does not bound every
intermediate time. See [geographic limits](latitude.md).

## Supply original artwork

Copy [the postcard job](../examples/postcard.json) and its `frames` directory
together. This compact job also runs as written when saved beside that file.

```json
{
  "title": "Two crossings",
  "size": [16, 12],
  "tracks": [
    {
      "site": {"name": "Amman", "lat": 31.95, "lon": 35.93, "zone": "Asia/Amman"},
      "start": "2027-03-20T12:15:00",
      "minutes": 24,
      "frames": ["frames/balloon-1.png", "frames/balloon-2.png", "frames/balloon-3.png"]
    },
    {
      "site": {"name": "Blacksburg", "lat": 37.23, "lon": -80.41, "zone": "America/New_York"},
      "times": ["2027-03-20T17:05Z", "2027-03-20T17:29Z", "2027-03-20T17:53Z"],
      "frames": ["frames/fish-1.png", "frames/fish-2.png", "frames/fish-3.png"]
    }
  ],
  "search": {"pitches": [4], "cells": 20, "gaps": [15], "apertures": [0.8], "rolls": [45]}
}
```

* Each track contains a site, optional scene `label`, images and either
  increasing `times` or a `start` with a `minutes` interval. Add any number of
  compatible tracks. Repeat the same site for different dates. See
  [two seasons](../examples/calendar.json) and [six cities](../examples/relay.json).
  Avoid joining long gaps in one track if you intend to simulate playback.
* Latitude is positive north, longitude positive east. The default zone is
  UTC. Use local ISO times in the named IANA zone, or give `Z` or a UTC offset.
  Elapsed intervals stay fixed through daylight-saving changes. Ambiguous or
  skipped local times need offsets. Supported UTC years are 1901–2099.
  Optional `pressure` in hPa defaults to 1010 and `temperature` in °C to 15.
  Set pressure to zero to suppress atmospheric refraction.
* Paths must stay inside the job's directory. Use a PNG, GIF, JPEG, TIFF,
  BMP, WebP or PNM-family PBM, PGM or PPM image. `frames` can also be a single
  path. An animated GIF or multi-page file supplies its decoded frames in
  order. Specify one appointment per decoded frame. File playback durations
  have no optical meaning.
* `size` gives width then height, 1 to 1,024 pixels each. Start small.
  Print area, memory and the number of independent addresses will usually
  bind first. Each pixel contains a separate square array of binary tiles.
  More output pixels means a larger plate at the same pitch.
* The compiler treats RGB as sRGB, linearizes it, composites over black,
  takes luminance, corrects orientation and fits the aspect ratio with
  black bars. `mode` defaults to `binary` with a threshold of one half in
  linear light. `dither` uses error diffusion. `gray` targets 256 levels
  of direct transmission with a binary film. It uses a heuristic fit
  and has no Rattle tile-optimality claim. It is still monochrome.
* The app handles trusted local project data. Inspect untrusted image files
  and source trees before use. It never downloads missing images or tools.

## Compile, diagnose and verify

```sh
sunpost sun 38.7223 -9.1393 2027-06-21T13:01Z
sunpost check examples/postcard.json
sunpost compile examples/postcard.json -o my-card
sunpost verify my-card
sunpost capacity my-card --chains
sunpost viewer my-card -o my-card.html
```

`check` rejects hard directional conflicts and checks for candidate geometries.
A successful preflight leaves diffraction, image error and brightness to be
tested by `compile`. The optimizer ranks a finite grid, evaluates a shortlist
and refines up to three finalists. Failure of a search is not a mathematical
impossibility result. An incompatible job exits with status 3. Invalid input
or an existing destination normally returns 2. The flag `--allow-low-quality`
saves a candidate that missed its requested image-quality targets for
diagnosis. It cannot resolve a hard angular collision.

Try [the conflict control](../examples/collision.json). Opposite bits at an
identical site and instant need at least 50% error in this direct model.
The second command explicitly permits each entire track to move on a six-minute
grid. It returns the chosen shifts and writes the new times in the schedule.

```sh
sunpost check examples/collision.json
sunpost compile examples/collision.json --flex 12 --step 6 -o retimed
```

## Set the engineering assumptions

All settings below are optional top-level JSON objects. Unknown names raise
errors. Angles are degrees and lengths are millimetres. The [input
classes](../src/sunpost/project.py) and [optical parameters](../src/sunpost/optics.py)
give the exact defaults and checks.

| Object | Fields | What changes |
|---|---|---|
| `search` | `pitches`, `gaps`, `apertures` | Lists of pixel pitches, air gaps and square hole widths |
| `search` | `cells`, `min_feature_mm`, `max_plate_mm` | Tiles per side, minimum feature, maximum film width and height including spare pupils and marks |
| `search` | `normals`, `rolls` | List of [azimuth, elevation] pairs and common rolls. Empty normals use the mean direction. |
| `search` | `max_incidence_deg`, `min_elevation_deg`, `shortlist` | Direction and search limits |
| `search` | `error`, `contrast`, `hold_seconds` | Error allowance, minimum mean luminance ratio, half-window on each side |
| `lighting` | `direct_lux`, `diffuse_lux`, `viewer_lux` | Direct normal, incident diffuse and viewing-side illuminance |
| `lighting` | `clear`, `optical_density`, `transmit`, `reflect` | Clear film transmission, opaque density, diffuser transmission and reflectance |
| `tolerance` | `register_mm`, `gap_mm`, `aim_deg`, `roll_deg` | Standard deviations for the design model and assembly trials |
| `tolerance` | `aperture_mm` | Opening-width standard deviation in assembly trials |
| `tolerance` | `edge_mm`, `scale_ppm`, `twist_deg` | Uniform half-ranges for rear boundary bias, differential scale and twist |

The default search limit is 12% error and 3 to 1 luminance contrast. Each
binary frame must meet the error target separately for the **mean** bright
and dark classes that occur. Contrast compares those class means when both
exist. Grayscale uses mean absolute direct error with the bright and dark
extremes at 0.8 and 0.2. `meets` requires both center and training predictions
to pass. The latter averages the center and two endpoints with weights
1/2, 1/4 and 1/4 using a modeled distribution of errors. This average does
not guarantee a whole time interval or the performance of any single build.

## Program independent inputs

```sh
sunpost compile examples/postmarks.json --independent --plate editions/atlantic \
  --owners examples/owners.json -o local-clocks
sunpost cloud editions/atlantic examples/frames/letter.png -o with-plane
sunpost compile examples/duplex.json -o parent
sunpost duplex parent examples/frames/beacon.png --limit .084 \
  --bridge .092 --segments 8 --minimum 1.85 -o lighthouse
```

The [exclusive method](grid-proof.md) tests every owner's hit on both
matrices. With no supplied owner list, the optimizer attempts to find one.
Ordinary `cloud` instead adjusts the number of clear tiles per pixel for
a particular sunny movie and a common overcast still. The [paired
method](duplex.md) reserves equal positive and negative groups to separate
the **choice** of the overcast picture from the direct movies. It checks
the most adverse replacement artwork at the specified illumination.
`--limit` sets a design error on the primary groups. `--bridge` spends more
tiles on transitions, tested at the requested number of subdivisions.
`--minimum` sets the overcast contrast floor. A previously checked mapping
can be passed as a JSON list with `--mapping` instead of searching.

## Draw and test the lighthouse

```sh
sunpost studio editions/duplex -o my-studio.html
sunpost weather editions/duplex --steps 50 --out changing-light.json
sunpost photons editions/duplex --gain 1 --dark 0 --failure .05 --out counts.json
```

Open the first output to edit a paired film. The direct frames and overcast
still are separate inputs. Save a draft to reopen the artwork. Export a kit
for new SVG films and source images. The illumination slider affects the
preview only. See [the paired design](duplex.md) for the reconstruction
commands and the reporting limits.

`weather` finds [contrast intervals](weather.md) for every possible binary
image on that design under two specified light fields. The percentages are
weights in the lighting model. `photons` runs an [ideal detector](noise.md).
Gain is mean photoelectrons per cd/m² for one pixel exposure. Dark is an
added mean count. Failure is the probability budget for any wrong bit.

## Test motion and light

```sh
sunpost simulate editions/letter --track 2 --count 73 --seconds 60 -o river
sunpost simulate editions/letter --overcast --diffuse 18000 --viewer 25 -o plane
sunpost simulate editions/letter --site 38.72 -9.14 --at 2027-06-21T13:01Z \
  --dx .03 --dy -.01 --viewer 500 -o shifted
sunpost motion editions/relay --segments 32 --out transitions.json
sunpost smooth editions/relay --scan 45 90 180 225 270 -o trial
sunpost stress my-card --trials 64 --seed 71603 --oversample 3 --out trials.json
```

The renderer saves measurements in NumPy format, a CSV for direct runs,
fixed-exposure PNGs and a time-lapse for valid multi-frame runs. It omits
unsupported grazing or off-plate images. Check status before interpreting
a missing image. Use `--white` in cd/m² to compare runs at a common exposure.
The result is an area average at the rear ink. Control registration in mm
and direct, diffuse and viewer light in lux. A new site's default zone is UTC.

`motion` measures how strongly persistent bright pixels dim or persistent
dark pixels light up, and whether a fade reverses. `smooth` changes the
hold window at fixed geometry, so use the ordinary directional parent
first. `stress` holds the same perturbed assembly through an entire sequence.
The reports are conditional forecasts. See [validation](validation.md) for
the sampled manufacturing model and failure modes.

## Inspect repeats, print and prepare a measurement

```sh
sunpost aliases editions/atlantic --event 11
sunpost gate editions/atlantic -o gate
sunpost mixer editions/gallery -o wells
sunpost viewer editions/gallery --insert wells -o close-view.html
sunpost bench editions/postcard -o controls
sunpost gauge editions/duplex -o alignment-alt
sunpost align editions/duplex studies/gauge-synthetic.csv
```

The event number is one-based in `schedule.csv`. `aliases` inverts the solar
calculation for equivalent lattice phases. `--at` changes the instant of the
inversion. The [gate and reflective insert](screen.md) have separate drawing
sets and tests. The ordinary two-film forecasts exclude both accessories.

Each complete edition includes a plan, recorded metrics, the two numerical
response matrices, drawing positives in PDF and SVG, spacer CAD, registration
marks, support coordinates, schedule and a local viewer. Consult that
edition's `fabrication/BUILD.md` before any physical work. Preserve the rear
mirror convention, ink spacing, active side and support dimensions.
`sha256.json` records integrity checks for the other files. Review the
[proof replay](proof.md) before trusting or executing any external checker.

`gauge` generates an [alternative rear film](alignment.md) with 16 extra
windows in the border. `align` fits relative translation and twist from
readings of the windows. The supplied CSV is a synthetic example. Keep it
separate from any future measurements.

The [blank calibration kit](../calibration/PROTOCOL.md) is for the unmodified
postcard. After collecting a complete CSV from a real bench, use
`sunpost reduce editions/postcard measurements.csv`. Keep raw data and film
measurements. The command takes optional `--clear`, `--density` and
`--reference-min` overrides. No experiment has been performed.
