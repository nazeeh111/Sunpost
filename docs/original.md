# Audit of the reference Sunpost.html

**The equinox calculation checks out.** The independent geometry reproduces all
9,216 binary values at the sixteen nominal centers. Moving the Sun two degrees
in declination leaves 12 of the 16 frames intact. Supplying an actual date
matters even when using apparent solar time.

The historical file starts with a picture of two cities and exports
two SVG positives. This repository contains a separate viewer with the same
filename. The audit accepts only the original with SHA-256
`7630d17c1bc9e28f882840323cc21ac477ded48cdfa81623c976f0f913d18769`.
The audit scripts leave the reference file untouched. The source
archive excludes that file, its exported masks and original artwork.

## An independent geometric renderer

The [capture script](../tools/original.cjs) checks the file hash first. It
runs the original drawing and level functions under Node with inert drawing
surfaces. It saves the two SVG strings, original binary targets and the
original computed values in memory. The [second renderer](../tools/check_original.py)
reads coordinates from these drawings. It recovers order by sorting the
apertures, combines the touching clear spans, searches for overlap in physical
coordinates and integrates rectangle intersections exactly for each incoming
ray. It uses no original family, row lookup or frame assignment.

In the original **top view**, take east, south and up as axes. The aperture
plane is 10 mm below the code. At the equinox the Sun's direction is
$(-\sin H,\sin\phi\cos H,\cos\phi\cos H)$, where $H$ is hour angle and
$\phi$ latitude. Travel from an aperture toward the Sun meets the code at
$(-10\tan H/\cos\phi,10\tan\phi)$ mm from that aperture. The constant second
component is the trick. Amman at 31.95° and Blacksburg at 37.23° get rows
1.362103 mm apart. The sign is reversed when tracing light toward the screen.

There are 6,129 clear window rectangles, 2,661 disjoint horizontal spans
after merging, and 1,728 apertures. A nominally shared edge can overlap by
10 nm after decimal rounding. Each pixel covers 64 mm². Three 0.30 × 0.40 mm
openings give 0.36 mm², or 0.5625% geometric area. An open-aperture percentage
in the preview describes the fraction of this small flux.

The original uses 97 samples over a disk of radius 0.2665°. The audit uses
576 weighted directions uniformly integrated over solid angle on a spherical
cap. It averages the three apertures per pixel, with the same strict
above-half threshold for white. The mean here follows the original
normalization. It excludes the cosine factor across the solar disk.

| Registration x, y in mm | Declination | Exact frames | Wrong pixels | Largest level difference from page |
|---|---:|---:|---:|---:|
| 0, 0 | 0° | 16 | 0 | < 0.000001 |
| +0.25, 0 | 0° | 16 | 0 | 0.000278 |
| 0, +0.50 | 0° | 16 | 0 | 0.000834 |
| 0, 0 | +1° | 16 | 0 | 0.000120 |
| 0, 0 | +2° | 12 | 498 | 0.000802 |
| +0.60, +0.85 | −2° | 0 | 597 | 0.001133 |
| −0.60, −0.85 | +2° | 0 | 590 | 0.001153 |

All exact-frame counts in this table come from the independent calculation.
At +0.50 mm in y the dimmest white falls to 60% even though every bit passes.
Across twenty additional transition samples the largest discrepancy is
0.001140. Refining the cap from 576 to 2,304 directions changes those estimates
by at most 0.000010. [Geometric and dated results](../studies/original.json)

## At the edge of a moving image

A [local scalar wave simulation](../tools/original_wave.py) also starts at
the exported windows. It propagates complex amplitudes with the exact
angular-spectrum phase to three physical holes per pixel, then averages
intensities. The main run translates the envelope for 256 disk directions,
weighted by projected flux. It uses the [same three wavelengths](optics.md)
as the new compiler. In a second calculation one hole of each moving sample
is propagated separately for every ray on a 36-ray grid. At matched resolution
the largest difference caused by freezing the envelope was 0.000137.

| Feature | 8 solar minutes before noon | Noon | 8 minutes after |
|---|---:|---:|---:|
| Geometric departure | 1.0000 | 0.5000 | 0.0000 |
| Amman, row 7 column 17 | 1.0041 | 0.4933 | 0.0013 |
| Blacksburg, row 6 column 15 | 1.0046 | 0.4934 | 0.0021 |

These are fractions of the locally unobstructed aperture flux. Diffraction
can concentrate slightly more than that local reference inside a small hole.
This conserves energy over the larger field. The finest 6.4 mm square uses
1,536 × 1,536 samples. The largest change on increasing from 1,024 to 1,536
at fixed patch size is below 0.00024. A 4.8 mm patch at matched pixel spacing
is another check on the artificial periodic boundary. A stationary bright
control was sampled at three other instants per site. These twelve samples
test the scale of diffraction near selected edges. They do not establish an
all-pixel wave error bound. [Full refinements](../studies/original-wave.json)

## Recompile the same flight

For each of 17 days centered on 20 March 2027, solve for the UTC time of
each hour angle separately at each site. The input longitudes are 35.93° E
and 80.41° W. The geometric model of the original gives 16 intact frames on
20 and 23 March, eight on 26 March, and none on 1 April or 21 June.
Daylight saving affects the civil labels. It does not change the optics.

The [date study](../tools/season.py) uses the reference HTML’s exact frames again,
repeated on seven training dates, March 15, 17, 19, 20, 21, 23 and 25.
Sixteen combinations of pitch, opening and gap were tried inside a 271 × 170 mm
envelope. The selected pair uses 7.2 mm pitch, 0.28 mm square openings,
12 mm air, a common south-facing normal at 55.4° elevation and zero roll.
The new design uses the diffractive model, one printed code and one mounting
orientation. Only the required UTC viewing times vary from day to day.

| Daily test | March dates with all frames passing | Days |
|---|---|---:|
| Original, geometric threshold only | 16–25 | 10 |
| Recompiled, diffractive threshold only | 14–26 | 13 |
| Recompiled, class error ≤10% and contrast ≥3 | 15–25 | 11 |

The wider threshold interval includes dates used for training. March 14 and
26 are held out. At these endpoints recompiled worst class errors are 24.1%
and 16.8%, and contrast falls to 2.56 and 2.79. The new fill of 0.1512% makes
shading particularly important. The test assumes 80,000 lx direct normal,
12,000 lx diffuse on the front, 60 lx at the viewer and OD 4. It changes
the mount and model. It establishes neither brightness superiority nor
year-round operation. [All 17 daily tests and the candidate grid](../studies/season.json)

## Reproduce with the reference file

From a Python environment containing this project and Node 18 or later,
set `ORIGINAL` to the original HTML path. Keep the generated viewer
separate. The commands below write new local reports.

```sh
python tools/check_original.py "$ORIGINAL" --out original-check.json
python tools/original_wave.py "$ORIGINAL" --refine --out original-waves.json
python tools/season.py "$ORIGINAL" --out original-season.json
```
