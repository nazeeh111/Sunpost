# Optional screen insert

Simulation design for the matching 48 × 30 image field. Dimensions in millimetres.
This part goes entirely **after** the first opal diffuser on the viewer side.
Keep the original air gap and both film files unchanged.

| Finished feature | Size |
|---|---:|
| Outside width × height | 153.8000 × 96.2000 |
| Axial length | 5.2500 |
| Wall thickness | 0.2000 |
| Interior square | 3.0000 |
| Horizontal and vertical pitch | 3.2000 |
| Number of open cells | 1440 |

The DXF describes the plan. The STL describes the same hollow grid as one solid.
These are final dimensions. Allow for kerf and coatings in the chosen process.
The thin walls are a precision part. Try a small section before a whole array.

1. Fit one well to each pixel. Each wall straddles a pixel boundary. With the
   diffuser facing you, the insert's upper left corner is 13.5000
   from the left edge and 13.5000 from the top of the complete film.
   Both outside walls extend half a wall beyond the active image.
2. The inside of every wall must act as a mirror. Raw printed resin is unsuitable
   for this assumption. The model assumes 92.0% specular power
   reflection at every bounce. Keep wall tips dark, bores open and sides straight.
3. Fit a second, non-see-through diffusing screen flush against the exit plane,
   transmission 65.0%. The contact diffuser stays in place.
   Seal stray-light gaps. Put the assembly in its hood before any test.
4. Inspect only the fixed diffusing screen. Never look through the optics at the Sun.
   Verify film spacing and light leakage separately from the well geometry.

The result in mixer.json assumes ideal mirrors, a Lambertian emitter and no
extra scattering at the joins. It excludes recirculation, film warp, coating
variation and optical contact loss. Its uniformity applies inside the clear
square. The wall grid remains visible. The normal contact-screen setting
shows the film pair without this accessory.
