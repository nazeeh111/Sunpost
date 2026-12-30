# Replaying the solar calendar and print checks

Run in the repository root on trusted copies of the code and the
separately verified reference tools. Install the [package and test
dependencies](usage.md#install-the-compiler). The following commands
make new output directories. Use a different name for another run.

## End to end

```sh
python -m pytest -q
sunpost plan examples/daylight.json -o demo
sunpost check-plan demo --job examples/daylight.json
sunpost scan-plan demo --date 2027-06-06 --track 1 -o scan
sunpost find-dates demo --site 30.2672 -97.7431 --zone America/Chicago \
  --year 2027 -o transfer
sunpost annual check meridian/plate --job examples/meridian.json
sunpost annual check meridian/observatory --job examples/observatory.json
```

For a new Rattle execution, append `--rattle verification/sunpost-check`
to the compile or check command after checking the [trusted inputs](proof.md).
This is a Linux x86-64 executable. The optional `--runner PATH` specifies
a compatible local launcher. A bare plan carries the expected questions.
The supplied reference plans include an actual checker receipt. A hash
alone does not authenticate the person or computer that produced it.

The Route stream includes four inequalities per interval footprint,
decoded bit comparisons, address separation, the direct budget, aperture
apron, lighting threshold, any guard checks and ten fixed controls.
The verifier constructs the geometric enclosures, checks translated
tiles, parses the clear masks and applies the checker to integer
summaries. The checker does not derive the ephemeris, parse a drawing,
prove a schedule optimal or solve a wave equation.

## Independent reference calculations

The [reference loader](../tools/solar_reference.py) checks the exact Git
blob of [pvlib 0.13.1 spa.py](https://github.com/pvlib/pvlib-python/blob/v0.13.1/pvlib/spa.py).
Set `SPA` to a trusted local copy of this file. The reference script is
excluded from the distribution. The numerical studies record the assumed
atmosphere and time-scale choices. Typical meteorological year inputs
are separate too. For the climate run, set `WEATHER` to a directory
containing the seven [pinned EPW files](../tools/meridian_climate.py).

```sh
mkdir replay
python tools/season_study.py examples/daylight.json --out replay/seasons.json
python tools/route_milp.py examples/crossing.json --out replay/milp.json
for name in daylight solstice crossing voyage
do
  python tools/route_study.py "routes/$name" --spa "$SPA" --out "replay/$name.json"
done
python tools/stop_study.py routes/daylight --spa "$SPA" --out replay/stop.json
python tools/transfer_study.py routes/daylight --spa "$SPA" --out replay/transfer.json
python tools/route_wave.py routes/daylight --out replay/route-wave.json
python tools/meridian_study.py meridian/plate --spa "$SPA" --out replay/calendar.json
python tools/meridian_print.py meridian/plate --out replay/masks.json
python tools/meridian_print.py meridian/observatory --out replay/strip-masks.json
python tools/meridian_wave.py --out replay/annual-wave.json
python tools/meridian_survey.py --spa "$SPA" --out replay/survey.json
python tools/meridian_climate.py "$WEATHER" meridian/plate --out replay/weather.json
python tools/strip_study.py meridian/observatory --out replay/strip \
  --rattle verification/sunpost-check
```

Use `--quick` on the wave scripts for a small smoke test. The reference
records use the full grids. Compare [route checks](../routes/checks),
[clock checks](../meridian/checks) and [readback](../meridian/readback).
Printed PDF bytes can depend on ReportLab and its dependencies. A byte
mismatch requires a review of scale and shapes before accepting a rebuild.
The independent PDF decoder checks physical coordinates and bit values
separately. Run the scripts with Python assertions enabled.

For the finite theory replay use the [proof toolchain](proof.md) and
a fresh work directory.

```sh
python tools/check_theory.py --annual --antt "$ANTT" --lib "$ANTT_LIB" \
  --core "$ANTT_CORE" --work replay/annual --report replay/annual-proof.json
```

## The portable tool

```sh
sunpost annual app meridian/observatory -o Fieldbook-new.html
mkdir replay/browser-data
node tools/field_compare.cjs Fieldbook-new.html replay/browser-models.json
node tools/field_controls.cjs Fieldbook-new.html replay/browser-data
sunpost plan replay/browser-data/daylight.zip -o replay/import
```

The first Node script parses the distributed JavaScript, recompiles the
four projects and compares the selected exposures, all printed spans,
calendar times and SVGs. It also checks the independent destination list,
a polar appointment and the skipped day in Apia. The second exercises
control handlers with local DOM fixtures. With `@napi-rs/canvas` available,
add `--canvas` to render the canvases and measure all five synthetic
photographs. Native browser layout, file pickers and downloads are not
tested by the fixtures. The scripts evaluate embedded JavaScript.
Run them only on a trusted local page.

To reproduce the animated figure, use Node with `@napi-rs/canvas` and
the Python test environment. The figure renderer compares every SVG
with the released example before encoding the simulation.

```sh
node tools/field_movie.cjs Fieldbook.html replay/frame-data
python tools/field_loop.py replay/frame-data replay/Daylight.gif replay/figure.json
```

## Test a claim that should fail

1. In the Design tab, select **What collides at noon?** Try to obtain two
   independently writable year-round noon messages in Amman and Blacksburg.
   They share a possible direction. A proposed retiming is a different job.
2. Switch to the annual clock and compare solar labels with the same
   numbers on the civil clock. Cover the beam with the no-direct-sun setting.
3. In the strip reader, use [the changed artwork](../meridian/readback/held_out_mismatch.png).
   Fitting the strip alone is insufficient. Nine held-out cells disagree.
4. In [the inverse transfer control](../tools/transfer_study.py), double wall
   height, reduce it to one quarter or raise viewer light to 200 lux.
   Those changes preserve the mask labels but violate the additional
   conditions. Inspect the per-site counts in [the record](../routes/checks/transfer.json).
