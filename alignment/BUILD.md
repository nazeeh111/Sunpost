# Alignment trial for a two-film plate

These are optional alternatives to the original positives. They include
the complete picture. The front film is unchanged. The rear has 16 additional
openings in the spare border. No physical measurements have been made.

Print both pages of `film-pair.pdf` or the two SVG positives at full scale.
`guide.svg` is a location diagram only. Keep the same spacer, seat coordinates
and mounting orientation as the base design. The image-side pattern is
already mirrored. Flip the printed rear from side to side once at assembly.
Bring both inks toward the 13.185 mm air space. Set the film crosses
approximately before making any optical measurement.

1. Keep the front covered while fitting an opaque-backed viewing hood and a
   non-see-through contact diffuser over the entire field including the border.
   Use a diffuse artificial test source with controlled angular extent, centered
   on the normal of the frame, in a dark enclosure. The numerical trial assumes
   a uniform circular source of **0.25° angular radius** and an approximately
   white spectrum. No direct solar observation is required. Never look or aim
   a camera through these masks at the Sun.
2. Register the camera to the rear film. From the **diffuser side**, locate
   the 16 square reading regions in `guide.svg`. The coordinates in `gauge.json`
   are the centers. Each region is 4.9 × 4.9 mm. Collect total
   linear screen light over each full square. Apply dark, gain and flat-field
   corrections, avoid clipping and record the same area with the source off.
3. Copy `readings.csv`, then enter those two readings in common linear units.
   Use `sunpost align EDITION your-copy.csv` with the matching original
   edition folder. The model fits shifts up to about 0.1428 mm in either
   direction near each pair. A large offset can wrap or saturate. Always check
   the film crosses first and inspect the residuals before making adjustments.
4. The reported correction moves the **front** relative to the fixed rear.
   Positive x is right, positive y is down, positive twist clockwise about
   the plate center, all seen from the diffuser. Scale mismatch cannot be
   removed by this adjustment. Remeasure before securing the films. A tilted
   test beam mimics a lateral error and will bias the correction.
5. After the check, cover the entire rear border outside the active picture
   with an opaque surround. Leave the original image and front pupils clear.
   Use the original exposure schedule. Do not treat fitted values as a
   certificate of gap, mounting angle, plate flatness or field performance.
