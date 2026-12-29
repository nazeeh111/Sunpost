# Three Atlantic crossings · prototype drawing

These files describe an unbuilt display. All dimensions are in millimetres.
Print an identical pair for each location. Use the same orientation relative
to local north and level everywhere.

## What to make

| Item | Quantity and specification |
|---|---|
| Front positive | One, 54 × 36 square pupils, side 0.3200, pitch 3.2000 |
| Rear positive | One, 48 × 30 image pixels. Smallest grid step 0.10000 |
| Films | Two clear, flat sheets, cut 180.8000 × 123.2000 |
| Spacer | Opaque black ring, wall 3.25, height **10.0000** between patterned surfaces |
| Screen | One fixed, non-see-through diffuser. Place the scattering surface at the rear ink |
| Shade | Black viewing hood, opaque edge tape and a light-tight backing around the display |
| Mount | Four adjustable seats, locking frame and level. Use the template and survey coordinates |

The active image is 153.600 × 96.000. Pixels are read in the
diffuser view. Front and rear clear transmission are assumed to be 88.0%
each, black optical density 4. Request a calibrated
photoplot, chrome mask or comparable positive process. Measure a sample first.
The grid sets line width. Diagonal contacts require a separate process check.
The drawings require supported film. Loose stencils cannot hold the isolated islands.

**Receiver plane.** Prefer an opaque pattern on the sunward surface of the
diffuser itself. Specify the clear transmission and screen transmission together
when measuring this stack. The model measures flux at the rear ink. If a film
backs that ink, keep the total separation to the scattering surface as small as
possible. The sample drawings target at most 0.025 mm of clear support with
index near 1.5, including adhesive. Verify actual scattering depth, blur and
registration on a coupon. This target is a design assumption, not a tolerance
guarantee for every job. Thick transparent cover plates between the code and
the diffuser can move light into a different pixel.

## Assembly

1. Use either the two SVG positives or both pages of the PDF. Print black opaque,
   white unprinted, at 100% without auto-rotation or extra mirroring. Measure both
   scale bars and check local pitch and opacity before cutting. A line is measured
   between tick centres. Leave the exterior margin intact for alignment.
2. Looking at the printed face of the front, the extra square is at upper left.
   With the same top edge up, flip the rear once, side to side. Its printed face
   now touches the inside of the gap, facing the front ink. The square is also at
   upper left. Align all four crosses on the bench using diffuse indoor light.
3. The DXF gives the two closed contours of the spacer in mm. Stack precision
   shims to the stated height or use the STL (import as mm) and finish both
   contact planes. Account for adhesives. Blacken internal walls. Cut to the
   printed field and cover the marks. Any front carrier goes on the sky
   side. Keep rear support behind the scattering surface. Film sag, wedge and
   differential scale matter across the whole field.
4. Fix the diffuser and hood before any exposure. Inspect screen light only.
   Never look or aim a camera at the Sun through the mask. Align in shade using
   a survey or shadow, with the sky-facing side covered. This is no solar filter.
5. With the screen facing you, mark corners A, B, C, D clockwise starting
   upper left. The base file is seen from above, so the order appears reversed.
   Seat centres lie 1.625 in from both edges. The height datum is arbitrary.
   If the viewer needs more space, raise all four posts equally. Adjust seats to
   touch the lower face without warping it. Translate all positions together as needed.

## Orientation

Point the front normal at azimuth **174.9571°** clockwise from true north,
elevation **74.4644°** above the horizon. Roll **65.0000°**
clockwise as viewed from the diffuser. Start with screen right horizontal and
screen top toward the zenith. For vertical normals, use the vectors below.

| Axis | East, north, up |
|---|---|
| Right | -0.344227, -0.906964, -0.242743 |
| Down | +0.938591, -0.325935, -0.113193 |
| Toward sky | +0.023543, -0.266801, +0.963464 |

Use the vectors or the seat coordinates as the authority. The illustrated support
heights are nominal. Manufacturing and mounting errors must be measured. For
reference the design distribution uses 0.035 mm registration and
0.06 mm gap standard deviations and 0.1° pointing standard
deviation per axis. It allows a rear edge offset up to ±0.008 mm.
These are assumptions for simulation, not guaranteed acceptance limits.

Read the dated civil-time schedule in the parent directory. Clear direct sunlight
is required. The simulator reports rear-plane area averages. Up close, a contact
screen can show small bright spots moving inside each pixel.
