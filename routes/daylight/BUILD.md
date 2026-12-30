# Build the Route plate

The two pages are positive masks in outside view, showing the intended ink
when looking at each face. Black blocks light. White passes light. Use one
230.80 × 193.60 mm sheet of transparent, plane-parallel stock. Print both
pages at actual size. Check the full dimensions. Disable page fitting.

1. Measure the actual optical path through the sheet. The separation of the
   patterned planes must be 40.00 ± 0.08 mm, with refractive index
   between 1.480 and 1.505 over the modeled band. Air gaps change the path.
2. Page one faces the sky. Each clear pupil is 1300 × 580 µm
   on a 12.40 mm pitch with a north offset of 0 µm.
   Keep the full entrance, including 3 extra rows and columns on
   each edge. The 11 × 8 cells on page
   two form the image. The active rectangle is offset 0 µm
   east and 1800 µm north from the plate center. Preserve this
   shift and align the registration marks. Page two uses 200 µm
   tiles. Fill adjacent white tiles continuously. The front is mirrored
   already. Keep the marked north ends together, align the crosshairs
   through the sheet and cover all alignment marks with opaque tape.
3. Check placement error within 45 µm per axis across the whole field,
   including rotation and scale. Edge displacement may be at most 12 µm
   per layer. Verify constant pupil size, clear transmission 0.88 and
   optical density at least 4.2. A desktop printer may miss these limits.
4. Fit a contact diffuser with matched index, 0.48 transmission and 0.30
   reflectance. Level the plate and align its double-marked end north.
   The total deviation from each solar direction, including the solar disk,
   pointing, clock, refraction and other angular errors, must fit in 0.72°.
   View the underside in shade. Never look through the mask toward the Sun.

5. Seal all four slab edges with continuous matte, opaque wraps. Make
   two each from wrap-north-south.svg and wrap-east-west.svg. These are
   cut outlines for black film. Center the 5 mm returns on the outer
   faces and overlap at every corner. Keep all openings clear. Block
   side entry even where the masks meet the diffuser. With the entire
   entrance covered, illuminate each edge and corner separately. Look
   only at the diffuser. Reject visible leakage or a measured increase
   above the dark-control uncertainty before proceeding.

## Light and screen

Target white-to-black ratio at least 3∶1. Direct normal illuminance must be
at least 85000 lux. Keep diffuse horizontal illuminance at or below 6000 lux
and viewer-side illuminance at or below 5 lux across the entire screen.

Use a Lambertian contact screen. The model needs the same incident
radiance over the sheet for each direction and wavelength. Equal lux
alone cannot establish this. It assumes 430–700 nm, no side entry,
no internal reflections and no scattering between layers. Check wall
shadows, edge leakage and stray light separately on a physical assembly.

Use schedule.csv. Annual appointments give one example civil date.
Check solar time again for each visit. Check report.json for any protected
solar interval. Unscheduled images can appear outside the stated limits.
Read report.json for the required light levels and tolerances. Validate
the screen, printer and incoming light on a test coupon before scaling up.
This is a simulated design. No hardware measurements are included.

## Fit the solar stop

Keep the entrance and the entire surrounding pupil array clear. The wall
guide shows a plan view. Use each cut outline as a template, in millimetres.

* Cut 18 ribs from 0.30 mm opaque matte stock using
  rib.svg, each 193.00 mm long.
* Cut two caps from the same material using cap.svg, each
  230.80 mm long. Compensate cutter kerf.
* Stand the ribs north to south between the aperture columns, with
  one at each outer side. Seal both ends with the caps. Leave no gaps
  at the feet or corners. Keep the space above the bays open.
* Maintain 35.40 ± 0.10 mm vertical height. For
  any wall, both inner faces, including lean and bow, must stay within
  0.40 mm of the nominal dividing plane relative to the pupil lattice.
  The north and south planes lie on the outside edges of the plate.

In the ray model no foreign code receives direct light through a pupil
during the protected period. The stop blocks the rest of the direct
day at the named stations in the stated season. Wall diffraction, scatter,
gaps and reflections require measurements. The clear-aperture power
estimate assumes an undisturbed incident wave at scheduled times.
Never use the walls as an eye shield.
